# Modal deployment guide

This repository can be deployed on Modal as a public ASGI app.

The Modal entrypoint is:

```text
modal_app.py
```

It serves the existing Starlette MCP app and exposes:

- `/mcp` as the preferred MCP endpoint
- `/healthz` for health checks

## 1. Prerequisites

- A Modal account
- The Modal CLI installed and authenticated

Check your login:

```bash
modal profile current
```

If needed, log in:

```bash
modal token new
modal profile activate default
```

## 2. Optional configuration

If you want to provide runtime configuration, create a local `.env` file before deployment.

Example:

```bash
cp .env.example .env
```

Useful values:

- `PUBMED_EMAIL=you@example.com`
- `BIOMCP_MODE=off`
- `ENABLE_COUNTERFACTUALS=true`
- `ALLOWED_HOSTS=ceuriel--clinical-trial-intelligence-mcp-web.modal.run`

When `.env` exists, `modal_app.py` injects it into the deployed app using `modal.Secret.from_dotenv(".env")`.

## 3. Deploy

From this repository:

```bash
modal deploy modal_app.py
```

Modal will print a public URL for the deployed web app.

Current deployed example:

```text
https://ceuriel--clinical-trial-intelligence-mcp-web.modal.run
```

## 4. MCP endpoint

Take the deployed Modal URL and append `/mcp`.

Example:

```text
https://ceuriel--clinical-trial-intelligence-mcp-web.modal.run/mcp
```

Health check:

```text
https://ceuriel--clinical-trial-intelligence-mcp-web.modal.run/healthz
```

## 5. LibreChat configuration

```yaml
mcpSettings:
  allowedDomains:
    - "ceuriel--clinical-trial-intelligence-mcp-web.modal.run"

mcpServers:
  clinical-trial-intelligence:
    title: "Clinical Trial Intelligence"
    type: streamable-http
    url: "https://ceuriel--clinical-trial-intelligence-mcp-web.modal.run/mcp"
    timeout: 120000
    serverInstructions: true
```

## Notes

- Modal provides a stable HTTPS endpoint, which matches OpenAI and LibreChat MCP expectations.
- For the simplest first deploy, keep `BIOMCP_MODE=off`.
- If you later want to protect the endpoint, Modal supports proxy auth tokens and standard application-level auth.
