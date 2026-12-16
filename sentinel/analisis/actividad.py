import re

from sentinel.validacion.esquemas import CommentRecord

_INACTIVE_PATTERNS = re.compile(
    r"\b("
    r"ya pas[oó]|ya se fue|ya termin[oó]|ya se resolvi[oó]|ya controlaron|"
    r"ya fue controlado|situaci[oó]n controlada|todo tranquilo|"
    r"ya no hay|ya liberaron|vialidad libre|carretera libre|"
    r"falso alarm|era broma|fake news|noticia falsa|"
    r"ya detuvieron|ya capturaron|sospechoso detenido"
    r")\b",
    re.IGNORECASE,
)

_ACTIVE_PATTERNS = re.compile(
    r"\b("
    r"a[uú]n|todav[ií]a|sigue|contin[uú]a|en este momento|"
    r"reportan nuevos|se intensifica|empeora|"
    r"eviten la zona|no circulen|precauci[oó]n"
    r")\b",
    re.IGNORECASE,
)


def infer_activity_from_text(text: str) -> str:
    if not text or len(text.strip()) < 8:
        return "desconocido"
    if _INACTIVE_PATTERNS.search(text):
        return "inactivo"
    if _ACTIVE_PATTERNS.search(text):
        return "activo"
    return "desconocido"


def infer_activity(
    post_content: str,
    comments: list[CommentRecord],
) -> str:
    inactive_hits = 0
    active_hits = 0

    for c in comments:
        t = c.content or ""
        if _INACTIVE_PATTERNS.search(t):
            inactive_hits += 1
        if _ACTIVE_PATTERNS.search(t):
            active_hits += 1

    if inactive_hits >= 2 or (inactive_hits >= 1 and active_hits == 0):
        return "inactivo"
    if inactive_hits >= 1 and active_hits <= inactive_hits:
        return "inactivo"
    if active_hits >= 2:
        return "activo"
    if active_hits >= 1:
        return "activo"

    return infer_activity_from_text(post_content)
