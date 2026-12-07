"""
Schemas Pydantic estritos para validar o conteudo dos arquivos JSON
antes de qualquer escrita em disco.

Os modelos rejeitam campos extras (extra='forbid') e exigem strings
nao vazias com limite de tamanho, prevenindo injecao de payloads
maliciosos ou inflacao maliciosa do JSON.
"""

from enum import Enum
from typing import Annotated, Optional

from pydantic import AliasChoices, BaseModel, ConfigDict, EmailStr, Field, HttpUrl


class AllowedConfigFile(str, Enum):
    PORTFOLIO = "portfolio.json"
    PORTFOLIO_DATA = "portfolio_data.json"


# Limites genericos para conter abusos de tamanho
ShortStr = Annotated[str, Field(min_length=1, max_length=200)]
MediumStr = Annotated[str, Field(min_length=1, max_length=1_000)]
LongStr = Annotated[str, Field(min_length=1, max_length=4_000)]


class StrictModel(BaseModel):
    # populate_by_name permite que o input use tanto o nome canonico do campo
    # quanto qualquer alias declarado em validation_alias
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        populate_by_name=True,
    )


# ----------------------------------------------------------------------
# Schema do portfolio_data.json (consumido pelo backend para RAG)
# ----------------------------------------------------------------------

class DadosPessoais(StrictModel):
    nome: ShortStr
    localizacao: ShortStr
    perfil: MediumStr


class Contatos(StrictModel):
    email: EmailStr
    telefone: Annotated[str, Field(default="", max_length=40)] = ""
    telegram: Annotated[str, Field(default="", max_length=100)] = ""
    linkedin: HttpUrl
    github: HttpUrl
    portfolio_web: HttpUrl


class Experiencia(StrictModel):
    empresa: ShortStr
    resumo_tecnico: LongStr


class ProjetoDestaque(StrictModel):
    nome: ShortStr
    descricao: LongStr
    github: HttpUrl


class PortfolioData(StrictModel):
    # aceita chaves em pt (canonico, gravado no disco) ou em en (formularios externos);
    # a serializacao via model_dump sempre devolve a forma pt, garantindo um unico
    # contrato no arquivo persistido
    instrucoes_ia: LongStr
    dados_pessoais: DadosPessoais = Field(
        validation_alias=AliasChoices("dados_pessoais", "profile"),
    )
    contatos: Contatos = Field(
        validation_alias=AliasChoices("contatos", "contacts"),
    )
    habilidades_tecnicas: list[MediumStr] = Field(
        min_length=1,
        max_length=50,
        validation_alias=AliasChoices("habilidades_tecnicas", "skills"),
    )
    governanca_e_processos: list[MediumStr] = Field(
        min_length=1,
        max_length=50,
        validation_alias=AliasChoices("governanca_e_processos", "education"),
    )
    experiencias_profissionais: list[Experiencia] = Field(
        min_length=0,
        max_length=100,
        validation_alias=AliasChoices("experiencias_profissionais", "experience"),
    )
    projetos_destaque: list[ProjetoDestaque] = Field(
        min_length=0,
        max_length=100,
        validation_alias=AliasChoices("projetos_destaque", "projects"),
    )


# ----------------------------------------------------------------------
# Schema do portfolio.json (consumido pelo frontend)
# ----------------------------------------------------------------------

class NavSection(StrictModel):
    skills: ShortStr
    exp: ShortStr
    proj: ShortStr
    certs: Annotated[str, Field(default="Certificações", max_length=100)] = "Certificações"


class HeroSection(StrictModel):
    greeting: ShortStr
    subtitle: LongStr
    contactBtn: ShortStr
    resumeBtn: ShortStr
    resumeUrl: Annotated[str, Field(default="", max_length=500)] = ""


class SkillsSection(StrictModel):
    title: ShortStr
    subtitle: ShortStr
    items: list[MediumStr] = Field(min_length=1, max_length=30)
    tags: list[ShortStr] = Field(min_length=1, max_length=30)


class ExpItem(StrictModel):
    role: ShortStr
    company: ShortStr
    time: Annotated[str, Field(default="", max_length=100)] = ""
    desc: LongStr


class ExpSection(StrictModel):
    title: ShortStr
    items: list[ExpItem] = Field(max_length=100)


class ProjItem(StrictModel):
    name: ShortStr
    desc: LongStr
    link: HttpUrl
    category: Annotated[str, Field(default="Fullstack", max_length=100)] = "Fullstack"
    tags: Annotated[list[ShortStr], Field(default_factory=list, max_length=30)] = []
    architecture: Annotated[str, Field(default="", max_length=4_000)] = ""


