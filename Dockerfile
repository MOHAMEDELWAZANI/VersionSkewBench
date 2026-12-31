FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WAREHOUSE_DOCKER=1 REQUIRE_SDK=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && python -c "from a2a.types import SendMessageRequest"
COPY agents agents
COPY protocol protocol
COPY benchmark benchmark
COPY console console
COPY web web
COPY main.py settings.py verify_live.py ./
RUN mkdir runs diagnoses && chown 10001 runs diagnoses
USER 10001
ENTRYPOINT ["python", "main.py"]
