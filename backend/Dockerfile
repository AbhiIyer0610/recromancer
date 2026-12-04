FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    RECROMANCER_PRODUCTION=true \
    RECROMANCER_DEMO_MODE=true \
    RECROMANCER_EMBEDDING_OFFLINE=true \
    RECROMANCER_EMBEDDING_CACHE_DIR=/opt/models

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install .
COPY docker/fetch_model.py docker/entrypoint.sh /app/docker/
RUN mkdir -p /opt/models \
    && python /app/docker/fetch_model.py /opt/models \
    && useradd --system --uid 10001 --no-create-home app \
    && chown -R app:app /opt/models
USER app
EXPOSE 8000
ENTRYPOINT ["/bin/sh", "/app/docker/entrypoint.sh"]
