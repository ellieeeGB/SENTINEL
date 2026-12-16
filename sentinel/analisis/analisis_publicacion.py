from sentinel.almacenamiento.id_publicacion import make_publication_id
from sentinel.analisis.clasificador import CategoryClassifier
from sentinel.analisis.entidades import EntityExtractor
from sentinel.analisis.hashtags import HashtagAnalyzer
from sentinel.analisis.sentimiento import SentimentAnalyzer
from sentinel.analisis.severidad import SeverityScorer
from sentinel.analisis.ubicacion import (
    extract_structured_location,
    infer_probable_location,
)
from sentinel.configuracion.ajustes import Settings, get_settings
from sentinel.configuracion.taxonomia import INCIDENT_CATEGORIES
from sentinel.extraccion.modelos import RawPost
from sentinel.validacion.esquemas import (
    ClassificationResult,
    ProcessedPost,
    SentimentResult,
)


class NLPPipeline:
    def __init__(self, settings: Settings | None = None) -> None:
        settings = settings or get_settings()
        self.classifier = CategoryClassifier(
            model_name=settings.nlp_zero_shot_model,
            hypothesis_template=settings.nlp_zero_shot_hypothesis_template,
        )
        self.sentiment = SentimentAnalyzer(
            ml_enabled=settings.sentiment_ml_enabled,
            ml_blend_weight=settings.sentiment_ml_blend_weight,
        )
        self.severity = SeverityScorer()
        self.entities = EntityExtractor()
        self.hashtags = HashtagAnalyzer()

    def process(
        self,
        *,
        raw: RawPost,
        content: str,
        language: str,
        pagina_id: int | None = None,
        author_fallback: str | None = None,
    ) -> ProcessedPost:
        category, label_es, confidence, method, scores_top3 = self.classifier.classify(content)
        sentiment_label, sentiment_score, _ = self.sentiment.analyze(
            content, category_is_incident=category in INCIDENT_CATEGORIES
        )
        sentimiento_es = {
            "positive": "positivo",
            "negative": "negativo",
            "neutral": "neutral",
        }.get(sentiment_label, sentiment_label)

        severity = self.severity.score(
            text=content,
            category=category,
            confidence=confidence,
            metrics=raw.metrics,
        )
        entities = self.entities.extract(content)
        hashtags = self.hashtags.extract(content)
        location_candidate = infer_probable_location(
            content,
            page_name=raw.source_page or author_fallback or raw.author_name,
        )
        ubicacion = location_candidate.value if location_candidate else None
        ubicacion_confianza = location_candidate.confidence if location_candidate else None
        ubicacion_metodo = location_candidate.method if location_candidate else None
        structured_location = extract_structured_location(content, ubicacion)
        post_id = make_publication_id(raw.platform_post_id, raw.permalink, content)
        autor = raw.author_name or author_fallback

        return ProcessedPost(
            post_id=post_id,
            permalink=raw.permalink,
            platform_post_id=raw.platform_post_id,
            pagina_id=pagina_id,
            author_display=autor,
            published_at=raw.published_at,
            content=content,
            language=language,
            ubicacion=ubicacion,
            ubicacion_confianza=ubicacion_confianza,
            ubicacion_metodo=ubicacion_metodo,
            municipio=structured_location.municipio,
            colonia=structured_location.colonia,
            vialidad=structured_location.vialidad,
            zona=structured_location.zona,
            image_urls=list(raw.image_urls),
            image_local_paths=dict(raw.metadata.get("image_local_paths") or {}),
            entities=entities,
            hashtags=hashtags,
            metrics_likes=raw.metrics.likes,
            metrics_comments=raw.metrics.comments,
            metrics_shares=raw.metrics.shares,
            metrics_reactions=raw.metrics.reactions,
            metrics_reaction_breakdown=dict(raw.metrics.reaction_breakdown),
            classification=ClassificationResult(
                category=category,
                label_es=label_es,
                confidence=confidence,
                method=method,
                scores_top3=scores_top3,
            ),
            sentiment=SentimentResult(label=sentimiento_es),
            severity=severity,
            factores_severidad=severity.factores,
        )
