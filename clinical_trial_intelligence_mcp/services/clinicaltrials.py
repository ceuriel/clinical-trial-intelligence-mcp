from __future__ import annotations

from typing import Any

import httpx

from clinical_trial_intelligence_mcp.config import get_settings
from clinical_trial_intelligence_mcp.models import SourceCitation, TrialRecord
from clinical_trial_intelligence_mcp.utils.text import compact_whitespace, join_unique, keyword_flags


class ClinicalTrialsClient:
    BASE_URL = 'https://clinicaltrials.gov/api/query/studies'

    def __init__(self) -> None:
        self.settings = get_settings()

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.settings.http_timeout_seconds, headers={'User-Agent': self.settings.user_agent})

    def search_studies(
        self,
        indication: str,
        phase: str | None = None,
        country: str | None = None,
        sponsor: str | None = None,
        status: str | None = None,
        limit: int | None = None,
    ) -> list[TrialRecord]:
        max_n = min(limit or self.settings.default_trial_limit, self.settings.max_trial_limit)
        expr_parts = [f'AREA[ConditionSearch] "{indication}"']
        if phase:
            expr_parts.append(f'AREA[Phase] "{phase}"')
        if country:
            expr_parts.append(f'AREA[LocationCountry] "{country}"')
        if sponsor:
            expr_parts.append(f'AREA[LeadSponsorName] "{sponsor}"')
        if status:
            expr_parts.append(f'AREA[OverallStatus] "{status}"')
        expr = ' AND '.join(expr_parts)

        params = {'expr': expr, 'min_rnk': 1, 'max_rnk': max_n, 'fmt': 'json'}
        with self._client() as client:
            response = client.get(self.BASE_URL, params=params)
            response.raise_for_status()
            data = response.json()

        studies = data.get('StudyFieldsResponse', {}).get('StudyFields', [])
        return [self._normalize_search_record(s) for s in studies]

    def _normalize_search_record(self, s: dict[str, Any]) -> TrialRecord:
        def first(key: str) -> str | None:
            values = s.get(key, [])
            return values[0] if values else None

        title = compact_whitespace(first('BriefTitle') or first('OfficialTitle') or '')
        conditions = s.get('Condition', []) or []
        interventions = s.get('InterventionName', []) or []
        sponsor = first('LeadSponsorName')
        biomarkers = [b for b in conditions + interventions if self._looks_like_biomarker(b)]
        countries = s.get('LocationCountry', []) or []
        pubmed_ids = s.get('ReferencePMID', []) or []
        trial_id = first('NCTId') or 'UNKNOWN'

        return TrialRecord(
            trial_id=trial_id,
            title=title,
            indication=conditions[0] if conditions else None,
            phase=first('Phase'),
            overall_status=first('OverallStatus'),
            sponsor=sponsor,
            sponsor_type=first('LeadSponsorClass'),
            enrollment=self._to_int(first('EnrollmentCount')),
            study_type=first('StudyType'),
            intervention_model=first('InterventionModel'),
            allocation=first('Allocation'),
            masking=first('Masking'),
            primary_purpose=first('PrimaryPurpose'),
            biomarkers=join_unique(biomarkers),
            drugs=join_unique(interventions),
            countries=join_unique(countries),
            start_date=first('StartDate'),
            completion_date=first('CompletionDate'),
            has_results=bool(first('ResultsFirstSubmitDate')),
            publications=join_unique(pubmed_ids),
            source_citations=[SourceCitation(source='ClinicalTrials.gov', url=f'https://clinicaltrials.gov/study/{trial_id}', note='Study registry record')],
            raw=s,
        )

    @staticmethod
    def _looks_like_biomarker(value: str) -> bool:
        candidates = ['EGFR', 'ALK', 'ROS1', 'KRAS', 'BRAF', 'HER2', 'PD-L1', 'MET', 'RET', 'NTRK', 'MSI', 'TMB']
        return keyword_flags(value, candidates)

    @staticmethod
    def _to_int(value: str | None) -> int | None:
        if value is None or value == '':
            return None
        try:
            return int(float(value))
        except ValueError:
            return None
