from enum import Enum


class PostCategory(str, Enum):
    BALACERA = "balacera"
    INCENDIO = "incendio"
    INUNDACION = "inundacion"
    BLOQUEO = "bloqueo"
    ACCIDENTE = "accidente"
    DELITO = "delito"
    DESLAVE = "deslave"
    DESAPARECIDO = "desaparecido"
    CORTE_LUZ = "corte_luz"
    CORTE_AGUA = "corte_agua"
    SERVICIOS = "servicios"
    VIOLENCIA = "violencia"
    TRAFICO = "trafico"
    CLIMA = "clima"
    SALUD = "salud"
    EDUCACION = "educacion"
    OPERATIVO_POLICIAL = "operativo_policial"
    NARCOTRAFICO = "narcotrafico"
    VANDALISMO = "vandalismo"
    EMERGENCIA = "emergencia"
    RESCATE = "rescate"
    NOTICIA_LOCAL = "noticia_local"
    POLITICA = "politica"
    DEPORTES = "deportes"
    CULTURA = "cultura"
    ESPECTACULO = "espectaculo"
    GOBIERNO = "gobierno"
    HOMICIDIO = "homicidio"
    FEMINICIDIO = "feminicidio"
    TREN_FERROCARRIL = "tren_ferrocarril"
    INMUEBLES = "inmuebles"
    COMUNIDAD = "comunidad"
    RELIGION = "religion"
    LABORAL = "laboral"
    ANIMAL = "animal"
    AMBIENTE = "ambiente"
    TRANSPORTE_PUBLICO = "transporte_publico"
    RUIDO_PUBLICIDAD = "ruido_publicidad"
    RUIDO_FARANDULA = "ruido_farandula"
    RUIDO_ENGAGEMENT = "ruido_engagement"
    RUIDO_OTRO = "ruido_otro"
    SIN_CLASIFICAR = "sin_clasificar"


CATEGORY_LABELS_ES: dict[PostCategory, str] = {
    PostCategory.BALACERA: "Balacera o disparos",
    PostCategory.INCENDIO: "Incendio",
    PostCategory.INUNDACION: "Inundación o fuga de agua",
    PostCategory.BLOQUEO: "Bloqueo o manifestación",
    PostCategory.ACCIDENTE: "Accidente vial grave",
    PostCategory.DELITO: "Robo, asalto o secuestro",
    PostCategory.DESLAVE: "Deslave o derrumbe",
    PostCategory.DESAPARECIDO: "Persona desaparecida",
    PostCategory.CORTE_LUZ: "Corte de luz / apagón",
    PostCategory.CORTE_AGUA: "Falta de agua potable",
    PostCategory.SERVICIOS: "Queja de servicios públicos",
    PostCategory.VIOLENCIA: "Violencia o agresión",
    PostCategory.TRAFICO: "Tráfico y vialidad",
    PostCategory.CLIMA: "Clima extremo (granizo, helada)",
    PostCategory.SALUD: "Emergencia de salud",
    PostCategory.EDUCACION: "Educación y planteles escolares",
    PostCategory.OPERATIVO_POLICIAL: "Operativo policial o detención",
    PostCategory.NARCOTRAFICO: "Narcomenudeo o drogas",
    PostCategory.VANDALISMO: "Vandalismo o daños a propiedad",
    PostCategory.EMERGENCIA: "Emergencia 911 o código rojo",
    PostCategory.RESCATE: "Rescate o extracción",
    PostCategory.NOTICIA_LOCAL: "Noticia local informativa",
    PostCategory.POLITICA: "Política y elecciones",
    PostCategory.DEPORTES: "Deportes",
    PostCategory.CULTURA: "Cultura y arte",
    PostCategory.ESPECTACULO: "Conciertos y espectáculos",
    PostCategory.GOBIERNO: "Gobierno e instituciones",
    PostCategory.HOMICIDIO: "Homicidio",
    PostCategory.FEMINICIDIO: "Feminicidio o violencia de género",
    PostCategory.TREN_FERROCARRIL: "Incidente en tren o vías",
    PostCategory.INMUEBLES: "Vivienda e inmobiliaria",
    PostCategory.COMUNIDAD: "Publicación comunitaria o personal",
    PostCategory.RELIGION: "Iglesia y actividades religiosas",
    PostCategory.LABORAL: "Conflictos laborales",
    PostCategory.ANIMAL: "Animales y rescate animal",
    PostCategory.AMBIENTE: "Medio ambiente y contaminación",
    PostCategory.TRANSPORTE_PUBLICO: "Transporte público y urbano",
    PostCategory.RUIDO_PUBLICIDAD: "Publicidad o venta",
    PostCategory.RUIDO_FARANDULA: "Farándula o chisme",
    PostCategory.RUIDO_ENGAGEMENT: "Sorteo o engagement falso",
    PostCategory.RUIDO_OTRO: "Contenido irrelevante",
    PostCategory.SIN_CLASIFICAR: "Sin clasificar",
}

