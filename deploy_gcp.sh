#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-}"
REGION="${REGION:-europe-west3}"
REPOSITORY="${REPOSITORY:-clinical-trial-intelligence}"
SERVICE="${SERVICE:-clinical-trial-intelligence-mcp}"
IMAGE="${IMAGE:-mcp-server}"
CPU="${CPU:-1}"
MEMORY="${MEMORY:-1Gi}"
TIMEOUT="${TIMEOUT:-300}"
BIOMCP_MODE="${BIOMCP_MODE:-off}"
BIOMCP_HTTP_URL="${BIOMCP_HTTP_URL:-http://127.0.0.1:8080}"
PUBMED_EMAIL="${PUBMED_EMAIL:-your-email@example.com}"
ENABLE_COUNTERFACTUALS="${ENABLE_COUNTERFACTUALS:-true}"

if [[ -z "$PROJECT_ID" ]]; then
  echo "Set PROJECT_ID first."
  exit 1
fi

gcloud config set project "$PROJECT_ID"

gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com

gcloud artifacts repositories create "$REPOSITORY" \
  --repository-format=docker \
  --location="$REGION" \
  --description="Docker repo for Clinical Trial Intelligence MCP" || true

gcloud builds submit \
  --config cloudbuild.yaml \
  --substitutions=_REGION="$REGION",_REPOSITORY="$REPOSITORY",_IMAGE="$IMAGE",_SERVICE="$SERVICE",_CPU="$CPU",_MEMORY="$MEMORY",_TIMEOUT="$TIMEOUT",_BIOMCP_MODE="$BIOMCP_MODE",_BIOMCP_HTTP_URL="$BIOMCP_HTTP_URL",_PUBMED_EMAIL="$PUBMED_EMAIL",_ENABLE_COUNTERFACTUALS="$ENABLE_COUNTERFACTUALS"

SERVICE_URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
MCP_URL="${SERVICE_URL}/mcp"

echo "Cloud Run service deployed: $SERVICE_URL"
echo "LibreChat MCP URL: $MCP_URL"
echo
echo "Use this in librechat.yaml:"
echo "mcpSettings:"
echo "  allowedDomains:"
echo "    - \"$(printf '%s' "$SERVICE_URL" | sed -E 's#^https?://([^/]+).*$#\1#')\""
echo "mcpServers:"
echo "  clinical-trial-intelligence:"
echo "    type: streamable-http"
echo "    url: \"$MCP_URL\""
echo "    timeout: 120000"
echo "    serverInstructions: true"
