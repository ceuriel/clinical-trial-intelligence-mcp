# Google Cloud Run deployment guide

This project is prepared for **Google Cloud Run** and this is the recommended Google Cloud Platform deployment path for LibreChat.

## 1. Prerequisites

- Google Cloud project
- Billing enabled
- `gcloud` CLI installed and authenticated
- Artifact Registry, Cloud Build, and Cloud Run APIs enabled

## 2. Recommended region

For an EU-centric hackathon setup:
- `europe-west3` (Frankfurt)

## 3. One-command deployment

```bash
chmod +x deploy_gcp.sh
PROJECT_ID="your-gcp-project-id" \
PUBMED_EMAIL="you@example.com" \
./deploy_gcp.sh
```

Recommended defaults for LibreChat:

- `BIOMCP_MODE=off` for the simplest first deployment
- `ENABLE_COUNTERFACTUALS=true`
- `MEMORY=1Gi`
- `TIMEOUT=300`

The deploy script prints the final Cloud Run service URL and the exact MCP URL:

```text
https://<service-hash>-<region>.a.run.app/mcp
```

## 4. Manual deployment path

Enable services:

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
```

Create Docker repository:

```bash
gcloud artifacts repositories create clinical-trial-intelligence \
  --repository-format=docker \
  --location=europe-west3
```

Build and deploy:

```bash
gcloud builds submit \
  --config cloudbuild.yaml \
  --substitutions=_REGION=europe-west3,_REPOSITORY=clinical-trial-intelligence,_IMAGE=mcp-server,_SERVICE=clinical-trial-intelligence-mcp,_CPU=1,_MEMORY=1Gi,_TIMEOUT=300,_BIOMCP_MODE=off,_BIOMCP_HTTP_URL=http://127.0.0.1:8080,_PUBMED_EMAIL=you@example.com,_ENABLE_COUNTERFACTUALS=true
```

## 5. Environment variables

Set these in Cloud Run if needed:

- `HOST=0.0.0.0`
- `PORT=8080`
- `LOG_LEVEL=INFO`
- `BIOMCP_MODE=off` or `cli` or `http`
- `BIOMCP_HTTP_URL=http://...` if using an external BioMCP service
- `PUBMED_EMAIL=...`
- `ENABLE_COUNTERFACTUALS=true`

## 6. LibreChat integration

After deployment, get the public service URL:

```bash
gcloud run services describe clinical-trial-intelligence-mcp \
  --region=europe-west3 \
  --format='value(status.url)'
```

Use that hostname in LibreChat. Example:

```yaml
mcpSettings:
  allowedDomains:
    - "YOUR_CLOUD_RUN_HOSTNAME"

mcpServers:
  clinical-trial-intelligence:
    type: streamable-http
    url: "https://YOUR_CLOUD_RUN_HOSTNAME/mcp"
    timeout: 120000
    serverInstructions: true
```

This repository includes a starter file for that:

- `librechat.cloudrun.yaml.example`

## 7. Notes

- Cloud Run injects `PORT`; the server is already configured to honor it.
- If you want BioMCP as a separate service, deploy it independently and set `BIOMCP_MODE=http`.
- If you want a single-service MVP, set `BIOMCP_MODE=off`; direct API fallbacks will still work.
- For production, tighten ingress and auth instead of `--allow-unauthenticated`.
- The preferred public MCP endpoint is `/mcp`.
- `GET /healthz` is available for simple health checks.
