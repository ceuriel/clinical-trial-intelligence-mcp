# Clinical Trial Intelligence MCP Server

Clinical Trial Intelligence MCP is a Python `FastMCP` server for oncology trial intelligence. It combines public biomedical data sources, normalizes them into a shared trial model, computes benchmark and landscape views, and can optionally run exploratory counterfactual analysis using DoWhy.

The project is designed to work well in three modes:

- as a local development server
- as a remotely hosted MCP server for LibreChat or other MCP clients
- as a CI/CD-friendly service deployable to Modal or Google Cloud Run

## What It Does

- Benchmarks oncology trials by indication, phase, sponsor, and status
- Compares competitor trials using descriptive public-data features
- Builds publication and target-disease landscape snapshots
- Highlights crowded versus underserved segments using transparent heuristics
- Estimates recruitment complexity proxies from enrollment and geography
- Runs exploratory counterfactual scenarios over registry-derived trial design variables

## Public Data Sources

The server stays within public data boundaries and can operate with or without BioMCP:

- BioMCP CLI or BioMCP HTTP service
- ClinicalTrials.gov API
- PubMed E-utilities
- Open Targets GraphQL API
- openFDA drug label API

If BioMCP is not available, the retrieval path automatically falls back to direct ClinicalTrials.gov queries.

## Architecture At A Glance

```text
                         +---------------------------+
                         |      MCP Client UI        |
                         | LibreChat / OpenAI / etc. |
                         +-------------+-------------+
                                       |
                                       | Streamable HTTP
                                       v
                    +----------------------------------------------+
                    |  Starlette App + FastMCP Transport Layer     |
                    |  clinical_trial_intelligence_mcp/server.py   |
                    +--------------------+-------------------------+
                                         |
          +------------------------------+-------------------------------+
          |                              |                               |
          v                              v                               v
 +--------------------+     +--------------------------+     +----------------------+
 | Tool Registration  |     | Shared Settings + Cache  |     | Transport Security   |
 | benchmark, compare |     | config.py, cache.py      |     | allowed hosts/origins|
 +--------------------+     +--------------------------+     +----------------------+
          |
          v
 +-------------------------------------------------------------------------+
 | Service Layer                                                           |
 | biomcp_adapter.py  clinicaltrials.py  analytics.py  pubmed.py           |
 | opentargets.py    openfda.py          causal.py                         |
 +-------------------------------------------------------------------------+
          |
          v
 +-------------------------------------------------------------------------+
 | Normalized Pydantic Models                                              |
 | TrialRecord, SourceCitation, BenchmarkResponse, CounterfactualResponse  |
 +-------------------------------------------------------------------------+
```

## Request Lifecycle

1. An MCP client calls a tool over `POST /mcp`.
2. `FastMCP` routes the call to the registered Python function in [clinical_trial_intelligence_mcp/server.py](./clinical_trial_intelligence_mcp/server.py).
3. The tool reads shared settings from [clinical_trial_intelligence_mcp/config.py](./clinical_trial_intelligence_mcp/config.py) and may hit the TTL cache first.
4. Trial retrieval runs through `BioMCPAdapter`, which prefers BioMCP and falls back to direct `ClinicalTrials.gov` access.
5. The raw upstream payloads are normalized into `TrialRecord` objects.
6. Analytics or causal services transform those records into response payloads plus citations.
7. `FastMCP` serializes the result back to JSON-RPC over streamable HTTP.

## Core Modules

