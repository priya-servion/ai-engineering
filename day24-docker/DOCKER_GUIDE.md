# Docker guide: build, configure, run and test

The solution design workflow (day 18 agents + day 23 reliability) as a FastAPI service in Docker.
Two images, like in the video:

| | Development | Production |
|---|---|---|
| Dockerfile | `docker/Dockerfile` | `docker/Dockerfile.prod` |
| Server | uvicorn `--reload` | gunicorn + uvicorn workers (`gunicorn.conf.py`) |
| Start | `docker compose up --build` | `docker build` + `docker run` |
| Port (host -> container) | 8080 -> 8080 | 8081 -> 8000 |
| Code | `./app` mounted, changes reload | copied into the image |
| Settings | `config/dev.env` | `config/prod.env` |
| `/docs` | on | off |
| User | root | `appuser` (uid 10001) |
| Missing API key | starts, `/v1/proposals` answers 503 | refuses to start |

Commands are for PowerShell on Windows; on Linux/Mac use `\` instead of the backtick for line breaks.

## 1. Docker setup

Install Docker Desktop (WSL 2 backend on Windows), then check:

```powershell
docker version            # client and server (engine) both answer
docker compose version    # v2.24 or newer (needed for "required: false" in docker-compose.yml)
docker run --rm hello-world
```

## 2. Files

```
day24-docker/
  app/main.py              FastAPI app: /health, /ready, /v1/info, /v1/search, /v1/proposals
  app/settings.py          settings from environment variables, checked at startup
  app/check_config.py      the same check as a command; the production entrypoint runs it before gunicorn
  app/workflow_service.py  connects to day18-agent-orchestration and day23-reliability
  docker/                  Dockerfiles, entrypoints, one .dockerignore per Dockerfile
  gunicorn.conf.py         production server settings
  docker-compose.yml       development
  config/dev.env, config/prod.env   non-secret settings (committed)
  .env.example             template for .env (the API key, never committed)
  requirements.txt         what goes into the image; requirements-dev.txt adds pytest
  smoke_test.py            calls the running container's endpoints
```

The app imports the day 18 and day 23 code, so **the build context is the repo root** (`..` from this
folder) and the Dockerfiles copy only the files they need from those folders.

## 3. Configuration and secrets

Settings are environment variables (`app/settings.py`):

| Variable | Dev | Prod | What |
|---|---|---|---|
| `APP_ENV` | development | production | switches `/docs`, the startup checks |
| `APP_PORT` | 8080 | 8000 | port inside the container |
| `LOG_LEVEL` | DEBUG | INFO | |
| `LLM_MODE` | groq | groq | `offline` = rule-based stand-in, development only |
| `SUPERVISOR_MODE` | rules | llm | day 18 supervisor; rules = fewer LLM calls while developing |
| `LLM_CALL_TIMEOUT_S`, `MAX_REQUEST_CHARS` | 20, 4000 | 20, 4000 | |
| `WEB_CONCURRENCY`, `GUNICORN_TIMEOUT` | - | 2, 200 | gunicorn workers and worker timeout |
| `GROQ_API_KEY` | `.env` | `.env` | the only secret |

How the key is kept out of the image and the repo:

- It is only in `.env`, which is in `.gitignore`. Create it from the template: `copy .env.example .env`.
- The Dockerfiles have no `ENV` or `ARG` for it and copy files one by one (no `COPY . .`), and the
  `.dockerignore` files exclude `.env` from the build context as well.
- It is passed when the container **starts** (`env_file` / `--env-file`), so it is in the running
  container's environment but not in any image layer.
- `/v1/info` and the startup log say `groq_api_key_set: true/false`, never the value; `Settings` hides it
  from `repr`.
- Careful with `docker compose config` and `docker inspect <container>`: both print the environment,
  key included. Don't paste their output into a ticket or the check-in.
- In a real deployment the key would come from the platform's secret store (e.g. Azure Key Vault,
  Kubernetes secret) instead of a file.

Check it after building (both should print nothing):

```powershell
docker history --no-trunc solution-api:prod | Select-String -Pattern "gsk_|GROQ_API_KEY"
docker run --rm --entrypoint sh solution-api:prod -c "find / -name '.env' -not -path '/proc/*' 2>/dev/null; env | grep GROQ"
```

## 4. Development: docker compose

```powershell
cd day24-docker
copy .env.example .env          # then put your key in .env
docker compose up --build
```

Open http://localhost:8080/docs. Edit `app/main.py` on the host (e.g. the `VERSION`), save, and
`http://localhost:8080/v1/info` shows the change after the reload, without a rebuild.

