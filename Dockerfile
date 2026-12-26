FROM python:3.12-slim

# Nombre del micro tal como aparece en sus rutas (/api/v1/<micro>/...)
ARG MICRO=catalogue
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MICRO=${MICRO}

WORKDIR /app

# Usuario sin privilegios. El directorio personal hace falta para gunicorn.
RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN chmod +x docker-entrypoint.sh

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=40s --retries=3 \
  CMD python -c "import sys,urllib.request; urllib.request.urlopen(sys.argv[1], timeout=2)" \
      "http://127.0.0.1:8000/api/v1/${MICRO}/health" || exit 1

ENTRYPOINT ["./docker-entrypoint.sh"]