class ProjSection(StrictModel):
    title: ShortStr
    items: list[ProjItem] = Field(max_length=100)


class CertItem(StrictModel):
    name: ShortStr
    issuer: ShortStr
    year: Annotated[str, Field(default="", max_length=50)] = ""
    credential_url: Annotated[str, Field(default="", max_length=500)] = ""
    description: Annotated[str, Field(default="", max_length=1000)] = ""
    badge_url: Annotated[str, Field(default="", max_length=500)] = ""


class CertSection(StrictModel):
    title: ShortStr
    subtitle: Annotated[str, Field(default="", max_length=500)] = ""
    items: list[CertItem] = Field(default_factory=list, max_length=50)


class ChatSection(StrictModel):
    title: ShortStr
    placeholder: ShortStr
    send: ShortStr
    loading: ShortStr


class LocaleContent(StrictModel):
    nav: NavSection
    hero: HeroSection
    skills: SkillsSection
    exp: ExpSection
    proj: ProjSection
    cert: Annotated[CertSection, Field(default_factory=lambda: CertSection(title="Certificações", items=[]))] = CertSection(title="Certificações", items=[])
    chat: ChatSection


class ContactSection(StrictModel):
    phone: Annotated[str, Field(default="", max_length=40)] = ""
    whatsapp_message_pt: Annotated[
        str,
        Field(
            default="Olá Christian, vi seu portfólio e gostaria de conversar!",
            max_length=400,
        ),
    ] = "Olá Christian, vi seu portfólio e gostaria de conversar!"
    whatsapp_message_en: Annotated[
        str,
        Field(
            default="Hi Christian, I saw your portfolio and would like to connect!",
            max_length=400,
        ),
    ] = "Hi Christian, I saw your portfolio and would like to connect!"
    telegram: Annotated[str, Field(default="christiansousadev", max_length=100)] = "christiansousadev"
    email: Annotated[str, Field(default="christiansousadev@gmail.com", max_length=200)] = "christiansousadev@gmail.com"
    linkedin: Annotated[
        str,
        Field(default="https://www.linkedin.com/in/christiansousasilva/", max_length=300),
    ] = "https://www.linkedin.com/in/christiansousasilva/"
    github: Annotated[
        str,
        Field(default="https://github.com/christiansousadev", max_length=300),
    ] = "https://github.com/christiansousadev"


class Portfolio(StrictModel):
    """
    Top-level e um mapa de codigo de idioma para conteudo localizado,
    mais bloco global opcional de canais de contato.
    Aceita pelo menos 'pt' e 'en'.
    """
    pt: LocaleContent
    en: LocaleContent
    contact: ContactSection = Field(default_factory=ContactSection)


# ----------------------------------------------------------------------
# Roteamento de validacao por arquivo
# ----------------------------------------------------------------------

SCHEMA_BY_FILE: dict[AllowedConfigFile, type[StrictModel]] = {
    AllowedConfigFile.PORTFOLIO: Portfolio,
    AllowedConfigFile.PORTFOLIO_DATA: PortfolioData,
}


def validate_payload(filename: AllowedConfigFile, content: dict) -> dict:
    """
    Valida o conteudo recebido contra o schema correspondente ao arquivo
    e retorna a forma serializavel (dict) ja normalizada.
    Levanta pydantic.ValidationError em caso de falha.
    """
    schema = SCHEMA_BY_FILE[filename]
    return schema.model_validate(content).model_dump(mode="json")


# ----------------------------------------------------------------------
# Schemas de request HTTP
# ----------------------------------------------------------------------

class ConfigUpdateRequest(BaseModel):
    filename: AllowedConfigFile
    content: dict


class LoginRequest(BaseModel):
    username: Annotated[str, Field(min_length=3, max_length=120)]
    password: Annotated[str, Field(min_length=6, max_length=128)]
    turnstile_token: Annotated[str, Field(default="", max_length=2048)] = ""


class ChatRequest(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=2_000)]


class InterpreterRequest(BaseModel):
    provider: Annotated[str, Field(pattern=r"^(json_only|gemini|openai|ollama|deepseek)$")]


class AnalyticsEvent(BaseModel):
    event: Annotated[str, Field(min_length=1, max_length=64)]
    path: Annotated[str, Field(min_length=1, max_length=2_000)]
    browser: Annotated[str, Field(min_length=1, max_length=512)]


class UploadFileRequest(BaseModel):
    filename: Annotated[str, Field(min_length=3, max_length=150)]
    content_base64: str
    category: Annotated[str, Field(pattern=r"^(resume|badge|image)$")]
    old_url: Optional[str] = None


class DeleteFileRequest(BaseModel):
    url: Annotated[str, Field(min_length=5, max_length=500)]