LEGACY_CATEGORY_MAP: dict[str, PostCategory] = {
    "shooting": PostCategory.BALACERA,
    "fire": PostCategory.INCENDIO,
    "flood": PostCategory.INUNDACION,
    "blockade": PostCategory.BLOQUEO,
    "accident": PostCategory.ACCIDENTE,
    "crime_other": PostCategory.DELITO,
    "service_complaint": PostCategory.SERVICIOS,
    "noise_ad": PostCategory.RUIDO_PUBLICIDAD,
    "noise_gossip": PostCategory.RUIDO_FARANDULA,
    "noise_other": PostCategory.RUIDO_OTRO,
    "noise_engagement": PostCategory.RUIDO_ENGAGEMENT,
    "police_op": PostCategory.OPERATIVO_POLICIAL,
    "narcotics": PostCategory.NARCOTRAFICO,
    "vandalism": PostCategory.VANDALISMO,
    "emergency": PostCategory.EMERGENCIA,
    "rescue": PostCategory.RESCATE,
    "local_news": PostCategory.NOTICIA_LOCAL,
    "education": PostCategory.EDUCACION,
    "politics": PostCategory.POLITICA,
    "sports": PostCategory.DEPORTES,
    "culture": PostCategory.CULTURA,
    "show": PostCategory.ESPECTACULO,
    "government": PostCategory.GOBIERNO,
    "homicide": PostCategory.HOMICIDIO,
    "femicide": PostCategory.FEMINICIDIO,
    "train": PostCategory.TREN_FERROCARRIL,
    "housing": PostCategory.INMUEBLES,
    "unknown": PostCategory.SIN_CLASIFICAR,
}

INCIDENT_CATEGORIES = {
    PostCategory.BALACERA,
    PostCategory.INCENDIO,
    PostCategory.INUNDACION,
    PostCategory.BLOQUEO,
    PostCategory.ACCIDENTE,
    PostCategory.DELITO,
    PostCategory.DESLAVE,
    PostCategory.DESAPARECIDO,
    PostCategory.VIOLENCIA,
    PostCategory.SALUD,
    PostCategory.EDUCACION,
    PostCategory.OPERATIVO_POLICIAL,
    PostCategory.NARCOTRAFICO,
    PostCategory.EMERGENCIA,
    PostCategory.RESCATE,
    PostCategory.HOMICIDIO,
    PostCategory.FEMINICIDIO,
    PostCategory.TREN_FERROCARRIL,
}

INFORMATIVE_CATEGORIES = {
    PostCategory.NOTICIA_LOCAL,
    PostCategory.POLITICA,
    PostCategory.DEPORTES,
    PostCategory.CULTURA,
    PostCategory.ESPECTACULO,
    PostCategory.GOBIERNO,
    PostCategory.EDUCACION,
    PostCategory.INMUEBLES,
    PostCategory.COMUNIDAD,
    PostCategory.RELIGION,
    PostCategory.LABORAL,
    PostCategory.ANIMAL,
    PostCategory.AMBIENTE,
    PostCategory.TRANSPORTE_PUBLICO,
    PostCategory.TRAFICO,
    PostCategory.CLIMA,
}

