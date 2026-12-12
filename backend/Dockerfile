# syntax=docker/dockerfile:1.7
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
FROM base AS builder
COPY requirements.txt /tmp/requirements.txt
RUN pip install --require-hashes --no-cache-dir --prefix=/install -r /tmp/requirements.txt

FROM base
ARG APP_UID=1000
ARG APP_GID=1000
RUN groupadd -g "${APP_GID}" app && useradd -u "${APP_UID}" -g app -M -d /app -s /usr/sbin/nologin app
WORKDIR /app
COPY --from=builder /install /usr/local
COPY main.py ./
COPY core/ core/
COPY routers/ routers/
COPY schemas/ schemas/
COPY services/ services/
COPY data/portfolio.json.example data/portfolio_data.json.example templates/
# COPY preserves checkout modes. The non-root worker must read code and templates.
RUN chmod -R a=rX /app && install -d -m 0750 -o app -g app /app/data
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/ready', timeout=3)"
CMD ["sh", "-c", "umask 077 && exec uvicorn main:app --host 0.0.0.0 --port 8000 --workers ${UVICORN_WORKERS:-2} --no-proxy-headers --no-access-log"]
