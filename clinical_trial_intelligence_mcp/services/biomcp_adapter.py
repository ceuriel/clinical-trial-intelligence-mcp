from __future__ import annotations

import json
import shutil
import subprocess

import httpx

from clinical_trial_intelligence_mcp.config import get_settings
from clinical_trial_intelligence_mcp.models import TrialRecord
from clinical_trial_intelligence_mcp.services.clinicaltrials import ClinicalTrialsClient


class BioMCPAdapter:
    """
    Optional integration layer.

    Modes:
    - cli  : shell out to `biomcp`
    - http : call a separately running BioMCP server
    - off  : skip BioMCP entirely

    For hackathon reliability, methods fall back to direct ClinicalTrials.gov calls.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self.ctgov = ClinicalTrialsClient()

    def is_available(self) -> bool:
        mode = self.settings.biomcp_mode.lower()
        if mode == 'cli':
            return shutil.which('biomcp') is not None
        if mode == 'http':
            try:
                with httpx.Client(timeout=5.0) as client:
                    response = client.get(f"{self.settings.biomcp_http_url.rstrip('/')}/health")
                    return response.status_code == 200
            except Exception:
                return False
        return False

    def search_trials(self, indication: str, phase: str | None = None, sponsor: str | None = None, status: str | None = None, limit: int | None = None) -> list[TrialRecord]:
        mode = self.settings.biomcp_mode.lower()
        if mode == 'cli' and self.is_available():
            try:
                return self._search_trials_cli(indication, phase, sponsor, status, limit)
            except Exception:
                pass
        return self.ctgov.search_studies(indication=indication, phase=phase, sponsor=sponsor, status=status, limit=limit)

    def _search_trials_cli(self, indication: str, phase: str | None, sponsor: str | None, status: str | None, limit: int | None) -> list[TrialRecord]:
        args = ['biomcp', 'search', 'trial', '-c', indication, '--limit', str(limit or self.settings.default_trial_limit), '--json']
        if sponsor:
            args.extend(['--sponsor', sponsor])
        if status:
            args.extend(['-s', status])

        output = subprocess.check_output(args, text=True)
        payload = json.loads(output)
        items = payload.get('items') if isinstance(payload, dict) else payload
        if not isinstance(items, list):
            raise ValueError('Unexpected BioMCP payload')

        records: list[TrialRecord] = []
        for item in items:
            nct_id = item.get('nct_id') or item.get('nctId') or item.get('id')
            title = item.get('title') or item.get('briefTitle') or item.get('name') or 'Untitled trial'
            phase_value = item.get('phase')
            status_value = item.get('status') or item.get('overallStatus')
            sponsor_value = item.get('sponsor') or item.get('leadSponsor')
            enrollment = item.get('enrollment')
            try:
                enrollment_int = int(enrollment) if enrollment is not None else None
            except Exception:
                enrollment_int = None

            records.append(TrialRecord(trial_id=nct_id or 'UNKNOWN', title=title, indication=indication, phase=phase_value, overall_status=status_value, sponsor=sponsor_value, enrollment=enrollment_int, raw=item))

        if phase:
            records = [r for r in records if (r.phase or '').lower().find(phase.lower()) >= 0]
        return records
