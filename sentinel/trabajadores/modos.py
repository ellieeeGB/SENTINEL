from enum import Enum


class WorkerMode(str, Enum):
    FULL = "full"

    SCRAPER = "scraper"

    PROCESSOR = "processor"

    @classmethod
    def from_str(cls, value: str) -> "WorkerMode":
        normalized = (value or "full").strip().lower()
        try:
            return cls(normalized)
        except ValueError as exc:
            valid = ", ".join(m.value for m in cls)
            raise ValueError(f"WORKER_MODE inválido '{value}'. Usa: {valid}") from exc

    def needs_browser(self) -> bool:
        return self in {WorkerMode.FULL, WorkerMode.SCRAPER}

    def runs_nlp_persist(self) -> bool:
        return self in {WorkerMode.FULL, WorkerMode.PROCESSOR}