Without a key: set `LLM_MODE=offline` in `.env` and the workflow runs with the rule-based stand-in.

Other commands:

```powershell
docker compose logs -f                                  # follow the logs
docker compose exec solution-api sh                     # a shell inside the container
docker compose exec solution-api pip list               # what is installed
docker compose down                                     # stop and remove the container
```

A package installed with `docker compose exec ... pip install` (like in the video) is gone after
`docker compose down`; add it to `requirements.txt` and rebuild to keep it.

## 5. Production image

From the **repo root**:

```powershell
docker build -f day24-docker/docker/Dockerfile.prod -t solution-api:prod .
docker images solution-api

docker run -d --name solution-api-prod -p 8081:8000 `
  --env-file day24-docker/config/prod.env --env-file day24-docker/.env `
  solution-api:prod

docker ps                                                         # STATUS shows (healthy) after ~20s
docker inspect --format "{{.State.Health.Status}}" solution-api-prod
docker logs solution-api-prod
```

Stop and remove: `docker rm -f solution-api-prod`.

## 6. Test the endpoints

```powershell
cd day24-docker
python smoke_test.py                                        # dev container, port 8080
python smoke_test.py http://localhost:8081 --name prod      # production container
```

9 checks (health, ready, info without the key, search, validation errors, request id, 404, a full
workflow run). Results: `results/api_test_dev.md`, `results/api_test_prod.md`. `--skip-llm` leaves out the
workflow run.

By hand:

```powershell
Invoke-RestMethod http://localhost:8080/health
Invoke-RestMethod http://localhost:8080/ready
Invoke-RestMethod -Method Post http://localhost:8080/v1/search -ContentType "application/json" -Body '{"query": "on-prem hosting"}'
```

Unit tests (no Docker, no key): `pip install -r requirements-dev.txt` then `pytest`.

## 7. Logs and troubleshooting

Everything goes to stdout: the app's request log (`request_id=... status=... ms=...`), the workflow's
progress lines, and gunicorn's access log. The `X-Request-ID` response header matches the
`request_id` in the log and in the report. Save them for the check-in:

```powershell
docker logs solution-api-prod > results\container_logs_prod.txt 2>&1
```

| What you see | Cause | Fix |
|---|---|---|
| `CONFIG ERROR: GROQ_API_KEY is missing ...`, container exits | production started without `--env-file .env` | add `--env-file day24-docker/.env` |
| `... still the placeholder from .env.example` | `.env` copied but not filled in | put the real key in `.env` |
| `COPY failed: ... day18-agent-orchestration ... not found` | built from the wrong folder | build from the repo root, or use `docker compose` from `day24-docker` |
| `Bind for 0.0.0.0:8080 failed: port is already allocated` | another container or app on that port | `docker ps`, stop it, or map another host port (`-p 8082:8000`) |
| `/v1/proposals` answers 503 `llm_not_configured` | dev container without a key | key in `.env`, or `LLM_MODE=offline` |
| `AUTH` / `401` in the workflow log | the key is wrong or revoked | new key in `.env`, restart the container |
| `ModuleNotFoundError` at startup | a file the app imports is not copied in the Dockerfile | add a `COPY` line, rebuild |
| `WORKER TIMEOUT` in gunicorn's log | a run took longer than `GUNICORN_TIMEOUT` | raise it in `config/prod.env` (keep it above day 18's 180s run budget) |
| `env_file ... required` error from compose | Docker Compose older than v2.24 | update Docker Desktop |
| container `unhealthy` | `/health` doesn't answer on `APP_PORT` | `docker logs`, check `APP_PORT` matches the `-p` mapping |
| `/bin/sh^M: bad interpreter` | `.sh` saved with Windows line endings | the Dockerfiles already strip `\r`; rebuild |

## 8. Clean up

```powershell
docker compose down
docker rm -f solution-api-prod
docker image rm solution-api:dev solution-api:prod
```
