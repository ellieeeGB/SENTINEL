import logging
import re
from functools import lru_cache

from sentinel.configuracion.taxonomia import QUERETARO_LOCATIONS
from sentinel.validacion.esquemas import EntityRecord

logger = logging.getLogger(__name__)

_AGENCY_RE = re.compile(r"\b(fge|sspm|bomberos|polic[ií]a|fiscal[ií]a)\b", re.IGNORECASE)


@lru_cache(maxsize=1)
def _load_nlp():
    import spacy

    try:
        nlp = spacy.load("es_core_news_md")
    except OSError:
        logger.warning("es_core_news_md not found, falling back to es_core_news_sm")
        nlp = spacy.load("es_core_news_sm")

    if "entity_ruler" not in nlp.pipe_names:
        ruler = nlp.add_pipe("entity_ruler", before="ner")
        patterns = []
        for loc in QUERETARO_LOCATIONS:
            tokens = [{"LOWER": part} for part in loc.lower().split()]
            patterns.append({"label": "LOCATION", "pattern": tokens})
        patterns.extend(
            [
                {"label": "AGENCY", "pattern": "fge"},
                {"label": "AGENCY", "pattern": "sspm"},
                {"label": "AGENCY", "pattern": [{"LOWER": "bomberos"}]},
            ]
        )
        ruler.add_patterns(patterns)
    return nlp


class EntityExtractor:
    def __init__(self) -> None:
        self._nlp = None
        try:
            self._nlp = _load_nlp()
        except OSError:
            logger.warning(
                "spaCy Spanish model missing. Run: python -m spacy download es_core_news_sm"
            )

    def extract(self, text: str) -> list[EntityRecord]:
        if self._nlp is not None:
            return self._extract_spacy(text)
        return self._extract_regex(text)

    def _extract_spacy(self, text: str) -> list[EntityRecord]:
        doc = self._nlp(text)
        records: list[EntityRecord] = []
        seen: set[str] = set()

        for ent in doc.ents:
            if ent.label_ not in {"LOC", "LOCATION", "GPE", "ORG", "PERSON", "AGENCY"}:
                continue
            key = f"{ent.label_}:{ent.text.lower()}"
            if key in seen:
                continue
            seen.add(key)
            records.append(
                EntityRecord(
                    text=ent.text,
                    label=ent.label_,
                    start=ent.start_char,
                    end=ent.end_char,
                )
            )
        return records

    def _extract_regex(self, text: str) -> list[EntityRecord]:
        records: list[EntityRecord] = []
        seen: set[str] = set()
        lower = text.lower()

        for loc in QUERETARO_LOCATIONS:
            idx = lower.find(loc.lower())
            if idx < 0:
                continue
            key = f"LOCATION:{loc.lower()}"
            if key in seen:
                continue
            seen.add(key)
            records.append(EntityRecord(text=loc, label="LOCATION", start=idx, end=idx + len(loc)))

        for match in _AGENCY_RE.finditer(text):
            key = f"AGENCY:{match.group().lower()}"
            if key in seen:
                continue
            seen.add(key)
            records.append(
                EntityRecord(
                    text=match.group(),
                    label="AGENCY",
                    start=match.start(),
                    end=match.end(),
                )
            )
        return records
