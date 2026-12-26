# Day 24 - Docker packaging

The day 18 multi-agent workflow (with the day 23 reliability layer) as a FastAPI service, packaged in
Docker with a development image (uvicorn, hot reload, docker compose) and a production image
(gunicorn, non-root user, health check), settings from environment variables, and the API key kept
out of the image.

Why this app and not the day 9 RAG API: day 9 uses sentence-transformers, which pulls in PyTorch
(an image of several GB) and downloads an embedding model at startup. The workflow only needs the Groq
API and the markdown docs, so the image stays small.

| File | What it does |
|---|---|
| `app/main.py` | FastAPI app: `/health`, `/ready`, `/v1/info`, `/v1/search`, `/v1/proposals`, request ids, error responses |
| `app/settings.py`, `app/check_config.py` | Step 4: settings from environment variables, checked before the server starts |
| `app/workflow_service.py` | Connects to `day18-agent-orchestration` and `day23-reliability` |
| `docker/Dockerfile`, `docker/entrypoint.sh` | Step 2: development image (uvicorn `--reload`) |
| `docker/Dockerfile.prod`, `docker/entrypoint.prod.sh`, `gunicorn.conf.py` | Production image (gunicorn, non-root, HEALTHCHECK) |
| `docker/*.dockerignore` | Only the needed files go into the build context; never `.env` |
| `docker-compose.yml` | Step 7: development container with the code mounted |
| `requirements.txt` | Step 3: what goes into the image (`requirements-dev.txt` adds the test tools) |
| `config/dev.env`, `config/prod.env`, `.env.example` | Steps 4-5: non-secret settings per environment; the key only in `.env` |
| `smoke_test.py` | Step 8: calls the running container -> `results/api_test_<name>.md` |
| `tests/` | pytest for the settings and the API (offline stand-in, no Docker needed) |
| `DOCKER_GUIDE.md` | Step 10: build, configure, run, test, troubleshoot (Step 9) |

Keep `day18-agent-orchestration` and `day23-reliability` next to this folder; the images copy files from them.

## Quick start

```powershell
cd day24-docker
copy .env.example .env                  # add GROQ_API_KEY
docker compose up --build               # dev: http://localhost:8080/docs
python smoke_test.py                    # in a second terminal

cd ..
docker build -f day24-docker/docker/Dockerfile.prod -t solution-api:prod .
docker run -d --name solution-api-prod -p 8081:8000 --env-file day24-docker/config/prod.env --env-file day24-docker/.env solution-api:prod
python day24-docker/smoke_test.py http://localhost:8081 --name prod
```

Details and troubleshooting: [DOCKER_GUIDE.md](DOCKER_GUIDE.md).

## Check-in

- `docker images solution-api` and `docker ps` output (image size, container healthy)
- build output of the production image
- `results/api_test_dev.md`, `results/api_test_prod.md`
- `results/container_logs_prod.txt` (`docker logs solution-api-prod`)
- the two secret checks from DOCKER_GUIDE.md section 3 (empty output)
- one troubleshooting example: production started without `--env-file .env` -> `CONFIG ERROR` in `docker logs`
- `pytest` output
