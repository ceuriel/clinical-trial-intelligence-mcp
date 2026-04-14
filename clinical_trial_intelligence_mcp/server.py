from __future__ import annotations

import contextlib
from typing import Any

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from clinical_trial_intelligence_mcp.config import get_settings
from clinical_trial_intelligence_mcp.models import SourceCitation
from clinical_trial_intelligence_mcp.services.analytics import benchmark, compare_trials_by_sponsor, whitespace_analysis
from clinical_trial_intelligence_mcp.services.biomcp_adapter import BioMCPAdapter
from clinical_trial_intelligence_mcp.services.causal import TrialCausalEngine
from clinical_trial_intelligence_mcp.services.openfda import OpenFDAClient
from clinical_trial_intelligence_mcp.services.opentargets import OpenTargetsClient
from clinical_trial_intelligence_mcp.services.pubmed import PubMedClient
from clinical_trial_intelligence_mcp.utils.cache import TTLCache

load_dotenv()
settings = get_settings()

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

cache = TTLCache(ttl_seconds=settings.cache_ttl_seconds)
biomcp = BioMCPAdapter()
pubmed = PubMedClient()
opentargets = OpenTargetsClient()
openfda = OpenFDAClient()
causal_engine = TrialCausalEngine()


def _cache_key(prefix: str, **kwargs: Any) -> str:
    ordered = '|'.join(f'{k}={kwargs[k]}' for k in sorted(kwargs))
    return f'{prefix}|{ordered}'


def _collect_trials(indication: str, phase: str | None = None, sponsor: str | None = None, status: str | None = None, limit: int | None = None):
    key = _cache_key('trials', indication=indication, phase=phase, sponsor=sponsor, status=status, limit=limit)
    cached = cache.get(key)
    if cached is not None:
        return cached
    trials = biomcp.search_trials(indication=indication, phase=phase, sponsor=sponsor, status=status, limit=limit)
    cache.set(key, trials)
    return trials


def _citations_from_result(*citation_lists):
    out = []
    for items in citation_lists:
        for item in items:
            if isinstance(item, SourceCitation):
                out.append(item.model_dump())
            else:
                out.append(item)
    return out


@mcp.tool()
def server_health() -> dict[str, Any]:
    """Return server status and upstream dependency availability."""
    return {
        'name': 'Clinical Trial Intelligence MCP',
        'transport': 'streamable-http',
        'biomcp_mode': settings.biomcp_mode,
        'biomcp_available': biomcp.is_available(),
        'counterfactuals_enabled': settings.enable_counterfactuals,
        'public_sources': ['BioMCP', 'ClinicalTrials.gov', 'PubMed', 'Open Targets', 'openFDA'],
    }


@mcp.tool()
def benchmark_trials(indication: str, phase: str | None = None, geography: str | None = None, sponsor: str | None = None, status: str | None = None, limit: int = 50) -> dict[str, Any]:
    """Benchmark oncology trials by indication, phase, sponsor, and status using public registry data."""
    trials = _collect_trials(indication=indication, phase=phase, sponsor=sponsor, status=status, limit=limit)
    result = benchmark(indication=indication, trials=trials, phase_filter=phase, geography_filter=geography)
    response = result.model_dump()
    response['method_note'] = 'Primary retrieval comes from BioMCP when available, with fallback to direct ClinicalTrials.gov retrieval.'
    return response


@mcp.tool()
def compare_competitor_trials(indication: str, phase: str | None = None, sponsors: list[str] | None = None, status: str | None = None, limit_per_sponsor: int = 25) -> dict[str, Any]:
    """Compare public trial design signals across sponsors within an oncology indication."""
    all_trials = []
    if sponsors:
        for sponsor in sponsors:
            sponsor_trials = _collect_trials(indication=indication, phase=phase, sponsor=sponsor, status=status, limit=limit_per_sponsor)
            all_trials.extend(sponsor_trials)
    else:
        all_trials = _collect_trials(indication=indication, phase=phase, sponsor=None, status=status, limit=limit_per_sponsor)

    comparison = compare_trials_by_sponsor(all_trials)
    citations = []
    for trial in all_trials[:10]:
        citations.extend(trial.source_citations)

    return {
        'indication': indication,
        'phase': phase,
        'status': status,
        'sponsor_filter': sponsors,
        'comparison': comparison,
        'notes': [
            'Values are aggregated from public registry data only.',
            'This is descriptive benchmarking, not a sponsor-quality ranking.',
        ],
        'citations': _citations_from_result(citations),
    }


@mcp.tool()
def publication_landscape(indication: str, exemplar_drugs: list[str] | None = None, top_targets: int = 10, pubmed_limit: int = 10) -> dict[str, Any]:
    """Combine PubMed publication retrieval with Open Targets disease associations and optional openFDA drug-label checks for market/publication landscape context."""
    pubs = pubmed.search_publications(indication=indication, drug_terms=exemplar_drugs, max_results=pubmed_limit)
    targets = opentargets.top_targets_for_disease(indication, size=top_targets)

    fda = []
    for drug in exemplar_drugs or []:
        try:
            fda.append(openfda.search_labels(drug))
        except Exception as exc:
            fda.append({'drug': drug, 'error': str(exc), 'results': []})

    return {
        'indication': indication,
        'publications': pubs,
        'top_target_associations': targets,
        'drug_label_context': fda,
        'notes': [
            'Publication matches are broad and should be validated study by study.',
            'Open Targets provides target-disease association context, not trial outcomes.',
            'openFDA results indicate public labeling context where present.',
        ],
        'citations': _citations_from_result([p['citation'] for p in pubs], targets.get('citations', []), *[entry.get('citations', []) for entry in fda if isinstance(entry, dict)]),
    }


