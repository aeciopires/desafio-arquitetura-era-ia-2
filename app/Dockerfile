FROM python:3.12-slim

# Versão do projeto: vem do arquivo VERSION da raiz (contexto de build "root").
ARG APP_VERSION=local
LABEL org.opencontainers.image.title="vereda-assistant" \
      org.opencontainers.image.description="Assistente de RH e benefícios da Vereda RH" \
      org.opencontainers.image.version="${APP_VERSION}"

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --from=root VERSION /srv/VERSION
COPY assistant ./assistant
COPY knowledge_base ./knowledge_base

RUN useradd --uid 10001 --no-create-home app
USER app

EXPOSE 8080
CMD ["uvicorn", "assistant.main:app", "--host", "0.0.0.0", "--port", "8080"]
