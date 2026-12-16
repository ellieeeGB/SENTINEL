import re

from sentinel.configuracion.taxonomia import HASHTAG_BUCKETS
from sentinel.validacion.esquemas import HashtagRecord

_HASHTAG_RE = re.compile(r"#(\w+)", re.UNICODE)


class HashtagAnalyzer:
    def extract(self, text: str) -> list[HashtagRecord]:
        records: list[HashtagRecord] = []
        seen: set[str] = set()

        for match in _HASHTAG_RE.finditer(text):
            raw = match.group(1)
            normalized = raw.lower().strip()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)

            bucket = HASHTAG_BUCKETS.get(normalized, "unknown")
            confidence = 1.0 if bucket != "unknown" else 0.5

            records.append(
                HashtagRecord(
                    tag=f"#{normalized}",
                    tag_normalized=normalized,
                    semantic_bucket=bucket,
                    confidence=confidence,
                )
            )

        return records
