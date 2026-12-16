# Deployment Runbook

## Environments
Keep dev, test and production separate, each with its own keys and vector store.
Never point a test environment at production data.

## Packaging
Ship each service as a container with pinned dependency versions.
Download embedding models at build time, not when the first request arrives.

## Monitoring
Track latency (p50 and p95), error rate, tokens per request and cost per day.
Alert when the no-answer rate jumps, because it usually means ingestion broke.

## Rollout
Roll out to a pilot group first and collect feedback on real questions.
Keep the previous version ready so you can roll back in minutes.

## On-prem and offline
For on-prem customers, use a locally hosted model and embeddings and check the GPU or CPU budget early.
Air-gapped sites need all models and packages copied in ahead of time.
