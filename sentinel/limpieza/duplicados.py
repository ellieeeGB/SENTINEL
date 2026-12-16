class DedupRegistry:
    def __init__(self) -> None:
        self._seen: set[str] = set()

    def _normalize(self, key: str | None) -> str | None:
        if not key:
            return None
        key = key.strip()
        if not key:
            return None
        if key.startswith("http://") or key.startswith("https://"):
            return key.rstrip("/").lower()
        return key

    def seed(self, keys: set[str]) -> None:
        self._seen.update(k for key in keys if (k := self._normalize(key)))

    def seen(self, key: str) -> bool:
        key = self._normalize(key) or ""
        if key in self._seen:
            return True
        self._seen.add(key)
        return False

    def seen_any(self, keys: list[str | None]) -> bool:
        normalized = [k for key in keys if (k := self._normalize(key))]
        if not normalized:
            return False
        duplicate = any(key in self._seen for key in normalized)
        self._seen.update(normalized)
        return duplicate

    @property
    def count(self) -> int:
        return len(self._seen)
