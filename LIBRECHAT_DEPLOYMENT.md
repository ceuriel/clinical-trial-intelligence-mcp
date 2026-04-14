# LibreChat deployment guide

This project is already an MCP server, so deploying it "on LibreChat" means exposing this server to LibreChat as a `streamable-http` MCP server.

Recommended endpoint:

```text
http://<host>:8080/mcp
```

Health endpoint:

```text
http://<host>:8080/healthz
```

The canonical MCP URL is `/mcp`.

## Option 1: Run it next to LibreChat with Docker Compose

1. Build this image from this repository:

```bash
docker build -t clinical-trial-intelligence-mcp:latest .
```

2. In your LibreChat deployment, copy:

- `librechat.yaml.example` to `librechat.yaml`
- `docker-compose.librechat.override.yml.example` to `docker-compose.override.yml`

3. Update the environment values in `docker-compose.override.yml`, especially:

- `PUBMED_EMAIL`
- `BIOMCP_MODE`
- `ENABLE_COUNTERFACTUALS`

4. Start LibreChat:

```bash
docker compose up -d
```

LibreChat will then connect to the MCP server over the internal Docker network at:

```text
http://clinical-trial-intelligence-mcp:8080/mcp
```

## Option 2: Use an existing public deployment

If you already deploy this server to Cloud Run, a VM, or another container platform, point LibreChat to the public URL instead:

```yaml
mcpSettings:
  allowedDomains:
    - "mcp.example.com"

mcpServers:
  clinical-trial-intelligence:
    type: streamable-http
    url: "https://mcp.example.com/mcp"
    timeout: 120000
    serverInstructions: true
```

## Option 3: Use the live Modal deployment

This repository is currently deployed on Modal at:

```text
https://ceuriel--clinical-trial-intelligence-mcp-web.modal.run/mcp
```

LibreChat config:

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

## Required LibreChat settings

LibreChat blocks localhost, private IPs, and Docker-internal hostnames unless they are explicitly allowed in `mcpSettings.allowedDomains`.

For sidecar Docker deployment, use the container name:

```yaml
mcpSettings:
  allowedDomains:
    - "clinical-trial-intelligence-mcp"
```

For a public deployment, use your public hostname instead.

## Server environment variables

Common settings for LibreChat deployments:

- `HOST=0.0.0.0`
- `PORT=8080`
- `LOG_LEVEL=INFO`
- `BIOMCP_MODE=off` for the simplest deployment, or `http` if you run BioMCP separately
- `PUBMED_EMAIL=your-email@example.com`
- `ENABLE_COUNTERFACTUALS=true`

## Notes

- This server uses streamable HTTP, which LibreChat supports directly in `mcpServers`.
- If you use a public URL, set `url` to `https://.../mcp` and add that hostname to `allowedDomains`.
- If you keep BioMCP disabled, the server still works via direct public API fallbacks.
- On Google Cloud Platform, Cloud Run is the recommended public deployment path for this repository.
- For the current Modal deployment, use `ceuriel--clinical-trial-intelligence-mcp-web.modal.run`.

## LibreChat references

- MCP servers config: https://www.librechat.ai/docs/configuration/librechat_yaml/object_structure/mcp_servers
- MCP settings and `allowedDomains`: https://www.librechat.ai/docs/configuration/librechat_yaml/object_structure/mcp_settings
- Docker override patterns: https://www.librechat.ai/docs/configuration/docker_override
