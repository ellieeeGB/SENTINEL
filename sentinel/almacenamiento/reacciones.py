REACTION_COLUMN_MAP: dict[str, str] = {
    "me encanta": "reaccion_me_encanta",
    "love": "reaccion_me_encanta",
    "me importa": "reaccion_me_importa",
    "care": "reaccion_me_importa",
    "me divierte": "reaccion_me_divierte",
    "haha": "reaccion_me_divierte",
    "me enoja": "reaccion_me_enoja",
    "angry": "reaccion_me_enoja",
    "me entristece": "reaccion_me_entristece",
    "sad": "reaccion_me_entristece",
    "me asombra": "reaccion_me_asombra",
    "wow": "reaccion_me_asombra",
    "me gusta": "reaccion_me_gusta",
    "like": "reaccion_me_gusta",
}

REACTION_COLUMNS = (
    "reaccion_me_gusta",
    "reaccion_me_encanta",
    "reaccion_me_importa",
    "reaccion_me_divierte",
    "reaccion_me_enoja",
    "reaccion_me_entristece",
    "reaccion_me_asombra",
)


def breakdown_to_columns(breakdown: dict[str, int]) -> dict[str, int]:
    out = {col: 0 for col in REACTION_COLUMNS}
    for name, count in breakdown.items():
        key = REACTION_COLUMN_MAP.get(name.strip().lower())
        if key and isinstance(count, (int, float)):
            out[key] = max(out.get(key, 0), int(count))
    return out


def engagement_total(
    me_gusta: int,
    comentarios: int,
    compartidos: int,
    reacciones: int,
) -> int:
    return me_gusta + comentarios + compartidos + (reacciones if reacciones else me_gusta)
