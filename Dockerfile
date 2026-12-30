FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir fastapi "uvicorn[standard]" pydantic
COPY app ./app
COPY eval ./eval
RUN useradd --uid 10001 --no-create-home triage \
 && mkdir -p data && chown -R triage:triage /srv
USER 10001
ENV TRIAGE_PROVIDER=auto AUDIT_LOG_PATH=data/audit.jsonl
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
