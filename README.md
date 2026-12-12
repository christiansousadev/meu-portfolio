# Christian Sousa | Engenharia de Software & Governança de TI

Portfólio bilíngue com projetos, experiência, certificações, canais de contato e um assistente em português e inglês. O console em `/admin` publica conteúdo e anexos e mostra métricas de uso. [Portfólio](https://christiansousa.dev) · [GitHub](https://github.com/christiansousadev) · [LinkedIn](https://www.linkedin.com/in/christiansousasilva/)

## Arquitetura

```text
Visitante → Cloudflare → cloudflared → Nginx → SPA React
                                          └─ /api/ → FastAPI → volume de dados
```

| Componente | Responsabilidade |
|---|---|
| React, Vite e Nginx | Vitrine PT/EN, tema persistido, filtros de projetos, histórico expansível, chat e console carregados sob demanda. Nginx serve a SPA, faz proxy da API e revalida mídia sem versão. |
| FastAPI e Python 3.12 | Valida os contratos, autentica o administrador, publica mídia e mantém os documentos JSON com escrita atômica e controle de revisão. |
| SQLite | Guarda métricas por até 90 dias. Workers compartilham as cotas e consultam o mesmo estado de sessão. Use disco local com suporte a locks. |
| Cloudflare Tunnel e Turnstile | O túnel alcança `http://frontend:80` pela rede Docker. Turnstile é verificado pelo servidor no login de produção. A porta de diagnóstico do Nginx escuta apenas em `127.0.0.1` no host. |

### Conteúdo e chat

A vitrine e os fatos públicos do assistente usam o conteúdo publicado em `portfolio.json`. O arquivo `portfolio_data.json` guarda contexto editorial adicional. As perguntas reconhecidas são atendidas localmente. O modo inicial `json_only` dispensa serviços externos. Gemini requer `GEMINI_API_KEY` e o identificador de um modelo disponível na conta em `GEMINI_MODEL`. Ollama requer um servidor acessível ao contêiner em `OLLAMA_URL` e o modelo instalado em `OLLAMA_MODEL`. O painel lista os motores configurados. Confirme que um motor externo efetivamente responde antes de selecioná-lo para visitantes. [Modelos disponíveis no Gemini](https://ai.google.dev/gemini-api/docs/models)

A telemetria guarda horário, identificador de rastreio, origem da resposta e latência. Uma visita registra um caminho normalizado. Texto de conversa, IP e navegador ficam fora do histórico do painel. A proteção contra abuso usa um identificador derivado do IP em uma janela curta. Em modo externo, a pergunta e o contexto selecionado seguem para o provedor. O expurgo automático remove eventos vencidos e o console permite consultar a última execução. Métricas e dumps exportados também precisam de uma política de retenção no local onde forem guardados.

## Primeiro deploy em Linux

1. Disponha de Docker com Compose, espaço em disco e um diretório persistente exclusivo para este projeto. Configure o hostname no Cloudflare Tunnel apontando para `http://frontend:80`. Cadastre o mesmo hostname na configuração do widget Turnstile. O Compose reserva as redes `10.247.42.0/28` e `10.247.43.0/28`. Se alguma já estiver em uso na VPS, escolha prefixos livres e distintos em `PORTFOLIO_EDGE_PREFIX` e `PORTFOLIO_API_PREFIX` no `.env`. Cada valor contém os três primeiros octetos. A confiança nos proxies acompanha esses endereços.
2. Baixe o repositório e crie o arquivo de configuração uma vez. Em uma instalação existente, use a seção de migração antes de iniciar a nova versão.

```bash
git clone https://github.com/christiansousadev/meu-portfolio.git
cd meu-portfolio
umask 077
cp -n .env.example .env
chmod 600 .env
```

3. Preencha o `.env` com estes valores.

| Variável | Valor esperado |
|---|---|
| `JWT_SECRET` | Chave aleatória de pelo menos 32 bytes. Gere uma com `openssl rand -hex 32` na máquina de implantação. |
| `ADMIN_USER`, `ADMIN_PASSWORD_HASH` | Usuário administrativo e hash bcrypt da senha. Coloque o hash entre aspas simples no `.env` para preservar os sinais de dólar. |
| `ALLOWED_ORIGINS` | Origem HTTPS pública completa, por exemplo `https://christiansousa.dev`. |
| `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY` | Par do widget autorizado para esse hostname. |
| `CLOUDFLARE_TUNNEL_TOKEN` | Token do túnel atribuído ao serviço `cloudflared`. |
| `PUID`, `PGID`, `PORTFOLIO_HOST_DATA_DIR` | UID/GID não root e diretório de dados no host. Os padrões são `1000`, `1000` e `./backend/data`. |
| `FRONTEND_PORT`, `UVICORN_WORKERS` | Porta de diagnóstico em loopback e número de workers. Os padrões são 8085 e 2. |

Para gerar o hash sem colocar a senha no histórico do shell, execute no ambiente Python do projeto preparado conforme a seção de desenvolvimento. Use uma senha única com até 72 bytes UTF-8.

```bash
python -c 'import bcrypt,getpass; print(bcrypt.hashpw(getpass.getpass("Senha: ").encode(),bcrypt.gensalt()).decode())'
```

4. Garanta que o UID/GID configurado consiga ler e gravar no volume. Para um **novo diretório dedicado** com os IDs padrão, use o exemplo abaixo e defina `PORTFOLIO_HOST_DATA_DIR=/srv/portfolio/data` no `.env`. Em um volume existente, confira o caminho e a propriedade dos arquivos antes de alterá-los. Diretórios podem usar `0750`, e arquivos privados, `0600` ou `0640`.

```bash
sudo install -d -o 1000 -g 1000 -m 0750 /srv/portfolio/data
docker compose config --quiet
docker compose up -d --build
docker compose ps
curl -fsS http://127.0.0.1:8085/api/health/ready
```

5. Pelo **domínio HTTPS**, abra a página inicial e `/admin/`, conclua um desafio Turnstile real e publique os currículos PT e EN aprovados. O clone novo omite os botões de currículo até existir um arquivo disponível. Confira a abertura do PDF em ambos os idiomas, um selo enviado pelo painel e o canal de contato desejado. Use o campo de telefone para ativar o WhatsApp. O relatório local de auditoria está em `auditorias/` nos ambientes que conservam essa pasta.

## Atualizar uma instalação que já tem visitantes

- Reserve uma janela com os escritores antigos parados. Antes do primeiro boot da nova versão, faça uma cópia privada consistente do volume legado e separe o arquivo de segredos. Inclua os JSONL originais nessa cópia **apenas** se o plano de rollback e a política de privacidade exigirem. O snapshot pode conter diálogos e IPs integrais. Defina acesso e prazo de eliminação para ele.
- Preserve os JSONs, uploads e a configuração de usuário do volume anterior. No primeiro boot, a API importa dos JSONL apenas métricas recentes. Após o commit da migração, remove os arquivos de histórico bruto correspondentes. O estado permite retomar uma migração interrompida. A reversão para a aplicação antiga com seu histórico exige o snapshot anterior.
- Os templates são usados na inicialização dos documentos ausentes. Textos, links, telefone e currículos já publicados devem ser revisados pelo editor. A imagem do frontend exclui PDFs locais ignorados pelo Git. Se a publicação antiga dependia de arquivos em `frontend/public`, envie esses PDFs pelo painel e salve a revisão.
- Faça novo login. As sessões da versão antiga são substituídas pelo registro de sessões revogáveis. Confira prontidão, upload, publicação, leitura de um projeto e contadores recentes antes de encerrar a janela.

Atualizações posteriores podem ser instaladas com `git pull --ff-only` seguido de `docker compose up -d --build`. Após alterar o `.env`, recrie os serviços que consomem as variáveis. Por exemplo, para trocar as credenciais de administração e do túnel, use `docker compose up -d --force-recreate backend cloudflared`. A porta local e o endereço de confiança do túnel também exigem recriar o frontend quando mudam. Confirme o acesso HTTPS e a saúde da API. [Comportamento de restart no Docker Compose](https://docs.docker.com/reference/cli/docker/compose/restart/)

### Trocar a senha administrativa na VPS

Na pasta do projeto, use Python 3 e a imagem local do backend que já foi construída. O exemplo usa o nome de imagem do projeto `meu-portfolio`. A ferramenta pede a senha no terminal e grava o hash no `.env`. O contêiner usado para calcular o hash roda sem rede. O usuário administrativo continua sendo o valor de `ADMIN_USER`.

```bash
unset ADMIN_PASSWORD_HASH
python3 ops/senha_admin.py meu-portfolio-backend:latest &&
docker compose --env-file .env up -d --no-build --wait --wait-timeout 180
```

As sessões administrativas abertas continuam válidas até o logout ou a expiração. Para conferir a nova senha, entre pelo domínio HTTPS em uma janela privativa.

## Backup e restauração

Use [ops/backup.py](ops/backup.py) com Python 3.12 no host, pelo usuário que tem acesso ao volume. O utilitário copia documentos, uploads, estado do motor e métricas. A cópia do banco usa a API de backup do SQLite. As cotas efêmeras e as sessões ficam fora do material a restaurar. O manifesto SHA-256 permite conferir os arquivos. Mantenha o `.env` e as credenciais de borda no seu mecanismo de segredos.

Para obter um ponto consistente entre anexos, documentos e banco, pare os escritores. Escolha um destino novo de backup. Exemplo para a instalação em `/srv/portfolio/data`:

```bash
docker compose stop backend
python3 ops/backup.py create /srv/portfolio/data /srv/backups/portfolio-2026-12-12
docker compose up -d backend
```

Confira a recuperação antes de precisar dela. O destino de restauração precisa ser novo.

```bash
python3 ops/backup.py restore /srv/backups/portfolio-2026-12-12 /srv/portfolio/data-restaurada
```

Ajuste o proprietário do diretório restaurado ao UID/GID configurado. Para usá-lo, aponte `PORTFOLIO_HOST_DATA_DIR` ao destino validado, recrie o backend e confira prontidão, conteúdo e PDFs. Guarde uma segunda cópia com acesso restrito em armazenamento independente da VPS. A implantação padrão usa um único host.

## Contratos da API

| Rotas | Uso |
|---|---|
| `GET /api/portfolio`, `POST /api/chat`, `POST /api/analytics/track` | Conteúdo público, pergunta com `message` e `lang` (`pt` ou `en`) e evento `page_view`. |
| `GET /api/health/live`, `GET /api/health/ready` | Verificação do processo e prontidão dos dados e do armazenamento. |
| `GET` ou `HEAD /api/uploads/{category}/{filename}` | Mídia publicada pelo console. O Nginx encaminha imagens e PDFs à API. |
| `GET /api/admin/turnstile-key`, `POST /api/admin/login`, `POST /api/admin/logout` | Chave pública do desafio, abertura e revogação da sessão. |
| `GET /api/admin/stats`, `GET /api/admin/logs`, `POST /api/admin/retention/purge` | Métricas, histórico mínimo paginado por `limit` e `offset`, e expurgo. O painel informa o alcance da exportação. |
| `GET` ou `POST /api/admin/interpreter` | Consulta e alteração entre os motores configurados. |
| `GET /api/admin/config?filename=…`, `POST /api/admin/config` | A leitura devolve `ETag`. Envie essa revisão em `If-Match` junto de `filename` e `content`. Uma revisão desatualizada recebe 412. |
| `POST /api/admin/upload-file`, `POST /api/admin/delete-file` | Anexos com nome único e validação no servidor. A publicação do documento atualiza a referência. São aceitos PDFs de até 15 MiB, PNG/JPEG/WebP de até 5 MiB e SVGs estáticos de até 256 KiB. O perfil SVG permite desenhos, gradientes e sombras locais. |

Os limites por visitante são compartilhados entre workers. A janela de um minuto permite 5 tentativas de login, 30 mensagens e 20 eventos de telemetria. A identidade encaminhada é aceita apenas através do proxy explicitamente configurado. O backend de produção exige HTTPS nas origens permitidas e emite cookie `HttpOnly`, `Secure`, `SameSite=Lax` e escopo `/api/admin`.

## Desenvolvimento e verificação

**Backend** · Python 3.12, a partir da raiz. Use um diretório local separado dos dados publicados. Para exercitar o console, defina também `ADMIN_USER` e `ADMIN_PASSWORD` no ambiente local de desenvolvimento.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --require-hashes -r backend/requirements.txt
export ENV=development
export PORTFOLIO_DATA_DIR="$(mktemp -d)"
python -m uvicorn main:app --app-dir backend --port 8000
```

No PowerShell use `.\.venv\Scripts\Activate.ps1`, `$env:ENV='development'` e `$env:PORTFOLIO_DATA_DIR` apontando a um diretório de trabalho novo.

**Frontend** · Node 24 LTS, em outro terminal.

```bash
cd frontend
npm ci
npm run dev
```

O Vite serve a interface em `http://localhost:5173` e encaminha `/api/` para `127.0.0.1:8000`. O build de produção usa o mesmo lock do npm e entrega as fontes pelo próprio domínio. O código de configuração dos limites está em [rate_limit.py](backend/core/rate_limit.py), a borda em [nginx.conf](frontend/nginx.conf) e os controles dos contêineres em [docker-compose.yml](docker-compose.yml).

A [CI](.github/workflows/verify.yml) executa lint, build, auditoria npm, testes de backend, restauração e navegação com Nginx. Para reproduzir os testes de backend a partir da raiz:

```bash
PYTHONPATH=backend python -m unittest discover -s backend/tests -v
python -m unittest discover -s tests -p 'test_*.py' -v
```

O teste de ponta a ponta usa Docker, uma porta em loopback e o Chromium do Playwright. Instale o Playwright em um ambiente de teste separado, execute `python -m playwright install chromium` e depois `python tests/smoke.py` na raiz. Ele cria e encerra a própria stack com arquivos sintéticos. As credenciais do site não são necessárias.

As dependências diretas de Python estão em `backend/requirements.in`. Para atualizar, use `uv pip compile --upgrade --universal --python-version 3.12 --generate-hashes backend/requirements.in -o backend/requirements.txt`, revise o diff e reconstrua as imagens. Ao atualizar as imagens base, revise tag e digest em conjunto e repita a suíte.

## Contato

[Portfólio de Christian Sousa](https://christiansousa.dev) · [LinkedIn](https://www.linkedin.com/in/christiansousasilva/) · [GitHub](https://github.com/christiansousadev) · [E-mail](mailto:christiansousadev@gmail.com)
