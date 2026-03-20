FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PROJECT_ROOT=/app \
    OPENCLAW_WORKSPACE=/app \
    WEB_HOST=0.0.0.0 \
    WEB_PORT=8790 \
    WEB_OUT_ROOT=/data/requests \
    TRANSIT_EPHEMERIS_DIR=/data/ephemeris

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
        poppler-utils \
        tzdata \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/requirements.txt

COPY . /app

RUN chmod +x /app/scripts/run_web_app.sh

EXPOSE 8790

CMD ["/app/scripts/run_web_app.sh", "--env-file", "/app/.env.local"]