@mcp.tool()
def indication_whitespace(indication: str, phase: str | None = None, status: str | None = None, limit: int = 80) -> dict[str, Any]:
    """Heuristic crowded-vs-underserved analysis from public trial registry patterns."""
    trials = _collect_trials(indication=indication, phase=phase, sponsor=None, status=status, limit=limit)
    analysis = whitespace_analysis(trials)
    citations = []
    for t in trials[:10]:
        citations.extend(t.source_citations)

    return {
        'indication': indication,
        'phase': phase,
        'status': status,
        'analysis': analysis,
        'notes': [
            'Whitespace labels are heuristic only.',
            'The tool does not make strategic or forward-looking recommendations.',
        ],
        'citations': _citations_from_result(citations),
    }


@mcp.tool()
def trial_recruitment_feasibility(indication: str, phase: str | None = None, sponsors: list[str] | None = None, limit_per_group: int = 25) -> dict[str, Any]:
    """Approximate recruitment feasibility using enrollment size and country spread from public data."""
    trials = []
    if sponsors:
        for sponsor in sponsors:
            trials.extend(_collect_trials(indication=indication, phase=phase, sponsor=sponsor, limit=limit_per_group))
    else:
        trials = _collect_trials(indication=indication, phase=phase, sponsor=None, limit=limit_per_group)

    rows = []
    for t in trials:
        rows.append({
            'trial_id': t.trial_id,
            'title': t.title,
            'sponsor': t.sponsor,
            'phase': t.phase,
            'status': t.overall_status,
            'enrollment': t.enrollment,
            'countries_count': len(t.countries),
            'countries': t.countries[:12],
            'feasibility_signal': _feasibility_signal(t.enrollment, len(t.countries)),
        })
    rows.sort(key=lambda x: ((x['enrollment'] or 0), x['countries_count']), reverse=True)

    return {
        'indication': indication,
        'phase': phase,
        'sponsor_filter': sponsors,
        'recruitment_snapshot': rows[:25],
        'heuristic': 'Higher enrollment with broader geographic footprint suggests a more execution-heavy study design. This is not a direct measure of recruitment velocity.',
        'citations': _citations_from_result(*[t.source_citations for t in trials[:10]]),
    }


def _feasibility_signal(enrollment: int | None, countries_count: int) -> str:
    if (enrollment or 0) >= 500 and countries_count >= 10:
        return 'high_execution_complexity'
    if (enrollment or 0) >= 200 and countries_count >= 5:
        return 'moderate_execution_complexity'
    return 'lower_execution_complexity'


@mcp.tool()
def counterfactual_trial_scenario(indication: str, trial_id: str, phase: str | None = None, status: str | None = None, comparison_limit: int = 80, biomarker_required: bool | None = None, randomized: bool | None = None, control_arm_present: bool | None = None, combination_therapy: bool | None = None, enrollment: int | None = None, countries_count: int | None = None) -> dict[str, Any]:
    """Run exploratory counterfactual reasoning over public trial-design features using DoWhy GCM.

The outcome is a public-data success proxy, not efficacy or approval."""
    if not settings.enable_counterfactuals:
        return {'error': 'Counterfactuals are disabled by configuration.'}

    trials = _collect_trials(indication=indication, phase=phase, sponsor=None, status=status, limit=comparison_limit)

    interventions: dict[str, Any] = {}
    if biomarker_required is not None:
        interventions['biomarker_required'] = int(biomarker_required)
    if randomized is not None:
        interventions['randomized'] = int(randomized)
    if control_arm_present is not None:
        interventions['control_arm_present'] = int(control_arm_present)
    if combination_therapy is not None:
        interventions['combination_therapy'] = int(combination_therapy)
    if enrollment is not None:
        interventions['enrollment'] = int(enrollment)
    if countries_count is not None:
        interventions['countries_count'] = int(countries_count)

    citations = []
    for t in trials[:10]:
        citations.extend(t.source_citations)

    result = causal_engine.analyze_trial(trials=trials, trial_id=trial_id, interventions=interventions, citations=citations[:10])
    payload = result.model_dump()
    payload['method_note'] = 'This uses a DoWhy graphical causal model over public registry-derived features. It is hypothesis-generating only.'
    return payload


@mcp.tool()
def causal_model_schema() -> dict[str, Any]:
    """Expose the causal DAG used for counterfactual analysis."""
    schema = causal_engine.schema()
    schema['notes'] = [
        'This graph encodes trial-design assumptions, not biological truth.',
        'Nodes and edges can be extended as better public variables become available.',
    ]
    return schema


@contextlib.asynccontextmanager
async def lifespan(_app: Starlette):
    async with mcp.session_manager.run():
        yield


async def http_health(_request) -> JSONResponse:
    return JSONResponse(
        {
            'name': 'Clinical Trial Intelligence MCP',
            'status': 'ok',
            'transport': 'streamable-http',
            'preferred_endpoint': '/mcp',
            'health_endpoint': '/healthz',
        }
    )


def create_app() -> Starlette:
    app = Starlette(
        routes=[
            Route('/healthz', endpoint=http_health),
            Mount('/', app=mcp_http_app),
        ],
        lifespan=lifespan,
    )
    app = CORSMiddleware(app, allow_origins=['*'], allow_methods=['GET', 'POST', 'DELETE'], allow_headers=['*'], expose_headers=['Mcp-Session-Id'])
    return app


app = create_app()


if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port, log_level=settings.log_level.lower())