| Module | Responsibility |
| --- | --- |
| [clinical_trial_intelligence_mcp/server.py](./clinical_trial_intelligence_mcp/server.py) | App bootstrap, tool registration, cache wiring, Starlette routes |
| [clinical_trial_intelligence_mcp/config.py](./clinical_trial_intelligence_mcp/config.py) | Environment-backed runtime settings |
| [clinical_trial_intelligence_mcp/models.py](./clinical_trial_intelligence_mcp/models.py) | Shared normalized data contracts |
| [clinical_trial_intelligence_mcp/services/biomcp_adapter.py](./clinical_trial_intelligence_mcp/services/biomcp_adapter.py) | BioMCP integration plus fallback orchestration |
| [clinical_trial_intelligence_mcp/services/clinicaltrials.py](./clinical_trial_intelligence_mcp/services/clinicaltrials.py) | Direct ClinicalTrials.gov querying and normalization |
| [clinical_trial_intelligence_mcp/services/analytics.py](./clinical_trial_intelligence_mcp/services/analytics.py) | Benchmarking, sponsor comparison, whitespace heuristics |
| [clinical_trial_intelligence_mcp/services/pubmed.py](./clinical_trial_intelligence_mcp/services/pubmed.py) | Publication search and citation extraction |
| [clinical_trial_intelligence_mcp/services/opentargets.py](./clinical_trial_intelligence_mcp/services/opentargets.py) | Target-disease association lookup |
| [clinical_trial_intelligence_mcp/services/openfda.py](./clinical_trial_intelligence_mcp/services/openfda.py) | Label context lookup |
| [clinical_trial_intelligence_mcp/services/causal.py](./clinical_trial_intelligence_mcp/services/causal.py) | DoWhy structural causal model and counterfactual scoring |
| [clinical_trial_intelligence_mcp/utils/cache.py](./clinical_trial_intelligence_mcp/utils/cache.py) | In-memory TTL cache |
| [clinical_trial_intelligence_mcp/utils/text.py](./clinical_trial_intelligence_mcp/utils/text.py) | Text normalization helpers |

## Code Walkthrough

### 1. Transport And App Bootstrap

The server starts by creating a `FastMCP` instance and then mounting the streamable HTTP transport inside a Starlette app:

```python
mcp = FastMCP(
    'Clinical Trial Intelligence MCP',
    instructions=(
        'Provide public-data-only oncology trial intelligence. '
        'Never make speculative BioNTech recommendations. '
        'Cite source provenance in every answer and clearly label exploratory counterfactual outputs.'
    ),
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.allowed_origins,
    ),
)

mcp_http_app = mcp.streamable_http_app()
```

That transport is then wrapped with a lightweight Starlette app exposing:

- `POST /mcp` for MCP tool calls
- `GET /healthz` for health checks

### 2. Retrieval Fallback Strategy

The retrieval layer is intentionally resilient. It tries BioMCP first when available, then falls back to direct ClinicalTrials.gov calls:

```python
def search_trials(self, indication, phase=None, sponsor=None, status=None, limit=None):
    mode = self.settings.biomcp_mode.lower()
    if mode == 'cli' and self.is_available():
        try:
            return self._search_trials_cli(indication, phase, sponsor, status, limit)
        except Exception:
            pass
    return self.ctgov.search_studies(
        indication=indication,
        phase=phase,
        sponsor=sponsor,
        status=status,
        limit=limit,
    )
```

This keeps the production path flexible:

- `cli` mode for local BioMCP usage
- `http` mode for remote BioMCP
- `off` mode for pure public-API fallback

### 3. Feature Engineering For Benchmarking

Normalized trial records are converted into a dataframe so downstream analytics can stay compact and composable:

```python
rows.append({
    'trial_id': t.trial_id,
    'phase': t.phase or 'Unknown',
    'status': t.overall_status or 'Unknown',
    'sponsor': t.sponsor or 'Unknown',
    'enrollment': t.enrollment,
    'biomarker_required': int(bool(t.biomarkers) or keyword_flags(text_blob, ['biomarker', 'PD-L1', 'EGFR', 'ALK', 'HER2'])),
    'combination_therapy': int(_is_combination(t)),
    'randomized': int(_is_randomized(t)),
    'control_arm_present': int(_has_control_arm(t)),
    'countries_count': len(t.countries),
    'publication_count': len(t.publications),
    'has_results': int(bool(t.has_results)),
})
```

From there, the benchmark and whitespace tools compute:

- sponsor distributions
- phase and status breakdowns
- median enrollment
- biomarker prevalence
- heuristic segment labels

