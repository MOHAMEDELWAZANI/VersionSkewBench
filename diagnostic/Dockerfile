FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WAREHOUSE_DOCKER=1
COPY diagnostic/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && mkdir diagnoses && chown 10001 diagnoses
COPY diagnostic diagnostic
COPY protocol protocol
COPY settings.py .
USER 10001
ENTRYPOINT ["python","-m"]
