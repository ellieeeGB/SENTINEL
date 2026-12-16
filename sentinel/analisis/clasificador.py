import logging
from functools import lru_cache

from sentinel.analisis.ajustes_categoria import refine_category
from sentinel.analisis.clasificador_por_reglas import (
    classify_by_rules,
    score_categories,
)
from sentinel.configuracion.taxonomia import (
    CATEGORY_LABELS_ES,
    NOISE_CATEGORIES,
    PostCategory,
)

logger = logging.getLogger(__name__)

_LABEL_TO_CATEGORY = {v: k for k, v in CATEGORY_LABELS_ES.items()}
_ML_TEXT_MAX = 512


@lru_cache(maxsize=4)
def _load_classifier(model_name: str):
    from transformers import pipeline

    logger.info("Loading zero-shot classifier %s (first run may download model)...", model_name)
    return pipeline(
        "zero-shot-classification",
        model=model_name,
        device=-1,
    )


class CategoryClassifier:
    def __init__(
        self,
        *,
        model_name: str = "AyoubChLin/distilbert-base-multilingual-cased-zeroshot-nli",
        hypothesis_template: str = "Este texto trata sobre {}.",
    ) -> None:
        self.model_name = model_name
        self.hypothesis_template = hypothesis_template
        self._classifier = None
        self._labels_es = list(CATEGORY_LABELS_ES.values())

    def _ensure_loaded(self) -> None:
        if self._classifier is None:
            self._classifier = _load_classifier(self.model_name)

    def _classify_ml(self, text: str) -> tuple[PostCategory, str, float, dict[str, float]]:
        self._ensure_loaded()
        snippet = text[:_ML_TEXT_MAX]
        result = self._classifier(
            snippet,
            self._labels_es,
            multi_label=True,
            hypothesis_template=self.hypothesis_template,
        )
        scores_top3: dict[str, float] = {}
        for label, score in zip(result["labels"][:5], result["scores"][:5]):
            cat = _LABEL_TO_CATEGORY.get(label)
            if cat:
                scores_top3[cat.value] = float(score)

        label_es = result["labels"][0]
        confidence = float(result["scores"][0])
        category = _LABEL_TO_CATEGORY.get(label_es, PostCategory.SIN_CLASIFICAR)
        return category, label_es, confidence, scores_top3

    def classify(self, text: str) -> tuple[PostCategory, str, float, str, dict[str, float]]:
        rule_cat, rule_label, rule_conf, rule_scores = classify_by_rules(text)
        scores = score_categories(text)
        from sentinel.analisis.ajustes_categoria import boost_scores_from_context

        scores = boost_scores_from_context(text, scores)
        rule_strength = max(scores.values(), default=0.0)

        try:
            ml_cat, ml_label, ml_conf, ml_scores = self._classify_ml(text)
        except Exception as exc:
            logger.warning("ML classifier failed, using rules only: %s", exc)
            cat, label, conf = refine_category(text, rule_cat, rule_label, rule_conf, scores)
            return cat, label, conf, "rules", rule_scores

        merged_scores: dict[str, float] = {}
        for key in set(rule_scores) | set(ml_scores):
            merged_scores[key] = rule_scores.get(key, 0) * 0.15 + ml_scores.get(key, 0) * 0.85

        if rule_strength >= 2.5 and rule_cat not in NOISE_CATEGORIES:
            if rule_cat == ml_cat:
                conf = min(0.98, max(rule_conf, ml_conf) + 0.08)
                cat, label, conf = refine_category(text, rule_cat, rule_label, conf, scores)
                return cat, label, conf, "hybrid_agree", merged_scores
            if ml_conf < 0.72:
                cat, label, conf = refine_category(
                    text, rule_cat, rule_label, min(0.92, rule_conf + 0.05), scores
                )
                return cat, label, conf, "rules_override", merged_scores

        if ml_conf >= 0.62 and rule_strength < 1.5:
            cat, label, conf = refine_category(text, ml_cat, ml_label, ml_conf, scores)
            return cat, label, conf, "ml", merged_scores

        if rule_strength >= 1.5 and rule_cat not in {
            PostCategory.SIN_CLASIFICAR,
            PostCategory.RUIDO_OTRO,
            PostCategory.RUIDO_ENGAGEMENT,
        }:
            conf = min(0.88, (rule_conf + ml_conf) / 2 + 0.05)
            cat, label, conf = refine_category(text, rule_cat, rule_label, conf, scores)
            return cat, label, conf, "hybrid_rules", merged_scores

        if rule_cat in NOISE_CATEGORIES and rule_strength >= 2.0:
            cat, label, conf = refine_category(text, rule_cat, rule_label, rule_conf, scores)
            return cat, label, conf, "rules_noise", merged_scores

        cat, label, conf = refine_category(text, ml_cat, ml_label, ml_conf * 0.95, scores)
        return cat, label, conf, "ml+context", merged_scores
