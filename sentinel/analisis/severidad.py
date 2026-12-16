from sentinel.configuracion.taxonomia import (
    CATEGORY_PRIOR_SEVERITY,
    INCIDENT_CATEGORIES,
    SEVERITY_KEYWORDS,
    PostCategory,
)
from sentinel.extraccion.modelos import EngagementMetrics
from sentinel.validacion.esquemas import SeverityResult


class SeverityScorer:
    def score(
        self,
        *,
        text: str,
        category: PostCategory,
        confidence: float,
        metrics: EngagementMetrics,
    ) -> SeverityResult:
        base = CATEGORY_PRIOR_SEVERITY.get(category, 0)
        level = base
        lowered = text.lower()

        keyword_hits: list[dict[str, int | str]] = []
        for keyword, boost in SEVERITY_KEYWORDS.items():
            if keyword in lowered:
                level += boost
                keyword_hits.append({"palabra": keyword, "incremento": boost})

        reactions = metrics.reactions or metrics.likes
        engagement_bonus: dict[str, int] = {}
        if reactions >= 500:
            level += 2
            engagement_bonus["reacciones_500"] = 2
        elif reactions >= 100:
            level += 1
            engagement_bonus["reacciones_100"] = 1
        if metrics.likes >= 200:
            level += 1
            engagement_bonus["me_gusta_200"] = 1
        if metrics.comments >= 50:
            level += 1
            engagement_bonus["comentarios_50"] = 1
        if metrics.shares >= 30:
            level += 1
            engagement_bonus["compartidos_30"] = 1

        confidence_bonus = 0
        if confidence >= 0.85 and category in INCIDENT_CATEGORIES:
            level += 1
            confidence_bonus = 1

        level = max(0, min(5, level))

        factores = {
            "prioridad_categoria": base,
            "categoria": category.value,
            "palabras_clave": keyword_hits,
            "engagement": engagement_bonus,
            "bonus_alta_confianza": confidence_bonus,
            "confianza_clasificacion": round(confidence, 3),
            "nivel_final": level,
        }
        return SeverityResult(level=level, factores=factores)
