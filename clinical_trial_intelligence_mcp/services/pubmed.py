from __future__ import annotations

from typing import Any

import httpx

from clinical_trial_intelligence_mcp.config import get_settings
from clinical_trial_intelligence_mcp.models import SourceCitation


class PubMedClient:
    SEARCH_URL = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi'
    SUMMARY_URL = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi'

    def __init__(self) -> None:
        self.settings = get_settings()

    def _client(self) -> httpx.Client:
        return httpx.Client(timeout=self.settings.http_timeout_seconds, headers={'User-Agent': self.settings.user_agent})

    def search_publications(self, indication: str, drug_terms: list[str] | None = None, max_results: int = 10) -> list[dict[str, Any]]:
        query_parts = [f'("{indication}"[Title/Abstract])']
        for term in drug_terms or []:
            query_parts.append(f'("{term}"[Title/Abstract])')
        query_parts.append('(clinical trial[Publication Type] OR trial[Title/Abstract])')
        query = ' AND '.join(query_parts)

        params = {
            'db': 'pubmed',
            'retmode': 'json',
            'retmax': max_results,
            'term': query,
            'tool': self.settings.pubmed_tool,
            'email': self.settings.pubmed_email,
        }
        with self._client() as client:
            response = client.get(self.SEARCH_URL, params=params)
            response.raise_for_status()
            data = response.json()
            ids = data.get('esearchresult', {}).get('idlist', [])
            if not ids:
                return []
            summary = client.get(self.SUMMARY_URL, params={'db': 'pubmed', 'retmode': 'json', 'id': ','.join(ids), 'tool': self.settings.pubmed_tool, 'email': self.settings.pubmed_email})
            summary.raise_for_status()
            payload = summary.json()

        results: list[dict[str, Any]] = []
        for pmid in ids:
            item = payload.get('result', {}).get(pmid)
            if not item:
                continue
            results.append({
                'pmid': pmid,
                'title': item.get('title'),
                'pubdate': item.get('pubdate'),
                'source': item.get('source'),
                'authors': [a.get('name') for a in item.get('authors', []) if a.get('name')],
                'citation': SourceCitation(source='PubMed', url=f'https://pubmed.ncbi.nlm.nih.gov/{pmid}/', note=item.get('title')).model_dump(),
            })
        return results
