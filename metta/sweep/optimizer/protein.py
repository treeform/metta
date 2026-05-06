"""Protein optimizer adapter for sweep orchestration with flat dot-path parameters."""

import logging
from typing import Any, Dict, Tuple

from metta.common.util.numpy_helpers import clean_numpy_types
from metta.sweep.parameter_config import CategoricalParameterConfig, ParameterConfig
from metta.sweep.protein import Protein
from metta.sweep.protein_config import ProteinConfig, ProteinObservation

logger = logging.getLogger(__name__)


class ProteinOptimizer:
    """Adapter for Protein optimizer using flat dot-path parameters."""

    def __init__(self, config: ProteinConfig):
        """Initialize with Protein configuration."""
        self.config = config
        # Categorical mapping: flat_key -> (value_to_index, index_to_value)
        self._categorical_maps: dict[str, Tuple[Dict[Any, int], Dict[int, Any]]] = {}
        # Numeric-only Protein dict derived from config (categoricals converted)
        self._protein_numeric_dict: dict | None = None

        if config.method != "bayes":
            raise ValueError(f"Unsupported optimization method: {config.method}. Only 'bayes' is supported.")

    def suggest(self, observations: list[ProteinObservation], n_suggestions: int = 1) -> list[dict[str, Any]]:
        """Generate hyperparameter suggestions."""
        if self._protein_numeric_dict is None:
            self._protein_numeric_dict = self._build_numeric_protein_dict_and_maps()

        protein_dict = self._protein_numeric_dict
        protein_settings = self.config.settings

        bayes_settings = {
            "max_suggestion_cost": protein_settings.max_suggestion_cost,
            "resample_frequency": protein_settings.resample_frequency,
            "num_random_samples": protein_settings.num_random_samples,
            "global_search_scale": protein_settings.global_search_scale,
            "random_suggestions": protein_settings.random_suggestions,
            "suggestions_per_pareto": protein_settings.suggestions_per_pareto,
            "seed_with_search_center": protein_settings.seed_with_search_center,
            "expansion_rate": protein_settings.expansion_rate,
            "acquisition_fn": protein_settings.acquisition_fn,
            "ucb_beta": protein_settings.ucb_beta,
            "randomize_acquisition": protein_settings.randomize_acquisition,
        }

        protein = Protein(protein_dict, **bayes_settings)

        for observation in observations:
            encoded: dict[str, Any] = {}
            for key, value in observation.suggestion.items():
                if key in self._categorical_maps:
                    value_to_index, _ = self._categorical_maps[key]
                    encoded[key] = int(value_to_index[value])
                else:
                    encoded[key] = value
            protein.observe(
                hypers=encoded,
                score=observation.score,
                cost=observation.cost,
                is_failure=observation.is_failure,
            )

        logger.info("Loaded %d observations into Protein optimizer", len(observations))

        if n_suggestions == 0:
            logger.debug("Zero suggestions requested, returning empty list")
            return []

        result = protein.suggest(n_suggestions=n_suggestions)
        suggestions: list[dict[str, Any]] = []

        if n_suggestions == 1:
            result_items = [result]
        else:
            result_items = result

        for item in result_items:
            if not isinstance(item, tuple) or len(item) != 2:
                logger.error(f"Unexpected result format from Protein.suggest: {item}", exc_info=True)
                raise ValueError(f"Expected (suggestion, info) tuple, got: {item}")
            suggestion, info = item
            decoded: dict[str, Any] = {}
            for key, value in suggestion.items():
                if key in self._categorical_maps:
                    _, index_to_value = self._categorical_maps[key]
                    decoded[key] = index_to_value[int(round(float(value)))]
                else:
                    decoded[key] = value
            suggestions.append(clean_numpy_types(decoded))
            logger.debug(f"Generated suggestion with info: {info}")

        return suggestions

    # --- Internal helpers ---
    def _build_numeric_protein_dict_and_maps(self) -> dict:
        """Create a Protein dict with categorical params converted to int_uniform.

        Parameters are expected to be flat dot-path keys.
        """
        numeric_params: dict[str, Any] = {}
        for key, value in self.config.parameters.items():
            if isinstance(value, ParameterConfig):
                numeric_params[key] = value
            elif isinstance(value, CategoricalParameterConfig):
                choices = list(value.choices)
                if len(choices) == 0:
                    raise ValueError(f"Categorical parameter '{key}' must have at least one choice")
                value_to_index = {v: i for i, v in enumerate(choices)}
                index_to_value = {i: v for i, v in enumerate(choices)}
                self._categorical_maps[key] = (value_to_index, index_to_value)
                max_idx = len(choices) - 1
                mean_idx = (max_idx) / 2.0
                numeric_params[key] = ParameterConfig(
                    min=0,
                    max=max_idx,
                    distribution="int_uniform",
                    mean=mean_idx,
                    scale="auto",
                )
            else:
                # Static values or unsupported types: ignore
                pass

        numeric_config = ProteinConfig(
            metric=self.config.metric,
            goal=self.config.goal,
            parameters=numeric_params,
            settings=self.config.settings,
        )
        return numeric_config.to_protein_dict()
