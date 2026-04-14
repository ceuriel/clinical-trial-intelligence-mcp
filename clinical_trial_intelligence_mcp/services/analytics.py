from __future__ import annotations

from collections import Counter
from statistics import median
from typing import Any

import pandas as pd

from clinical_trial_intelligence_mcp.models import BenchmarkResponse, SourceCitation, TrialRecord
from clinical_trial_intelligence_mcp.utils.text import join_unique, keyword_flags


def trials_to_frame(trials: list[TrialRecord]) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for t in trials:
        text_blob = ' '.join([t.title or '', t.indication or '', ' '.join(t.drugs), ' '.join(t.biomarkers), t.intervention_model or '', t.primary_purpose or ''])
        rows.append({
            'trial_id': t.trial_id,
            'title': t.title,
            'indication': t.indication,
            'phase': t.phase or 'Unknown',
            'status': t.overall_status or 'Unknown',
            'sponsor': t.sponsor or 'Unknown',
            'sponsor_type': t.sponsor_type or 'Unknown',
            'enrollment': t.enrollment,
            'study_type': t.study_type or 'Unknown',
            'intervention_model': t.intervention_model or 'Unknown',
            'allocation': t.allocation or 'Unknown',
            'masking': t.masking or 'Unknown',
            'primary_purpose': t.primary_purpose or 'Unknown',
            'biomarker_required': int(bool(t.biomarkers) or keyword_flags(text_blob, ['biomarker', 'PD-L1', 'EGFR', 'ALK', 'HER2'])),
            'combination_therapy': int(_is_combination(t)),
            'randomized': int(_is_randomized(t)),
            'control_arm_present': int(_has_control_arm(t)),
            'countries_count': len(t.countries),
            'publication_count': len(t.publications),
            'has_results': int(bool(t.has_results)),
        })
    return pd.DataFrame(rows)


def _is_randomized(t: TrialRecord) -> bool:
    return 'random' in (t.allocation or '').lower() or 'parallel' in (t.intervention_model or '').lower()


def _has_control_arm(t: TrialRecord) -> bool:
    text_blob = ' '.join([t.title or '', t.intervention_model or '', t.primary_purpose or '']).lower()
    return any(k in text_blob for k in ['control', 'placebo', 'comparator', 'standard of care'])


def _is_combination(t: TrialRecord) -> bool:
    if len(t.drugs) >= 2:
        return True
    title = (t.title or '').lower()
    return any(k in title for k in [' plus ', ' and ', ' combination', ' combo '])


def benchmark(indication: str, trials: list[TrialRecord], phase_filter: str | None = None, geography_filter: str | None = None) -> BenchmarkResponse:
    df = trials_to_frame(trials)
    if phase_filter and not df.empty:
        df = df[df['phase'].str.contains(phase_filter, case=False, na=False)]

    sponsor_counts = Counter(df['sponsor'].tolist()) if not df.empty else Counter()
    biomarkers = join_unique([b for t in trials for b in t.biomarkers])

    non_null_enrollment = [int(v) for v in df['enrollment'].dropna().tolist()] if not df.empty else []
    median_enrollment = float(median(non_null_enrollment)) if non_null_enrollment else None

    sample_cols = ['trial_id', 'title', 'phase', 'status', 'sponsor', 'enrollment']
    sample_trials = df[sample_cols].head(10).to_dict(orient='records') if not df.empty else []

    citations: list[SourceCitation] = []
    for t in trials[:5]:
        citations.extend(t.source_citations)

    return BenchmarkResponse(
        indication=indication,
        phase_filter=phase_filter,
        geography_filter=geography_filter,
        total_trials=int(len(df)),
        by_phase={str(k): int(v) for k, v in Counter(df['phase']).items()} if not df.empty else {},
        by_status={str(k): int(v) for k, v in Counter(df['status']).items()} if not df.empty else {},
        by_sponsor={str(k): int(v) for k, v in sponsor_counts.most_common(10)},
        median_enrollment=median_enrollment,
        biomarkers_seen=biomarkers[:25],
        sample_trials=sample_trials,
        citations=citations[:10],
    )


def compare_trials_by_sponsor(trials: list[TrialRecord]) -> dict[str, Any]:
    df = trials_to_frame(trials)
    if df.empty:
        return {'rows': [], 'summary': {}}

    grouped = (
        df.groupby('sponsor', dropna=False)
        .agg(
            trials=('trial_id', 'count'),
            median_enrollment=('enrollment', 'median'),
            randomized_share=('randomized', 'mean'),
            combo_share=('combination_therapy', 'mean'),
            biomarker_share=('biomarker_required', 'mean'),
            results_share=('has_results', 'mean'),
            publication_mean=('publication_count', 'mean'),
        )
        .reset_index()
        .sort_values(['trials', 'results_share'], ascending=[False, False])
    )
    rows = grouped.fillna(0).to_dict(orient='records')
    return {'rows': rows, 'summary': {'top_sponsors_by_trial_count': rows[:10]}}


def whitespace_analysis(trials: list[TrialRecord]) -> dict[str, Any]:
    df = trials_to_frame(trials)
    if df.empty:
        return {'segments': [], 'heuristic': 'No trials found'}

    segment_rows = []
    by_phase = df.groupby('phase')
    for phase, subset in by_phase:
        volume = int(len(subset))
        biomarker_share = float(subset['biomarker_required'].mean())
        results_share = float(subset['has_results'].mean())
        publish_density = float(subset['publication_count'].mean())
        opportunity_label = _opportunity_label(volume, biomarker_share, results_share)
        segment_rows.append({
            'phase': phase,
            'trial_volume': volume,
            'biomarker_share': round(biomarker_share, 3),
            'results_share': round(results_share, 3),
            'publication_density': round(publish_density, 3),
            'heuristic_label': opportunity_label,
        })

    segment_rows.sort(key=lambda x: (x['heuristic_label'], -x['trial_volume']))
    return {
        'segments': segment_rows,
        'heuristic': 'Underserved = lower trial volume with some signs of evidence maturity; Crowded = high trial volume with limited differentiation.',
    }


def _opportunity_label(volume: int, biomarker_share: float, results_share: float) -> str:
    if volume >= 20 and results_share < 0.25:
        return 'crowded_low_signal'
    if volume < 8 and (biomarker_share > 0.2 or results_share > 0.2):
        return 'underserved_promising'
    if volume < 8:
        return 'underserved_low_signal'
    return 'balanced'
