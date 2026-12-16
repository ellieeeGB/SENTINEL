import re
from dataclasses import dataclass
from unicodedata import normalize

from sentinel.analisis.entidades import EntityExtractor
from sentinel.configuracion.taxonomia import QUERETARO_LOCATIONS
from sentinel.validacion.esquemas import EntityRecord

_NON_LOCATION = re.compile(
    r"^(querétaro|queretaro|méxico|mexico|noticias|facebook|gobierno|"
    r"policía|policia|bomberos|fiscalía|fiscalia|sspm|fge|hoy|ayer|"
    r"lunes|martes|miércoles|miercoles|jueves|viernes|sábado|sabado|domingo)$",
    re.IGNORECASE,
)

_VALID_LABELS = frozenset({"LOC", "LOCATION", "GPE"})

_MUNICIPIOS = {
    "queretaro": "Querétaro",
    "querétaro": "Querétaro",
    "corregidora": "Corregidora",
    "el marques": "El Marqués",
    "el marqués": "El Marqués",
    "san juan del rio": "San Juan del Río",
    "san juan del río": "San Juan del Río",
    "tequisquiapan": "Tequisquiapan",
    "pedro escobedo": "Pedro Escobedo",
    "amealco": "Amealco",
}

_ZONAS = {
    "juriquilla": "Juriquilla",
    "centro histórico": "Centro",
    "centro historico": "Centro",
    "bernardo quintana": "Bernardo Quintana",
    "5 de febrero": "5 de Febrero",
    "pie de la cuesta": "Pie de la Cuesta",
}

_VIALIDAD_RE = re.compile(
    r"\b(?:av\.?|avenida|boulevard|blvd\.?|calle|carretera|libramiento|"
    r"prolongaci[oó]n|paseo)\s+([a-záéíóúñ0-9 .-]{3,60})",
    re.IGNORECASE,
)
_COLONIA_RE = re.compile(
    r"\b(?:colonia|col\.?|fraccionamiento|fracc\.?)\s+([a-záéíóúñ0-9 .-]{3,60})",
    re.IGNORECASE,
)


@dataclass
class StructuredLocation:
    municipio: str | None = None
    colonia: str | None = None
    vialidad: str | None = None
    zona: str | None = None


@dataclass(frozen=True)
class LocationCandidate:
    value: str
    confidence: float
    method: str


_PAGE_LOCATION_RULES: tuple[tuple[re.Pattern[str], LocationCandidate], ...] = (
    (
        re.compile(r"\b(corregidora|el\s+pueblito)\b", re.IGNORECASE),
        LocationCandidate("Corregidora", 0.72, "page_municipality"),
    ),
    (
        re.compile(r"\b(el\s+marqu[eé]s|marques|la\s+cañada|la\s+canada)\b", re.IGNORECASE),
        LocationCandidate("El Marqués", 0.72, "page_municipality"),
    ),
    (
        re.compile(r"\b(san\s+juan\s+del\s+r[ií]o|sjr)\b", re.IGNORECASE),
        LocationCandidate("San Juan del Río", 0.72, "page_municipality"),
    ),
    (
        re.compile(r"\b(tequisquiapan|tx)\b", re.IGNORECASE),
        LocationCandidate("Tequisquiapan", 0.72, "page_municipality"),
    ),
    (
        re.compile(r"\b(pedro\s+escobedo|escobedo)\b", re.IGNORECASE),
        LocationCandidate("Pedro Escobedo", 0.72, "page_municipality"),
    ),
    (
        re.compile(r"\b(amealco)\b", re.IGNORECASE),
        LocationCandidate("Amealco", 0.72, "page_municipality"),
    ),
    (
        re.compile(r"\b(juriquilla)\b", re.IGNORECASE),
        LocationCandidate("Juriquilla", 0.76, "page_zone"),
    ),
    (
        re.compile(r"\b(quer[eé]taro|qro|municipio\s+de\s+quer[eé]taro)\b", re.IGNORECASE),
        LocationCandidate("Querétaro", 0.58, "page_scope"),
    ),
)


def _is_valid_location(text: str) -> bool:
    t = text.strip()
    if len(t) < 3 or len(t) > 80:
        return False
    if _NON_LOCATION.match(t):
        return False
    if t.isdigit():
        return False
    lower = t.lower()
    for loc in QUERETARO_LOCATIONS:
        if loc.lower() in lower or lower in loc.lower():
            return True
    if re.search(r"\b(colonia|fraccionamiento|municipio|delegación|delegacion)\b", lower):
        return True
    words = t.split()
    if len(words) >= 2 and any(w[0].isupper() for w in words if w):
        return True
    return False


def extract_best_location(text: str) -> str | None:
    candidate = infer_probable_location(text)
    return candidate.value if candidate else None


