FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY jobhunter ./jobhunter
RUN pip install --no-cache-dir ".[web]"

RUN useradd --create-home app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8000')+'/healthz')"
# --proxy-headers so the per-IP rate limit sees the real client IP behind the host's proxy
CMD ["sh", "-c", "uvicorn jobhunter.web.app:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
