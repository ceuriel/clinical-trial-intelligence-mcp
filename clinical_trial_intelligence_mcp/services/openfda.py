from __future__ import annotations

from typing import Any

import httpx

from clinical_trial_intelligence_mcp.config import get_settings
from clinical_trial_intelligence_mcp.models import SourceCitation


class OpenFDAClient:
    URL = 'https://api.fda.gov/drug/label.json'

    def __init__(self) -> None:
        self.settings = get_settings()

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.settings.http_timeout_seconds, headers={'User-Agent': self.settings.user_agent})

    def search_labels(self, drug_name: str, limit: int = 5) -> dict[str, Any]:
        query = f'openfda.brand_name:"{drug_name}" OR openfda.generic_name:"{drug_name}"'
        with self._client() as client:
            response = client.get(self.URL, params={'search': query, 'limit': limit})
            if response.status_code == 404:
                return {'drug': drug_name, 'results': [], 'citations': []}
            response.raise_for_status()
            data = response.json()

        results = []
        for item in data.get('results', [])[:limit]:
            openfda = item.get('openfda', {})
            results.append({
                'brand_name': (openfda.get('brand_name') or [None])[0],
                'generic_name': (openfda.get('generic_name') or [None])[0],
                'manufacturer_name': (openfda.get('manufacturer_name') or [None])[0],
                'application_number': (openfda.get('application_number') or [None])[0],
                'indications_and_usage': (item.get('indications_and_usage') or [None])[0],
            })

        return {
            'drug': drug_name,
            'results': results,
            'citations': [SourceCitation(source='openFDA', url='https://open.fda.gov/apis/drug/', note=f'Drug labeling search for {drug_name}').model_dump()],
        }
