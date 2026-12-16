from __future__ import annotations

import re

from sentinel.configuracion.taxonomia import CATEGORY_LABELS_ES, PostCategory


def _rx(p: str) -> re.Pattern[str]:
    return re.compile(p, re.IGNORECASE)


_STRONG: list[tuple[re.Pattern[str], PostCategory, float]] = [
    (
        _rx(
            r"\b(cruz azul|liga mx|chivas|am[eé]rica|pumas|gol\b|f[uú]tbol|aficionados festejan)\b"
        ),
        PostCategory.DEPORTES,
        5.0,
    ),
    (
        _rx(r"\b(encuesta|careo electoral|diputad[oa]|morena|pan\b|pri\b|votaci[oó]n)\b"),
        PostCategory.POLITICA,
        4.0,
    ),
    (_rx(r"\b(concierto|cazzu|tour\b|estadio\b|sobre mi tumba)\b"), PostCategory.ESPECTACULO, 5.0),
    (
        _rx(r"\b(el mencho|cartel de jalisco|narco\b|huachicol|narcomenudeo)\b"),
        PostCategory.NARCOTRAFICO,
        4.0,
    ),
    (
        _rx(r"\b(teatro\b|obra de teatro|escena cultural|puesta en escena)\b"),
        PostCategory.CULTURA,
        4.0,
    ),
    (
        _rx(r"\b(riña|pelea|golpeó|patada en el rostro|agredi[oó]|tentativa de homicidio)\b"),
        PostCategory.VIOLENCIA,
        4.0,
    ),
    (_rx(r"\b(estrangulad|feminicidio|fue asesinad)\b"), PostCategory.FEMINICIDIO, 5.0),
    (_rx(r"\b(homicidio|asesinato|ejecutaron|mataron a)\b"), PostCategory.HOMICIDIO, 4.0),
    (
        _rx(r"\b(tren embiste|locomotora|vías del tren|ferrocarril)\b"),
        PostCategory.TREN_FERROCARRIL,
        5.0,
    ),
    (
        _rx(r"\b(choque|accidente vial|volcadura|atropellad|carambola)\b"),
        PostCategory.ACCIDENTE,
        3.5,
    ),
    (_rx(r"\b(apag[oó]n|corte de luz|sin luz|cfe\b.*apagon)\b"), PostCategory.CORTE_LUZ, 4.0),
    (
        _rx(r"\b(alcalde|gobernador|municipio de quer[eé]taro|secretar[ií]a de|semujeres)\b"),
        PostCategory.GOBIERNO,
        2.5,
    ),
    (_rx(r"\bconvenio de colaboraci[oó]n\b"), PostCategory.GOBIERNO, 3.0),
    (_rx(r"\b(sat en|oficina m[oó]vil del sat)\b"), PostCategory.GOBIERNO, 4.0),
    (_rx(r"\b(inmobiliaria|fraccionamiento|vivienda\b.*denuncia)\b"), PostCategory.INMUEBLES, 3.0),
    (_rx(r"\b(iglesia\b.*robo|robo en iglesia)\b"), PostCategory.DELITO, 4.0),
]

_PENALIZE: list[tuple[PostCategory, re.Pattern[str], PostCategory, float]] = [
    (
        PostCategory.BLOQUEO,
        _rx(r"\b(liga mx|cruz azul|f[uú]tbol|encuesta electoral|teatro|concierto)\b"),
        PostCategory.BLOQUEO,
        -6.0,
    ),
    (
        PostCategory.DESAPARECIDO,
        _rx(r"\b(tumba|concierto|cazzu|el mencho|escondite|#envideo)\b"),
        PostCategory.DESAPARECIDO,
        -6.0,
    ),
    (
        PostCategory.DESAPARECIDO,
        _rx(r"\b(desaparecid|no localizad|se busca|alerta amber)\b"),
        PostCategory.DESAPARECIDO,
        0.0,
    ),
    (
        PostCategory.VIOLENCIA,
        _rx(r"\b(teatro|convenio|semujeres|foro|evoluci[oó]n del derecho)\b"),
        PostCategory.VIOLENCIA,
        -5.0,
    ),
    (
        PostCategory.EDUCACION,
        _rx(r"\b(semujeres|secretar[ií]a de las mujeres|convenio)\b"),
        PostCategory.EDUCACION,
        -4.0,
    ),
    (
        PostCategory.INCENDIO,
        _rx(r"\b(educaci[oó]n|escuela|usebeq|sep\b)\b"),
        PostCategory.INCENDIO,
        -3.0,
    ),
    (
        PostCategory.CORTE_LUZ,
        _rx(r"\b(metro de madrid|derecho familiar|niñas, niños)\b"),
        PostCategory.CORTE_LUZ,
        -5.0,
    ),
    (
        PostCategory.TRAFICO,
        _rx(r"\b(carrito a|gracias a mis amigas|oficina m[oó]vil)\b"),
        PostCategory.TRAFICO,
        -5.0,
    ),
    (
        PostCategory.SERVICIOS,
        _rx(r"\b(excelente domingo|atenci[oó]n ciudadana hasta)\b"),
        PostCategory.SERVICIOS,
        -4.0,
    ),
]

_BLOQUEO_VIAL = _rx(
    r"\b(bloqueo\b.*(carretera|vial|57|manifest)|"
    r"(carretera|vialidad).{0,40}bloqueo|"
    r"cierre de v[ií]a|bloqueo vial|plant[oó]n en la v[ií]a)\b"
)


def boost_scores_from_context(
    text: str, scores: dict[PostCategory, float]
) -> dict[PostCategory, float]:
    for pattern, category, weight in _STRONG:
        if pattern.search(text):
            scores[category] = scores.get(category, 0.0) + weight

    for victim, pattern, _, delta in _PENALIZE:
        if pattern.search(text):
            if victim == PostCategory.DESAPARECIDO and _rx(
                r"\b(desaparecid|no localizad|alerta amber)\b"
            ).search(text):
                continue
            scores[victim] = scores.get(victim, 0.0) + delta

    if _BLOQUEO_VIAL.search(text):
        scores[PostCategory.BLOQUEO] = scores.get(PostCategory.BLOQUEO, 0.0) + 3.0
    elif _rx(r"\bbloqueo\b").search(text) and not _BLOQUEO_VIAL.search(text):
        scores[PostCategory.BLOQUEO] = scores.get(PostCategory.BLOQUEO, 0.0) - 2.0

    return scores


def refine_category(
    text: str,
    category: PostCategory,
    label_es: str,
    confidence: float,
    scores: dict[PostCategory, float],
) -> tuple[PostCategory, str, float]:
    adjusted = boost_scores_from_context(text, dict(scores))
    ranked = sorted(adjusted.items(), key=lambda x: x[1], reverse=True)
    best_cat, best_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0

    if best_score < 1.0:
        return category, label_es, confidence

    margin = best_score - max(adjusted.get(category, 0.0), second_score)
    if best_cat != category and (margin >= 1.5 or adjusted.get(category, 0.0) < 1.0):
        new_conf = min(0.95, 0.5 + best_score * 0.1)
        return best_cat, CATEGORY_LABELS_ES[best_cat], new_conf

    return category, label_es, confidence