ALERT_CATEGORIES = INCIDENT_CATEGORIES

NOISE_CATEGORIES = {
    PostCategory.RUIDO_PUBLICIDAD,
    PostCategory.RUIDO_FARANDULA,
    PostCategory.RUIDO_ENGAGEMENT,
    PostCategory.RUIDO_OTRO,
}

HASHTAG_BUCKETS: dict[str, str] = {
    "queretaro": "territorio",
    "qro": "territorio",
    "seguridad": "incidente",
    "emergencia": "incidente",
    "911": "incidente",
    "incendio": "incidente",
    "accidente": "incidente",
    "trafico": "servicios",
    "vialidad": "servicios",
    "lluvia": "clima",
    "alerta": "alerta",
}

CATEGORY_PRIOR_SEVERITY: dict[PostCategory, int] = {
    PostCategory.BALACERA: 4,
    PostCategory.INCENDIO: 4,
    PostCategory.INUNDACION: 3,
    PostCategory.BLOQUEO: 3,
    PostCategory.ACCIDENTE: 3,
    PostCategory.DELITO: 3,
    PostCategory.DESLAVE: 3,
    PostCategory.DESAPARECIDO: 4,
    PostCategory.CORTE_LUZ: 2,
    PostCategory.CORTE_AGUA: 2,
    PostCategory.SERVICIOS: 2,
    PostCategory.VIOLENCIA: 3,
    PostCategory.TRAFICO: 1,
    PostCategory.CLIMA: 2,
    PostCategory.SALUD: 3,
    PostCategory.EDUCACION: 2,
    PostCategory.OPERATIVO_POLICIAL: 3,
    PostCategory.NARCOTRAFICO: 4,
    PostCategory.VANDALISMO: 2,
    PostCategory.EMERGENCIA: 3,
    PostCategory.RESCATE: 2,
    PostCategory.NOTICIA_LOCAL: 1,
    PostCategory.POLITICA: 0,
    PostCategory.DEPORTES: 0,
    PostCategory.CULTURA: 0,
    PostCategory.ESPECTACULO: 0,
    PostCategory.GOBIERNO: 0,
    PostCategory.HOMICIDIO: 5,
    PostCategory.FEMINICIDIO: 5,
    PostCategory.TREN_FERROCARRIL: 4,
    PostCategory.INMUEBLES: 1,
    PostCategory.COMUNIDAD: 0,
    PostCategory.RELIGION: 0,
    PostCategory.LABORAL: 2,
    PostCategory.ANIMAL: 1,
    PostCategory.AMBIENTE: 2,
    PostCategory.TRANSPORTE_PUBLICO: 1,
    PostCategory.RUIDO_PUBLICIDAD: 0,
    PostCategory.RUIDO_FARANDULA: 0,
    PostCategory.RUIDO_ENGAGEMENT: 0,
    PostCategory.RUIDO_OTRO: 0,
    PostCategory.SIN_CLASIFICAR: 0,
}

SEVERITY_KEYWORDS = {
    "herido": 1,
    "heridos": 1,
    "muerto": 2,
    "muertos": 2,
    "falleció": 2,
    "fallecio": 2,
    "disparos": 1,
    "explosión": 2,
    "explosion": 2,
    "urgente": 1,
    "grave": 1,
    "menores": 1,
}

QUERETARO_LOCATIONS = [
    "querétaro",
    "queretaro",
    "corregidora",
    "el marqués",
    "el marques",
    "juriquilla",
    "centro histórico",
    "bernardo quintana",
    "5 de febrero",
    "pie de la cuesta",
    "tequisquiapan",
    "san juan del río",
    "pedro escobedo",
    "amealco",
]


def normalize_category(value: str) -> PostCategory:
    if not value:
        return PostCategory.SIN_CLASIFICAR
    v = value.strip().lower()
    if v in LEGACY_CATEGORY_MAP:
        return LEGACY_CATEGORY_MAP[v]
    try:
        return PostCategory(v)
    except ValueError:
        return PostCategory.SIN_CLASIFICAR
