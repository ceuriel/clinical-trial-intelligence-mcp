# LibreChat + Modal + Multi-Provider Models

This guide connects LibreChat to the live Modal deployment of this MCP server and enables a broader set of model providers in LibreChat.

Live MCP server:

```text
https://ceuriel--clinical-trial-intelligence-mcp-web.modal.run/mcp
```

Health check:

```text
https://ceuriel--clinical-trial-intelligence-mcp-web.modal.run/healthz
```

## 1. LibreChat prerequisites

LibreChat's recommended local setup uses Docker.

Official setup guide:

- https://www.librechat.ai/docs/quick_start/local_setup
- https://www.librechat.ai/docs/local/docker

## 2. Configure LibreChat

In your LibreChat project:

1. Copy `librechat.modal.ceuriel.yaml.example` from this repository to LibreChat as `librechat.yaml`.
2. Merge `librechat.openai.env.example` into LibreChat's `.env`.
3. Create or update `docker-compose.override.yml` to mount `librechat.yaml`.

The included `librechat.modal.ceuriel.yaml.example` does two things:

- Keeps your Modal MCP server connected in `mcpServers`
- Opens up multiple LibreChat providers:
  - built-in endpoints via `.env`: OpenAI, Anthropic, Google, Assistants
  - custom endpoints via `librechat.yaml`: Groq, Mistral, OpenRouter, xAI, Deepseek

It also keeps a default OpenAI model spec named `OpenAI Safe 10k` that caps:

- input/context tokens with `maxContextTokens: 10000`
- output tokens with `max_tokens: 10000`

Example override:

```yaml
services:
  api:
    volumes:
      - type: bind
        source: ./librechat.yaml
        target: /app/librechat.yaml
```

## 3. Provider setup

LibreChat supports several providers through its `.env` file plus `librechat.yaml`.

Simplest options for the built-in providers:

- `OPENAI_API_KEY=user_provided`
- `ANTHROPIC_API_KEY=user_provided`
- `GOOGLE_KEY=user_provided`
- `ASSISTANTS_API_KEY=user_provided`
- `OPENAI_API_KEY=sk-...`

Custom endpoints in the included `librechat.yaml` are also ready for:

- `GROQ_API_KEY=user_provided`
- `MISTRAL_API_KEY=user_provided`
- `OPENROUTER_KEY=user_provided`
- `XAI_API_KEY=user_provided`
- `DEEPSEEK_API_KEY=user_provided`

If you use `user_provided`, LibreChat lets each user enter their own provider key through the web UI.

The `OpenAI Safe 10k` default applies at LibreChat startup, so new chats begin with the 10k/10k OpenAI token limits unless you intentionally switch away from that preset/spec.

Reference:

- https://www.librechat.ai/docs/quick_start/custom_endpoints

## 4. Start LibreChat

From the LibreChat project:

```bash
docker compose up -d
```

Then open:

```text
http://localhost:3080
```

## 5. Use the MCP server

Once LibreChat is running:

1. Select any enabled endpoint/model.
2. Open the MCP server picker in chat.
3. Enable `Clinical Trial Intelligence`.
4. Ask questions that should call the server's tools.

## Notes

- The Modal MCP hostname must stay in `mcpSettings.allowedDomains`.
- Additional providers still require valid keys from those providers, whether server-side or user-provided.
- Any change to `librechat.yaml` or `.env` requires a LibreChat restart.
- This repository does not include the LibreChat codebase itself; it provides the exact config needed to connect LibreChat to the deployed Modal MCP server.
