from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import networkx as nx
import numpy as np
import pandas as pd
from dowhy import gcm

from clinical_trial_intelligence_mcp.models import CounterfactualResponse, SourceCitation, TrialRecord
from clinical_trial_intelligence_mcp.services.analytics import trials_to_frame


@dataclass
class EncodingBundle:
    categorical_maps: dict[str, dict[Any, int]]
    reverse_maps: dict[str, dict[int, Any]]
    numeric_columns: list[str]


class TrialCausalEngine:
    FEATURE_COLUMNS = ['phase', 'sponsor_type', 'enrollment', 'randomized', 'control_arm_present', 'biomarker_required', 'combination_therapy', 'countries_count', 'publication_count', 'has_results']
    OUTCOME_COLUMN = 'success_proxy'

    def __init__(self) -> None:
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
        self.model = gcm.StructuralCausalModel(self.graph)
        self.encodings: EncodingBundle | None = None
        self.fitted = False

    def build_training_frame(self, trials: list[TrialRecord]) -> pd.DataFrame:
        df = trials_to_frame(trials).copy()
        if df.empty:
            return df

        ongoing_good = df['status'].str.contains('recruiting|active|completed', case=False, na=False).astype(int)
        failed = df['status'].str.contains('withdrawn|terminated|suspended', case=False, na=False).astype(int)
        pub_signal = (df['publication_count'] > 0).astype(int)
        result_signal = df['has_results'].astype(int)
        df[self.OUTCOME_COLUMN] = (((ongoing_good + pub_signal + result_signal) >= 1) & (failed == 0)).astype(int)
        cols = self.FEATURE_COLUMNS + [self.OUTCOME_COLUMN, 'trial_id', 'title', 'status', 'sponsor']
        return df[cols]

    def fit(self, training_df: pd.DataFrame) -> None:
        if training_df.empty:
            raise ValueError('No data available to fit the causal model.')
        encoded, encodings = self._encode_frame(training_df.drop(columns=['trial_id', 'title', 'status', 'sponsor']))
        self.encodings = encodings
        gcm.auto.assign_causal_mechanisms(self.model, encoded)
        gcm.fit(self.model, encoded)
        self.fitted = True

    def _encode_frame(self, df: pd.DataFrame) -> tuple[pd.DataFrame, EncodingBundle]:
        encoded = df.copy()
        categorical_maps: dict[str, dict[Any, int]] = {}
        reverse_maps: dict[str, dict[int, Any]] = {}
        numeric_columns: list[str] = []
        for col in encoded.columns:
            if pd.api.types.is_numeric_dtype(encoded[col]):
                numeric_columns.append(col)
                encoded[col] = encoded[col].fillna(0)
            else:
                categories = {value: idx for idx, value in enumerate(sorted(set(encoded[col].fillna('Unknown').astype(str).tolist())))}
                categorical_maps[col] = categories
                reverse_maps[col] = {v: k for k, v in categories.items()}
                encoded[col] = encoded[col].fillna('Unknown').astype(str).map(categories)
        return encoded, EncodingBundle(categorical_maps=categorical_maps, reverse_maps=reverse_maps, numeric_columns=numeric_columns)

    def _encode_row(self, row: pd.Series) -> pd.DataFrame:
        if not self.encodings:
            raise RuntimeError('Encodings are not available.')
        out = row.copy()
        for col, mapping in self.encodings.categorical_maps.items():
            value = str(out.get(col, 'Unknown'))
            out[col] = mapping.get(value, mapping.get('Unknown', 0))
        for col in self.encodings.numeric_columns:
            out[col] = 0 if pd.isna(out.get(col)) else out.get(col)
        return pd.DataFrame([out])

    def _counterfactual_probability(self, observed_encoded: pd.DataFrame, interventions: dict[str, Any]) -> float:
        do_map = {k: (lambda _x, v=v: v) for k, v in interventions.items()}
        samples = gcm.counterfactual_samples(self.model, interventions=do_map, observed_data=observed_encoded, num_samples_to_draw=256)
        prob = float(np.clip(samples[self.OUTCOME_COLUMN].mean(), 0.0, 1.0))
        return prob

    def analyze_trial(self, trials: list[TrialRecord], trial_id: str, interventions: dict[str, Any], citations: list[SourceCitation] | None = None) -> CounterfactualResponse:
        training_df = self.build_training_frame(trials)
        self.fit(training_df)

        raw_row = training_df[training_df['trial_id'] == trial_id]
        if raw_row.empty:
            raise ValueError(f'Trial {trial_id} was not found in the retrieved comparison set.')

        row = raw_row.iloc[0].copy()
        observed_input = row.drop(labels=['trial_id', 'title', 'status', 'sponsor'])
        encoded_observed = self._encode_row(observed_input)

        observed_prob = self._counterfactual_probability(encoded_observed, {})
        encoded_interventions: dict[str, Any] = {}
        for k, v in interventions.items():
            if self.encodings and k in self.encodings.categorical_maps:
                encoded_interventions[k] = self.encodings.categorical_maps[k].get(str(v), 0)
            else:
                encoded_interventions[k] = v

        cf_prob = self._counterfactual_probability(encoded_observed, encoded_interventions)

        return CounterfactualResponse(
            trial_id=trial_id,
            observed_proxy_probability=round(observed_prob, 4),
            counterfactual_proxy_probability=round(cf_prob, 4),
            delta=round(cf_prob - observed_prob, 4),
            interventions=interventions,
            outcome_definition='Public-data success proxy: evidence of informative progress based on non-failure status, reported results, and/or linked publications. This is not efficacy or safety.',
            assumptions=[
                'The DAG captures major design-level confounders available in public registry data.',
                'Unmeasured confounding may remain.',
                'The analysis estimates a proxy outcome on observational public data only.',
            ],
            warnings=[
                'Exploratory use only; not a regulatory, clinical, or investment forecast.',
                'Counterfactual outputs should be interpreted as hypothesis-generating.',
            ],
            citations=citations or [],
        )

    def schema(self) -> dict[str, Any]:
        return {
            'nodes': list(self.graph.nodes),
            'edges': [{'from': u, 'to': v} for u, v in self.graph.edges],
            'outcome': self.OUTCOME_COLUMN,
            'feature_columns': self.FEATURE_COLUMNS,
        }
