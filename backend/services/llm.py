"""Respostas bilíngues usando a vitrine publicada e o contexto editorial."""

import asyncio
import json
import logging
import re
import unicodedata

import httpx

from core.config import settings

_WORDS = {
    "contact": {"contato", "contatos", "contact", "touch", "email", "telefone", "phone", "whatsapp", "telegram", "linkedin", "github", "falar", "celular", "reach"},
    "certificates": {"certificacao", "certificacoes", "certification", "certifications", "credentials", "credenciais", "credential", "certificates"},
    "governance": {"governanca", "governance", "itil", "lgpd", "iso", "auditoria", "audit"},
    "projects": {"projeto", "projetos", "project", "projects", "portfolio", "trabalhos"},
    "skills": {"habilidade", "habilidades", "skill", "skills", "tecnologia", "tecnologias", "technology", "technologies", "stack", "ferramentas", "tools"},
    "experience": {"experiencia", "experiencias", "experience", "carreira", "career", "trabalhou", "companies", "empresa", "empresas", "work", "history"},
    "profile": {"perfil", "profile", "resumo", "background", "biografia", "biography", "curriculo", "resume", "quem", "who"},
    "greeting": {"oi", "ola", "hello", "hi", "hey"},
}
_LABELS = {
    "pt": {
        "fallback": "Posso consultar os projetos, a experiência, as competências e os contatos publicados. Sobre qual assunto você gostaria de saber?",
        "unavailable": "O serviço de IA está temporariamente indisponível. Ainda posso consultar os projetos, a experiência e os contatos publicados.",
        "projects": "Projetos publicados", "undated": "Os projetos publicados não informam datas para identificar o mais recente.",
        "skills": "Tecnologias e competências", "certificates": "Credenciais publicadas",
        "governance": "Experiência e formação em governança", "experience": "Experiência publicada",
        "contact": "Contatos publicados", "greeting": "Olá! Posso ajudar com informações do portfólio.",
        "empty": "O portfólio ainda não tem informações publicadas nesta seção.",
    },
    "en": {
        "fallback": "I can help with the published projects, experience, skills and contact details. Which would you like to explore?",
        "unavailable": "The AI service is temporarily unavailable. I can still help with the published projects, experience and contact details.",
        "projects": "Published projects", "undated": "The published projects have no dates to identify the most recent one.",
        "skills": "Technologies and skills", "certificates": "Published credentials",
        "governance": "Governance experience and credentials", "experience": "Published work experience",
        "contact": "Published contact details", "greeting": "Hello! I can help with information from the portfolio.",
        "empty": "This section has no published information yet.",
    },
}
_PROVIDER_SLOTS = asyncio.Semaphore(3)


def _words(value):
    normalized = unicodedata.normalize("NFKD", value.casefold())
    plain = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return set(re.findall(r"[a-z0-9]+", plain))


def fallback(lang, failed=False):
    return _LABELS[lang]["unavailable" if failed else "fallback"]


def local_answer(question, portfolio, lang):
    copy = _LABELS[lang]
    words = _words(question)
    kind = next((key for key, triggers in _WORDS.items() if words & triggers), None)
    locale = portfolio.get(lang) or portfolio["pt"]
    projects = locale.get("proj", {}).get("items", [])
    named_projects = []
    for project in projects:
        name_words = _words(project["name"])
        if name_words and name_words <= words:
            named_projects.append(project)
    if named_projects or ("github" in words and words & _WORDS["projects"]):
        kind = "projects"
    if not kind:
        if question.strip().casefold() in {"bom dia", "boa tarde", "boa noite", "good morning", "good evening"}:
            return copy["greeting"]
        return None
    if kind == "greeting":
        return copy[kind]
    certificates = [f"{c['name']} ({c['issuer']})" for c in locale.get("cert", {}).get("items", [])]
    items = []
    preface = ""
    if lang == "en" and not portfolio.get("en"):
        preface = "The portfolio is currently published in Portuguese.\n\n"
    if kind == "projects":
        for project in named_projects or projects:
            item = f"{project['name']} — {project['desc']}"
            if project.get("link"):
                item += "\n" + project["link"]
            items.append(item)
        if items and words & {"recente", "recent", "latest", "newest", "ultimo"}:
            preface += copy["undated"] + "\n\n"
    elif kind == "experience":
        items = [f"{e['role']} — {e['company']} ({e.get('time') or '—'})" for e in locale.get("exp", {}).get("items", [])]
    elif kind == "skills":
        items = locale.get("skills", {}).get("tags", [])
    elif kind == "certificates":
        items = certificates
    elif kind == "governance":
        candidates = locale.get("skills", {}).get("items", []) + certificates
        items = [item for item in candidates if _words(item) & _WORDS["governance"]]
    elif kind == "contact":
        contacts = portfolio.get("contact", {})
        for label, key in (("Email", "email"), ("LinkedIn", "linkedin"), ("GitHub", "github"), ("WhatsApp", "phone"), ("Telegram", "telegram")):
            if contacts.get(key):
                items.append(f"{label} — {contacts[key]}")
    elif kind == "profile":
        return preface + (locale.get("hero", {}).get("subtitle") or copy["empty"])
    if not items:
        return copy["empty"]
    return preface + copy[kind] + "\n" + "\n".join(f"- {item}" for item in items)


