import re
from urllib.parse import unquote

from langdetect import LangDetectException, detect

from sentinel.extraccion.modelos import RawPost

_URL_RE = re.compile(r"https?://\S+")
_HTML_RE = re.compile(r"<[^>]+>")
_MENTION_RE = re.compile(r"@\w+")
_MULTI_SPACE = re.compile(r"\s+")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class TextNormalizer:
    def clean(self, text: str) -> str:
        text = unquote(text)
        text = _HTML_RE.sub(" ", text)
        text = _URL_RE.sub(" ", text)
        text = _MENTION_RE.sub(" ", text)
        text = text.replace("\u200b", " ").replace("\xa0", " ")
        text = _CONTROL_RE.sub(" ", text)
        return _MULTI_SPACE.sub(" ", text).strip()

    def detect_language(self, text: str) -> str:
        try:
            return detect(text)
        except LangDetectException:
            return "unknown"

    def enrich_raw(self, raw: RawPost) -> RawPost:
        cleaned = self.clean(raw.text)
        return raw.model_copy(update={"text": cleaned})
