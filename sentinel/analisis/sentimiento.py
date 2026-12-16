import logging
import re
from functools import lru_cache

logger = logging.getLogger(__name__)

_POSITIVE = re.compile(
    r"\b(gracias|bien|feliz|alabado|bendito|recuperado|controlado|apagado el incendio)\b",
    re.IGNORECASE,
)
_NEGATIVE = re.compile(
    r"\b(miedo|terror|horrible|urgente|peligro|herido|muerto|disparos|incendio|inundación|asalto|robó)\b",
    re.IGNORECASE,
)

_ML_LABEL_MAP = {
    "POS": "positive",
    "NEG": "negative",
    "NEU": "neutral",
    "positive": "positive",
    "negative": "negative",
    "neutral": "neutral",
}


@lru_cache(maxsize=1)
def _load_pysentimiento():
    from pysentimiento import create_analyzer

    logger.info("Loading pysentimiento Spanish sentiment model...")
    return create_analyzer(task="sentiment", lang="es")


class SentimentAnalyzer:
    def __init__(self, *, ml_enabled: bool = True, ml_blend_weight: float = 0.75) -> None:
        self.ml_enabled = ml_enabled
        self.ml_blend_weight = max(0.0, min(1.0, ml_blend_weight))
        self._ml = None
        self._ml_failed = False

    def analyze(self, text: str, category_is_incident: bool) -> tuple[str, float, str]:
        kw_label, kw_score = self._analyze_keyword(text, category_is_incident)

        if not self.ml_enabled or self._ml_failed:
            return kw_label, kw_score, "keyword-v1"

        try:
            ml_label, ml_score = self._analyze_ml(text)
        except Exception as exc:
            logger.warning("ML sentiment failed, using keywords: %s", exc)
            self._ml_failed = True
            return kw_label, kw_score, "keyword-v1"

        if ml_label == kw_label:
            blended = min(0.98, (ml_score + kw_score) / 2 + 0.05)
            return ml_label, blended, "hybrid-agree-v1"

        w = self.ml_blend_weight
        score = ml_score * w + kw_score * (1 - w)
        label = ml_label if ml_score >= kw_score else kw_label
        if abs(ml_score - kw_score) < 0.12:
            label = ml_label
        return label, min(0.98, score), "hybrid-blend-v1"

    def _analyze_keyword(self, text: str, category_is_incident: bool) -> tuple[str, float]:
        pos_hits = len(_POSITIVE.findall(text))
        neg_hits = len(_NEGATIVE.findall(text))

        if neg_hits > pos_hits:
            return "negative", min(0.95, 0.55 + 0.1 * neg_hits)
        if pos_hits > neg_hits:
            return "positive", min(0.9, 0.5 + 0.1 * pos_hits)
        if category_is_incident:
            return "negative", 0.6
        return "neutral", 0.5

    def _ensure_ml(self) -> None:
        if self._ml is None:
            self._ml = _load_pysentimiento()

    def _analyze_ml(self, text: str) -> tuple[str, float]:
        self._ensure_ml()
        snippet = text[:512].strip()
        if not snippet:
            return "neutral", 0.5

        result = self._ml.predict(snippet)
        raw_label = getattr(result, "output", None) or getattr(result, "label", "NEU")
        if isinstance(raw_label, list):
            raw_label = raw_label[0]
        label = _ML_LABEL_MAP.get(str(raw_label).upper(), "neutral")
        if hasattr(raw_label, "lower"):
            label = _ML_LABEL_MAP.get(raw_label.lower(), label)

        probas = getattr(result, "probas", None) or getattr(result, "scores", None)
        score = 0.65
        if isinstance(probas, dict):
            score = float(max(probas.values()))
        elif probas is not None:
            try:
                score = float(max(probas))
            except (TypeError, ValueError):
                pass

        return label, score
