FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    COMPUTER_AI_DB_PATH=/data/computer_ai.sqlite3

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt \
    && useradd --create-home --uid 10001 appuser \
    && mkdir -p /data \
    && chown -R appuser:appuser /data /app

COPY computer_ai /app/computer_ai
USER appuser
EXPOSE 8787
CMD ["uvicorn", "computer_ai.main:app", "--host", "0.0.0.0", "--port", "8787"]
