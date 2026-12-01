FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENFLASH_HOST=0.0.0.0 \
    OPENFLASH_PORT=8080 \
    OPENFLASH_ACCESS_USERNAME=openflash \
    OPENFLASH_ACCESS_PASSWORD=1041

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz')"

CMD ["python", "-m", "openflash", "--host", "0.0.0.0", "--port", "8080"]
