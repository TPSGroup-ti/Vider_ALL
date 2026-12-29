FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY motion_worker.py .
RUN useradd --create-home worker && chown -R worker:worker /app
USER worker
CMD ["python", "motion_worker.py"]