### 4. Causal Layer

Counterfactual analysis is isolated in `TrialCausalEngine`, which defines a structural causal graph over public trial-design variables:

```python
self.graph = nx.DiGraph([
    ('phase', 'randomized'),
    ('phase', 'control_arm_present'),
    ('phase', 'enrollment'),
    ('phase', 'success_proxy'),
    ('sponsor_type', 'enrollment'),
    ('sponsor_type', 'success_proxy'),
    ('biomarker_required', 'enrollment'),
    ('biomarker_required', 'success_proxy'),
    ('combination_therapy', 'success_proxy'),
    ('randomized', 'success_proxy'),
    ('control_arm_present', 'success_proxy'),
    ('countries_count', 'enrollment'),
    ('countries_count', 'success_proxy'),
    ('publication_count', 'success_proxy'),
    ('has_results', 'success_proxy'),
    ('enrollment', 'success_proxy'),
])
```

Important: the outcome is explicitly a public-data proxy, not efficacy, approval probability, or clinical truth.

### 5. Deployment Surface

The Modal entrypoint is intentionally thin. It simply packages the Python source and returns the Starlette app:

```python
@app.function(**function_kwargs)
@modal.asgi_app()
def web():
    from clinical_trial_intelligence_mcp.server import create_app
    return create_app()
```

This separation keeps the core application deploy-target agnostic.

## Quick Start

### Local Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env
python -m clinical_trial_intelligence_mcp.server
```

Endpoints:

- MCP: `http://127.0.0.1:8000/mcp`
- Health: `http://127.0.0.1:8000/healthz`

### Make Targets

```bash
make install-dev
make lint
make test
make verify
make docker-build
```

### Smoke Test A Running Deployment

```bash
python scripts/smoke_test.py --base-url https://your-service.example.com
```

The smoke test validates both:

- `GET /healthz`
- `POST /mcp` with an MCP `initialize` request

## Environment Variables

The most important runtime variables are in [.env.example](./.env.example):

| Variable | Purpose |
| --- | --- |
| `HOST` / `PORT` | Bind address and listening port |
| `LOG_LEVEL` | Runtime log verbosity |
| `ALLOWED_HOSTS` / `ALLOWED_ORIGINS` | Transport security allowlists |
| `BIOMCP_MODE` | `cli`, `http`, or `off` |
| `BIOMCP_HTTP_URL` | URL for a remote BioMCP service |
| `PUBMED_EMAIL` | Required by NCBI etiquette for PubMed requests |
| `CACHE_TTL_SECONDS` | In-memory cache TTL |
| `DEFAULT_TRIAL_LIMIT` / `MAX_TRIAL_LIMIT` | Trial search bounds |
| `ENABLE_COUNTERFACTUALS` | Turns counterfactual tools on or off |

## CI/CD

This repository now includes a GitHub-friendly delivery setup:

### Continuous Integration

Workflow: [.github/workflows/ci.yml](./.github/workflows/ci.yml)

On every push and pull request, CI:

1. installs runtime and dev dependencies
2. runs `ruff`
3. compiles the package and test tree
4. runs unit and smoke-style tests
5. builds the Docker image

### Continuous Delivery

Workflow: [.github/workflows/deploy-modal.yml](./.github/workflows/deploy-modal.yml)

- manual dispatch
- authenticates with `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET`
- deploys `modal_app.py`

Recommended repository secrets and variables:

- `MODAL_TOKEN_ID`
- `MODAL_TOKEN_SECRET`
- `PUBMED_EMAIL`
- optional repo variables like `BIOMCP_MODE`, `ENABLE_COUNTERFACTUALS`, `ALLOWED_HOSTS`

Workflow: [.github/workflows/deploy-cloud-run.yml](./.github/workflows/deploy-cloud-run.yml)

- manual dispatch
- authenticates with `GCP_SERVICE_ACCOUNT_KEY`
- runs [deploy_gcp.sh](./deploy_gcp.sh)
- deploys to Cloud Run via [cloudbuild.yaml](./cloudbuild.yaml)

