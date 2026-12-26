FROM python:3.12-slim-bookworm
WORKDIR /opt/gatewise
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock && useradd --uid 11001 --create-home monitor
COPY --chown=monitor:monitor . .
RUN sha256sum -c models/SHA256SUMS && mkdir -p data recordings && chown monitor:monitor data recordings
USER monitor
EXPOSE 3000
HEALTHCHECK --interval=30s CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:3000/',timeout=3)"
CMD ["python","-m","uvicorn","app:app","--host","0.0.0.0","--port","3000","--no-access-log","--no-proxy-headers"]
