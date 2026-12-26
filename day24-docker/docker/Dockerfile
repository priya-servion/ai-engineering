# Development image: uvicorn with --reload. docker-compose.yml mounts ./app, so code changes show up
# without a rebuild. Build context is the repo root, because the app uses the day 18 and day 23 folders.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app/day24-docker

# dependencies first: this layer is reused as long as requirements.txt doesn't change
COPY day24-docker/requirements.txt .
RUN pip install -r requirements.txt

# only the files the app needs (never .env, .venv, logs or results)
COPY day18-agent-orchestration/orchestrator.py day18-agent-orchestration/knowledge_search.py \
     day18-agent-orchestration/fallbacks.py day18-agent-orchestration/schemas.py /app/day18-agent-orchestration/
COPY day18-agent-orchestration/knowledge/ /app/day18-agent-orchestration/knowledge/
COPY day23-reliability/reliable_workflow.py /app/day23-reliability/
COPY day23-reliability/reliability/ /app/day23-reliability/reliability/
COPY day24-docker/app/ ./app/

COPY day24-docker/docker/entrypoint.sh /entrypoint.sh
# a .sh checked out on Windows can have CRLF line endings, which breaks it inside Linux
RUN sed -i 's/\r$//' /entrypoint.sh && chmod +x /entrypoint.sh

EXPOSE 8080
CMD ["/entrypoint.sh"]
