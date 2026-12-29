FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
WORKDIR /app
COPY brilla_ai_agent/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY brilla_ai_agent/main.py ./main.py
COPY brilla_ai_agent/self_evolving.py ./self_evolving.py
COPY brilla_ai_agent/discovery.py ./discovery.py
COPY brilla_ai_agent/omnia ./omnia
COPY cristal_update_api.py ./cristal_update_api.py
COPY cristal_update_service.py ./cristal_update_service.py
COPY brilla_runtime_worker.py ./brilla_runtime_worker.py
RUN useradd --create-home appuser && mkdir -p /app/data /app/cristal_chain && chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/', timeout=3)" || exit 1
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
