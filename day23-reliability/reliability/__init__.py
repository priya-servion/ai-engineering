"""Reliability building blocks: error classification, retries with exponential backoff, timeouts,
rate limiting, a circuit breaker, a TTL cache, request ids, and fault injection for tests.

Everything here is plain Python (no LLM library), so it can wrap any LLM or tool call."""
