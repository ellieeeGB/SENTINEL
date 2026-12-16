from dataclasses import dataclass, field

from sentinel.configuracion.ajustes import Settings
from sentinel.configuracion.taxonomia import NOISE_CATEGORIES, PostCategory
from sentinel.validacion.esquemas import PostStatus, ProcessedPost


@dataclass
class ValidationResult:
    passed: bool
    status: PostStatus
    errors: list[str] = field(default_factory=list)


class ValidationGate:
    def __init__(self, settings: Settings):
        self.settings = settings

    def validate(self, post: ProcessedPost) -> ValidationResult:
        errors: list[str] = []

        if len(post.content) < self.settings.nlp_min_content_length:
            errors.append("content_too_short")

        if not post.post_id and not post.permalink and not post.platform_post_id:
            errors.append("missing_post_identity")

        if post.classification.confidence < self.settings.nlp_min_confidence:
            errors.append("low_classification_confidence")

        if post.classification.category == PostCategory.SIN_CLASIFICAR:
            errors.append("sin_clasificar")

        if post.classification.category in NOISE_CATEGORIES:
            return ValidationResult(
                passed=False,
                status=PostStatus.NOISE,
                errors=["noise_category"],
            )

        if errors:
            return ValidationResult(
                passed=False,
                status=PostStatus.REJECTED,
                errors=errors,
            )

        if post.severity.level >= 4 and post.classification.confidence < 0.7:
            errors.append("high_severity_low_confidence")
            return ValidationResult(
                passed=False,
                status=PostStatus.REJECTED,
                errors=errors,
            )

        return ValidationResult(passed=True, status=PostStatus.ACTIVE, errors=[])
