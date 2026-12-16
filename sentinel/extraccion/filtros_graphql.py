import re

SKIP_OPERATIONS = re.compile(
    r"(StoriesTray|BootstrapKeywords|KeywordsDataSource|Presence|Notification|"
    r"Messaging|Messenger|MWChat|EncryptedBackup|CallBlock|TimeLimits|"
    r"AdsManager|CometHome|Shortcut|Privacy|OnThisDay|"
    r"Birthday|FriendRequest|WatchTab|OhaiWeb|VerifyThread|PseudoBlocked)",
    re.IGNORECASE,
)

UI_JUNK_PHRASES = (
    "da un toque a tus amigos",
    "administra la configuración",
    "configuración de tu privacidad",
    "privacidad de facebook",
    "crear publicación",
    "¿qué estás pensando",
    "marketplace",
    "sugerencias para ti",
    "personas que quizá conozcas",
    "iniciar sesión",
    "regístrate",
    "cookies",
    "meta pay",
    "ver más",
    "see more",
    "sponsored",
    "publicidad",
    "patrocinado",
    "follow this link",
    "sigue este enlace",
)


def should_extract_from_operation(friendly_name: str | None) -> bool:
    if not friendly_name:
        return True
    return not SKIP_OPERATIONS.search(friendly_name)


def payload_likely_has_posts(payload: dict) -> bool:
    blob = str(payload).lower()
    if "message" in blob and "text" in blob:
        return True
    markers = ("story", "comet_sections", "search_results", "feed", "snippet")
    return any(m in blob for m in markers)


def is_ui_junk_text(text: str) -> bool:
    lowered = text.lower().strip()
    if len(lowered) < 20:
        return True
    return any(phrase in lowered for phrase in UI_JUNK_PHRASES)


def is_search_related_request(post_data: str | None, friendly_name: str | None) -> bool:
    haystack = " ".join(filter(None, [post_data or "", friendly_name or ""])).lower()
    if SKIP_OPERATIONS.search(haystack):
        return False
    if "/api/graphql" in haystack:
        return True
    markers = ("search", "serp", "comet", "results", "story", "feed", "doc_id")
    return any(m in haystack for m in markers)