def _system_prompt(question, portfolio, factual, lang):
    locale = portfolio.get(lang) or portfolio["pt"]
    # Usa termos da pergunta para selecionar registros reais da vitrine. Dados
    # repetidos do cadastro editorial não substituem projetos e contatos públicos.
    words = {word for word in _words(question) if len(word) >= 3}
    public_companies = {e["company"].casefold() for e in locale["exp"]["items"]}
    public_projects = {p["name"].casefold() for p in locale["proj"]["items"]}
    candidates = [
        *locale["proj"]["items"], *locale["exp"]["items"], *locale.get("cert", {}).get("items", []),
        *locale["skills"]["items"], *factual.get("governanca_e_processos", []),
        *factual.get("habilidades_tecnicas", []),
        *(e["resumo_tecnico"] for e in factual.get("experiencias_profissionais", [])
          if e["empresa"].casefold() in public_companies),
        *(p["descricao"] for p in factual.get("projetos_destaque", [])
          if p["nome"].casefold() in public_projects),
    ]
    scored = []
    for item in candidates:
        summary = item if isinstance(item, str) else " ".join(str(value) for value in item.values())
        score = len(words & _words(summary))
        if score:
            scored.append((score, summary[:1500]))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    context = {
        "profile": locale["hero"]["subtitle"],
        "skills": locale["skills"]["tags"],
        "name": factual.get("dados_pessoais", {}).get("nome"),
        "location": factual.get("dados_pessoais", {}).get("localizacao"),
        "related": [summary for _, summary in scored[:4]],
    }
    instruction = "Answer in English." if lang == "en" else "Responda em português."
    return "\n".join((
        factual.get("instrucoes_ia", ""), instruction,
        "Use only the published facts below. If information is missing, say so.",
        json.dumps(context, ensure_ascii=False),
    ))


class ProviderUnavailable(Exception):
    pass


async def provider_answer(provider, question, portfolio, factual, lang):
    prompt = _system_prompt(question, portfolio, factual, lang)
    try:
        # O prazo inclui espera por vaga, conexão e geração.
        async with asyncio.timeout(30), _PROVIDER_SLOTS:
            if provider == "gemini":
                from google import genai
                from google.genai import types
                client = genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=25_000))
                try:
                    async with client.aio as session:
                        response = await session.models.generate_content(
                            model=settings.gemini_model, contents=question,
                            config=types.GenerateContentConfig(system_instruction=prompt, max_output_tokens=768),
                        )
                        answer = response.text
                finally:
                    client.close()
            elif provider == "ollama":
                async with httpx.AsyncClient(timeout=25, trust_env=False) as client:
                    response = await client.post(settings.ollama_url, json={
                        "model": settings.ollama_model, "system": prompt, "prompt": question,
                        "stream": False, "options": {"num_predict": 768},
                    })
                    response.raise_for_status()
                    answer = response.json().get("response")
            else:
                raise ProviderUnavailable()
            if not isinstance(answer, str) or not answer.strip():
                raise ProviderUnavailable()
            return answer.strip()
    except Exception as exc:
        # Corpos e exceções do provedor podem incluir prompts e chaves.
        logging.warning("Falha no provedor %s (%s)", provider, type(exc).__name__)
        raise ProviderUnavailable() from None