def infer_probable_location(
    text: str,
    *,
    comments: list[str] | None = None,
    page_name: str | None = None,
) -> LocationCandidate | None:
    candidates: list[LocationCandidate] = []

    text_candidate = _location_from_text(text, method_prefix="text")
    if text_candidate:
        candidates.append(text_candidate)

    if comments:
        comment_text = " ".join(c.strip() for c in comments if c and c.strip())
        comment_candidate = _location_from_text(comment_text, method_prefix="comments")
        if comment_candidate:
            candidates.append(comment_candidate)

    page_candidate = _location_from_page_name(page_name)
    if page_candidate:
        candidates.append(page_candidate)

    if not candidates:
        return None

    normalized_counts: dict[str, int] = {}
    for candidate in candidates:
        key = _location_key(candidate.value)
        normalized_counts[key] = normalized_counts.get(key, 0) + 1

    def rank(candidate: LocationCandidate) -> tuple[float, int, int]:
        source_weight = {
            "text_taxonomy_exact": 4,
            "text_taxonomy_partial": 3,
            "text_ner_location": 2,
            "comments_taxonomy_exact": 3,
            "comments_taxonomy_partial": 2,
            "comments_ner_location": 1,
            "page_zone": 1,
            "page_municipality": 1,
            "page_scope": 0,
        }.get(candidate.method, 0)
        return (
            candidate.confidence,
            normalized_counts.get(_location_key(candidate.value), 1),
            source_weight,
        )

    best = max(candidates, key=rank)
    support = normalized_counts.get(_location_key(best.value), 1)
    if support > 1:
        return LocationCandidate(
            best.value,
            min(0.98, best.confidence + 0.05 * (support - 1)),
            f"{best.method}+support",
        )
    return best


def _location_from_text(text: str, *, method_prefix: str) -> LocationCandidate | None:
    extractor = EntityExtractor()
    entities = extractor.extract(text)
    candidates: list[EntityRecord] = []

    for ent in entities:
        if ent.label not in _VALID_LABELS:
            continue
        if _is_valid_location(ent.text):
            candidates.append(ent)

    lower = text.lower()
    normalized_lower = _strip_accents(lower)
    for loc in sorted(QUERETARO_LOCATIONS, key=len, reverse=True):
        loc_lower = loc.lower()
        loc_key = _strip_accents(loc_lower)
        if loc_lower in lower or loc_key in normalized_lower:
            return LocationCandidate(
                _canonical_location(loc),
                0.95 if method_prefix == "text" else 0.82,
                f"{method_prefix}_taxonomy_exact",
            )

    if not candidates:
        return None

    candidates.sort(key=lambda e: len(e.text), reverse=True)
    return LocationCandidate(
        _canonical_location(candidates[0].text),
        0.65 if method_prefix == "text" else 0.62,
        f"{method_prefix}_ner_location",
    )


def _location_from_page_name(page_name: str | None) -> LocationCandidate | None:
    if not page_name:
        return None
    normalized = _strip_accents(page_name).lower()
    for pattern, candidate in _PAGE_LOCATION_RULES:
        if pattern.search(page_name) or pattern.search(normalized):
            return candidate
    return None


def _canonical_location(value: str) -> str:
    key = _location_key(value)
    canonical = {
        "queretaro": "Querétaro",
        "el marques": "El Marqués",
        "san juan del rio": "San Juan del Río",
        "centro historico": "Centro Histórico",
        "5 de febrero": "5 de Febrero",
        "pie de la cuesta": "Pie de la Cuesta",
        "bernardo quintana": "Bernardo Quintana",
        "pedro escobedo": "Pedro Escobedo",
    }
    if key in canonical:
        return canonical[key]
    for loc in QUERETARO_LOCATIONS:
        if _location_key(loc) == key:
            return loc.title() if loc.islower() else loc
    return value.strip()


def _location_key(value: str) -> str:
    return _strip_accents(value).lower().strip()


def _strip_accents(value: str) -> str:
    return "".join(ch for ch in normalize("NFKD", value) if not re.match(r"[\u0300-\u036f]", ch))


def extract_structured_location(text: str, best_location: str | None = None) -> StructuredLocation:
    lower = text.lower()
    result = StructuredLocation()

    for key, value in _MUNICIPIOS.items():
        if key in lower:
            result.municipio = value
            break

    for key, value in _ZONAS.items():
        if key in lower:
            result.zona = value
            if result.municipio is None and key in {
                "juriquilla",
                "centro histórico",
                "centro historico",
                "bernardo quintana",
                "5 de febrero",
                "pie de la cuesta",
            }:
                result.municipio = "Querétaro"
            break

    colonia_match = _COLONIA_RE.search(text)
    if colonia_match:
        result.colonia = _clean_component(colonia_match.group(1))

    vialidad_match = _VIALIDAD_RE.search(text)
    if vialidad_match:
        result.vialidad = _clean_component(vialidad_match.group(1))

    if best_location and result.zona is None:
        best_lower = best_location.lower()
        for key, value in _ZONAS.items():
            if key in best_lower or best_lower in key:
                result.zona = value
                break
    if best_location and result.municipio is None:
        best_lower = best_location.lower()
        for key, value in _MUNICIPIOS.items():
            if key in best_lower or best_lower in key:
                result.municipio = value
                break

    return result


def _clean_component(value: str) -> str:
    value = re.split(r"[,.;\n]|\\b(?:por|frente|cerca|altura|con)\\b", value, maxsplit=1)[0]
    return re.sub(r"\s+", " ", value).strip(" .-").title()
