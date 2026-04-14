from __future__ import annotations

from typing import Any

import httpx

from clinical_trial_intelligence_mcp.config import get_settings
from clinical_trial_intelligence_mcp.models import SourceCitation


class OpenTargetsClient:
    URL = 'https://api.platform.opentargets.org/api/v4/graphql'

    DISEASE_QUERY = """
    query SearchDisease($queryString: String!) {
      search(queryString: $queryString, entityNames: ["disease"], page: {index: 0, size: 5}) {
        total
        hits {
          id
          entity
          name
          description
        }
      }
    }
    """

    ASSOCIATIONS_QUERY = """
    query DiseaseAssociations($efoId: String!, $size: Int!) {
      disease(efoId: $efoId) {
        id
        name
        associatedTargets(page: {index: 0, size: $size}) {
          rows {
            target {
              approvedSymbol
              id
            }
            score
          }
        }
      }
    }
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.settings.http_timeout_seconds, headers={'User-Agent': self.settings.user_agent})

    def search_disease(self, query: str) -> dict[str, Any] | None:
        with self._client() as client:
            response = client.post(self.URL, json={'query': self.DISEASE_QUERY, 'variables': {'queryString': query}})
            response.raise_for_status()
            data = response.json()
        hits = data.get('data', {}).get('search', {}).get('hits', [])
        return hits[0] if hits else None

    def top_targets_for_disease(self, query: str, size: int = 10) -> dict[str, Any]:
        hit = self.search_disease(query)
        if not hit:
            return {'disease': None, 'targets': [], 'citations': []}

        with self._client() as client:
            response = client.post(self.URL, json={'query': self.ASSOCIATIONS_QUERY, 'variables': {'efoId': hit['id'], 'size': size}})
            response.raise_for_status()
            data = response.json()

        disease = data.get('data', {}).get('disease', {})
        rows = disease.get('associatedTargets', {}).get('rows', []) or []
        targets = [{'symbol': row.get('target', {}).get('approvedSymbol'), 'id': row.get('target', {}).get('id'), 'score': row.get('score')} for row in rows]
        return {
            'disease': disease.get('name'),
            'targets': targets,
            'citations': [SourceCitation(source='Open Targets', url='https://platform.opentargets.org/', note=f"Target-disease associations for {disease.get('name')}").model_dump()],
        }