Recommended Cloud Run secret:

- `GCP_SERVICE_ACCOUNT_KEY`

### Dependency Hygiene

Dependabot is configured in [.github/dependabot.yml](./.github/dependabot.yml) for:

- Python dependencies
- GitHub Actions

## Container Notes

The [Dockerfile](./Dockerfile) is set up for CI/CD usage:

- Python 3.11 slim base image
- non-root runtime user
- explicit health check against `/healthz`
- minimal copied runtime files

Build locally with:

```bash
docker build -t clinical-trial-intelligence-mcp:local .
docker run --rm -p 8080:8080 --env-file .env clinical-trial-intelligence-mcp:local
```

## Deployment Options

### Modal

Deploy manually:

```bash
modal deploy modal_app.py
```

See [MODAL_DEPLOYMENT.md](./MODAL_DEPLOYMENT.md) for the deployment notes.

### Google Cloud Run

Deploy manually:

```bash
PROJECT_ID="your-gcp-project-id" \
PUBMED_EMAIL="you@example.com" \
./deploy_gcp.sh
```

See [GCP_DEPLOYMENT.md](./GCP_DEPLOYMENT.md) for the Cloud Run guide.

### LibreChat

This repo includes ready-to-adapt LibreChat config examples:

- [librechat.yaml.example](./librechat.yaml.example)
- [librechat.cloudrun.yaml.example](./librechat.cloudrun.yaml.example)
- [librechat.modal.ceuriel.yaml.example](./librechat.modal.ceuriel.yaml.example)
- [librechat.openai.env.example](./librechat.openai.env.example)
- [LIBRECHAT_DEPLOYMENT.md](./LIBRECHAT_DEPLOYMENT.md)
- [LIBRECHAT_MODAL_OPENAI.md](./LIBRECHAT_MODAL_OPENAI.md)

## Example MCP Questions

- `What are the main phase 3 melanoma trials and who sponsors them?`
- `Compare current HER2-positive breast cancer trials across sponsors.`
- `Show crowded and underserved segments in biomarker-selected NSCLC.`
- `How complex do PD-1 refractory melanoma trials look from a recruitment footprint perspective?`
- `If biomarker selection is added to this trial, how does the public-data success proxy move?`

## Guardrails

- Public-source only outputs
- No investment advice
- No speculative BioNTech recommendations
- Counterfactual results are explicitly hypothesis-generating
- Source provenance is included in the tool payloads

## Repository Structure

```text
.
├── .github/
│   ├── dependabot.yml
│   └── workflows/
│       ├── ci.yml
│       ├── deploy-cloud-run.yml
│       └── deploy-modal.yml
├── clinical_trial_intelligence_mcp/
│   ├── config.py
│   ├── models.py
│   ├── server.py
│   ├── services/
│   │   ├── analytics.py
│   │   ├── biomcp_adapter.py
│   │   ├── causal.py
│   │   ├── clinicaltrials.py
│   │   ├── openfda.py
│   │   ├── opentargets.py
│   │   └── pubmed.py
│   └── utils/
│       ├── cache.py
│       └── text.py
├── scripts/
│   └── smoke_test.py
├── tests/
│   ├── test_analytics.py
│   └── test_config_and_server.py
├── Dockerfile
├── Makefile
├── cloudbuild.yaml
├── deploy_gcp.sh
├── modal_app.py
├── pyproject.toml
├── requirements.txt
└── requirements-dev.txt
```

## Suggested GitHub Secrets

If you are publishing this repository and want one-click deploys from GitHub Actions, set:

- `MODAL_TOKEN_ID`
- `MODAL_TOKEN_SECRET`
- `PUBMED_EMAIL`
- `GCP_SERVICE_ACCOUNT_KEY`

## License And Usage

This code is intended as a public-data analysis server. Before using it in regulated or business-critical settings, validate the public-source assumptions, tune the transport security allowlists, and review the causal modeling language with your stakeholders.
