# Optional developer setup (§10): the AdTeam API + worker in Linux, talking to an Ollama container.
# End users never need this; they install AdTeam-Setup.exe.
FROM node:24-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN pip install --no-cache-dir uv
WORKDIR /app
COPY pyproject.toml uv.lock README* CLAUDE.md ./
COPY adteam/ adteam/
RUN uv sync --frozen --no-dev
COPY . .
COPY --from=frontend /src/frontend/dist frontend/dist
ENV ADTEAM_APP_DATA_DIR=/data/app ADTEAM_CAMPAIGNS_DIR=/data/campaigns ADTEAM_NOTIFICATIONS=false
EXPOSE 8800
# The API only listens on 127.0.0.1 by design; docker-compose publishes it through socat on 8800.
CMD ["uv", "run", "--no-sync", "python", "-c", "from adteam.api.server import serve; serve(port=8801, token=__import__('os').environ.get('ADTEAM_TOKEN','dev-token'))"]
