FROM python:3.13-slim
WORKDIR /service
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.docker.txt ./
RUN python -m pip install --no-cache-dir -r requirements.docker.txt && python -m pip check
COPY app/*.py app/
COPY src/*.py src/
ENV HF_HUB_OFFLINE=1 HF_HUB_CACHE=/cache/hub
EXPOSE 8000
HEALTHCHECK --start-period=180s --interval=30s --timeout=5s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=3).close()"]
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log"]
