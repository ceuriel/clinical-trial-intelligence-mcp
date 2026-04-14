from __future__ import annotations

import unittest

from clinical_trial_intelligence_mcp.models import SourceCitation, TrialRecord
from clinical_trial_intelligence_mcp.services.analytics import benchmark, compare_trials_by_sponsor, whitespace_analysis
from clinical_trial_intelligence_mcp.services.causal import TrialCausalEngine


def make_trial(
    trial_id: str,
    sponsor: str,
    phase: str = 'Phase 2',
    status: str = 'Recruiting',
    enrollment: int = 100,
    biomarkers: list[str] | None = None,
    drugs: list[str] | None = None,
    countries: list[str] | None = None,
    has_results: bool = False,
    publications: list[str] | None = None,
) -> TrialRecord:
    return TrialRecord(
        trial_id=trial_id,
        title=f'{trial_id} study',
        indication='Melanoma',
        phase=phase,
        overall_status=status,
        sponsor=sponsor,
        sponsor_type='Industry',
        enrollment=enrollment,
        biomarkers=biomarkers or [],
        drugs=drugs or ['Pembrolizumab'],
        countries=countries or ['United States'],
        has_results=has_results,
        publications=publications or [],
        source_citations=[SourceCitation(source='ClinicalTrials.gov', url=f'https://clinicaltrials.gov/study/{trial_id}')],
    )


class AnalyticsTests(unittest.TestCase):
    def test_benchmark_summarizes_trials(self) -> None:
        trials = [
            make_trial('NCT0001', sponsor='Sponsor A', enrollment=120, biomarkers=['PD-L1']),
            make_trial('NCT0002', sponsor='Sponsor B', phase='Phase 3', enrollment=220, has_results=True),
        ]

        result = benchmark(indication='Melanoma', trials=trials)

        self.assertEqual(result.total_trials, 2)
        self.assertIn('Phase 2', result.by_phase)
        self.assertIn('Sponsor A', result.by_sponsor)
        self.assertGreaterEqual(len(result.citations), 1)

    def test_compare_trials_groups_by_sponsor(self) -> None:
        trials = [
            make_trial('NCT1001', sponsor='Sponsor A', enrollment=180),
            make_trial('NCT1002', sponsor='Sponsor A', enrollment=210, has_results=True),
            make_trial('NCT1003', sponsor='Sponsor B', enrollment=95),
        ]

        result = compare_trials_by_sponsor(trials)

        self.assertTrue(result['rows'])
        self.assertEqual(result['rows'][0]['sponsor'], 'Sponsor A')
        self.assertEqual(result['rows'][0]['trials'], 2)

    def test_whitespace_analysis_returns_segment_rows(self) -> None:
        trials = [
            make_trial('NCT2001', sponsor='Sponsor A', phase='Phase 1'),
            make_trial('NCT2002', sponsor='Sponsor B', phase='Phase 1', biomarkers=['EGFR']),
            make_trial('NCT2003', sponsor='Sponsor C', phase='Phase 3', has_results=True, publications=['123456']),
        ]

        result = whitespace_analysis(trials)

        self.assertIn('segments', result)
        self.assertTrue(result['segments'])

    def test_causal_schema_exposes_expected_nodes(self) -> None:
        schema = TrialCausalEngine().schema()

        self.assertIn('success_proxy', schema['nodes'])
        self.assertIn('feature_columns', schema)


if __name__ == '__main__':
    unittest.main()
