# Security Guidelines for AI Integrations

## Least privilege
Every tool and MCP server gets only the access it needs. A search tool gets read access to one folder,
not the whole disk. Database tools use a read-only user unless writing is the whole point of the tool.

## Input validation
Validate every tool input before using it: type, length, allowed values and format.
Reject empty or whitespace-only queries, limit query length, and never build file paths or SQL from raw input.
Return a clear error message that tells the caller what a valid input looks like.

## Secrets
API keys live in environment variables or a secret store, never in code or in prompts.
Never return secrets, connection strings or stack traces in tool results.

## Personal data
Find out early whether documents contain PII (names, emails, salaries, health data).
Mask PII before it is sent to an external LLM, or use a model hosted inside the customer environment.
Keep an audit log of who asked what and which documents were used.

## Third-party MCP servers
Only connect servers from trusted sources. Read which tools a server exposes and what they can access
before adding it to a host. Prefer servers that mark their tools as read-only.
