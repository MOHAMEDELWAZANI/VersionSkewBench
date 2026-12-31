FROM node:24-bookworm-slim
WORKDIR /app
COPY interop/package.json interop/
RUN npm --prefix interop install --no-audit --no-fund --ignore-scripts
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=0 /usr/local/bin/node /usr/local/bin/node
COPY --from=0 /app/interop/node_modules interop/node_modules
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agents agents
COPY lab lab
COPY protocol protocol
COPY settings.py .
COPY tests tests
COPY interop/probe.mjs interop/
ENTRYPOINT ["python","-B","-m","tests.chrome_bridge","--node"]
