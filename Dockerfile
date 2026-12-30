# Imagem do projeto Litoral Dados e IA. Roda tudo offline com o LLM simulado (LLM_PROVIDER=fake);
# para um modelo real, passe LLM_PROVIDER, LLM_MODEL e a chave pelo .env (nunca na imagem).
FROM python:3.12-slim

ARG EXTRAS=dev
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    LITORAL_HOST=0.0.0.0 \
    LITORAL_PORT=8765

RUN useradd --create-home --uid 1000 litoral

WORKDIR /app

# Dependências primeiro, para o cache da camada sobreviver a mudanças no código
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install -e ".[${EXTRAS}]"

COPY . .
RUN mkdir -p data logs evals/results && chown -R litoral:litoral /app
USER litoral

EXPOSE 8765
# Comandos: docker compose run --rm app test | evals | lint | listar | ask "pergunta"
ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["demo"]
