import re

from sentinel.analisis.ajustes_categoria import (
    boost_scores_from_context,
    refine_category,
)
from sentinel.configuracion.taxonomia import CATEGORY_LABELS_ES, PostCategory

CATEGORY_PATTERNS: dict[PostCategory, list[tuple[str, float]]] = {
    PostCategory.BALACERA: [
        (r"\bbalacera\b", 3.0),
        (r"\bdisparos?\b", 2.5),
        (r"\btiroteo\b", 2.5),
        (r"\basesinato\b", 2.0),
        (r"\bejecuci[oó]n\b", 1.5),
        (r"\bfusilamiento\b", 2.0),
        (r"\bataque armado\b", 2.5),
        (r"\bfuego cruzado\b", 2.5),
        (r"\bsicarios?\b", 2.0),
        (r"\babat(en|ieron)\b", 2.0),
        (r"\b#balacera\b", 2.0),
        (r"\bplomo\b", 1.0),
    ],
    PostCategory.INCENDIO: [
        (r"\bincendio\b", 3.0),
        (r"\bse quem[oó]\b", 2.0),
        (r"\bexplosi[oó]n\b", 1.5),
        (r"\bhumo\b", 1.0),
        (r"\bbomberos\b", 1.5),
        (r"\b#incendio\b", 2.0),
        (r"\bllamas\b", 1.5),
        (r"\bconato de incendio\b", 2.5),
        (r"\bPC\b", 0.5),
    ],
    PostCategory.INUNDACION: [
        (r"\bfuga de agua\b", 3.0),
        (r"\binundaci[oó]n\b", 2.5),
        (r"\binundado\b", 2.0),
        (r"\blluvia severa\b", 1.5),
        (r"\b#inundacion\b", 2.0),
        (r"\bencharcamiento\b", 2.0),
        (r"\bcolaps[oó] de alcantarilla\b", 2.5),
    ],
    PostCategory.BLOQUEO: [
        (r"\bbloqueo vial\b", 3.5),
        (r"\bbloqueo\b.{0,30}(carretera|57|vial)\b", 3.0),
        (r"\b(carretera|vialidad).{0,30}bloqueo\b", 3.0),
        (r"\bcierre de v[ií]a\b", 2.5),
        (r"\bmanifestantes\b.{0,25}(carretera|57|v[ií]a)\b", 2.5),
        (r"\bplant[oó]n\b.{0,20}(carretera|57)\b", 2.0),
    ],
    PostCategory.ACCIDENTE: [
        (r"\baccidente\b", 2.5),
        (r"\bchoque\b", 2.0),
        (r"\bvolcadura\b", 2.0),
        (r"\batropellad[oa]\b", 2.0),
        (r"\bcarambola\b", 1.5),
        (r"\bautomovil[ií]stico\b", 1.5),
        (r"\bpercance vial\b", 2.0),
        (r"\bveh[ií]culo volcado\b", 2.5),
    ],
    PostCategory.DELITO: [
        (r"\basalto\b", 2.5),
        (r"\brobo\b", 2.0),
        (r"\bsecuestro\b", 2.5),
        (r"\bextorsi[oó]n\b", 2.0),
        (r"\blevant[oó]n\b", 2.0),
        (r"\bhuachicol\b", 2.0),
        (r"\bfraude\b", 1.5),
        (r"\bestafa\b", 1.5),
        (r"\bveh[ií]culo robado\b", 2.5),
        (r"\bportaci[oó]n de arma\b", 2.0),
    ],
    PostCategory.DESLAVE: [
        (r"\bdeslave\b", 3.0),
        (r"\bderrumbe\b", 2.5),
        (r"\bdesprendimiento\b", 2.0),
        (r"\bcolaps[oó] de muro\b", 2.5),
    ],
    PostCategory.DESAPARECIDO: [
        (r"\bdesaparecid[oa]\b", 3.5),
        (r"\bno localizad[oa]\b", 3.0),
        (r"\balerta amber\b", 3.0),
        (r"\bbuscaban a su hijo\b", 2.5),
        (r"\bpersona desaparecida\b", 3.5),
    ],
    PostCategory.CORTE_LUZ: [
        (r"\bsin luz\b", 2.5),
        (r"\bapag[oó]n\b", 2.0),
        (r"\bcorte de luz\b", 3.0),
        (r"\bCFE\b", 1.0),
        (r"\bfalla el[eé]ctrica\b", 2.0),
    ],
    PostCategory.CORTE_AGUA: [
        (r"\bsin agua\b", 2.5),
        (r"\bfalta de agua\b", 2.5),
        (r"\bagua potable\b", 1.5),
        (r"\bCEA\b", 1.0),
        (r"\btoma de agua\b", 1.5),
    ],
    PostCategory.SERVICIOS: [
        (r"\bqueja ciudadana\b", 3.0),
        (r"\bservicio p[uú]blico\b", 1.5),
        (r"\bdenuncia ciudadana\b", 2.0),
        (r"\bSSPM\b", 1.0),
        (r"\bFGE\b", 1.0),
        (r"\bcolonia sin\b", 1.5),
        (r"\bautoridad municipal\b", 1.0),
    ],
    PostCategory.VIOLENCIA: [
        (r"\bagresi[oó]n\b", 2.0),
        (r"\bpelea\b", 1.5),
        (r"\briña\b", 1.5),
        (r"\bviolencia\b", 2.0),
        (r"\bmaltrato\b", 2.0),
        (r"\blesionad[oa]\b", 2.0),
        (r"\bgolpes\b", 1.5),
    ],
    PostCategory.TRAFICO: [
        (r"\btr[aá]fico\b", 2.0),
        (r"\bvialidad\b", 1.5),
        (r"\bcongesti[oó]n\b", 1.5),
        (r"\bsem[aá]foro\b", 1.0),
        (r"\bcarretera\b", 1.0),
        (r"\bautopista\b", 1.0),
        (r"\bretorno\b", 1.0),
        (r"\bcircuito\b", 1.0),
    ],
    PostCategory.CLIMA: [
        (r"\bgranizo\b", 2.5),
        (r"\bhelada\b", 2.0),
        (r"\btormenta\b", 1.5),
        (r"\bgranizada\b", 2.0),
        (r"\bnorte\b", 1.0),
        (r"\bfrente fr[ií]o\b", 1.5),
    ],
    PostCategory.SALUD: [
        (r"\bambulancia\b", 2.0),
        (r"\bhospital\b", 1.5),
        (r"\bemergencia m[eé]dica\b", 2.5),
        (r"\burgencias\b", 2.0),
        (r"\bCRUM\b", 2.0),
        (r"\bISSSTE\b", 1.0),
        (r"\bIMSS\b", 1.0),
    ],
    PostCategory.EDUCACION: [
        (r"\beducaci[oó]n\b", 2.0),
        (r"\bescuela\b", 2.0),
        (r"\bplantel\b", 2.5),
        (r"\bpreparatoria\b", 2.0),
        (r"\bsecundaria\b", 1.5),
        (r"\bprimaria\b", 1.5),
        (r"\bUAQ\b", 2.5),
        (r"\bUSEBEQ\b", 2.5),
        (r"\bSEP\b", 2.0),
        (r"\bsuspensi[oó]n de clases\b", 3.0),
        (r"\bclases suspendidas\b", 3.0),
        (r"\bregreso a clases\b", 2.0),
        (r"\binicio de clases\b", 2.0),
        (r"\bmaestros?\b", 1.5),
        (r"\bprofesores?\b", 1.5),
        (r"\balumnos?\b", 1.5),
        (r"\bestudiantes?\b", 1.5),
        (r"\bplant[oó]n escolar\b", 2.5),
        (r"\bmanifestaci[oó]n estudiantil\b", 2.5),
        (r"\bbullying\b", 2.5),
        (r"\bacoso escolar\b", 2.5),
        (r"\bconflicto escolar\b", 2.0),
        (r"\bkinder\b", 1.5),
        (r"\bjard[ií]n de ni[nñ]os\b", 1.5),
        (r"\bconafe\b", 1.5),
        (r"\bbecas?\b", 1.0),
    ],
    PostCategory.OPERATIVO_POLICIAL: [
        (r"\boperativo\b", 2.5),
        (r"\bdetenci[oó]n\b", 2.0),
        (r"\bcateo\b", 2.5),
        (r"\bcumplimentaron\b", 1.5),
        (r"\borden de aprehensi[oó]n\b", 2.5),
        (r"\belementos de seguridad\b", 1.5),
        (r"\bGN\b", 1.0),
        (r"\bGuardia Nacional\b", 2.0),
        (r"\bPolic[ií]a\b", 1.0),
    ],
    PostCategory.NARCOTRAFICO: [
        (r"\bnarcomenudeo\b", 3.0),
        (r"\bdosis\b", 2.0),
        (r"\bcristal\b", 1.5),
        (r"\bmariguana\b", 1.5),
        (r"\bcoca[ií]na\b", 2.0),
        (r"\bdecomisaron droga\b", 3.0),
        (r"\blaboratorio\b", 1.5),
        (r"\bcartel\b", 2.0),
    ],
    PostCategory.VANDALISMO: [
        (r"\bvandalismo\b", 3.0),
        (r"\bcristalazo\b", 2.5),
        (r"\bpintas\b", 2.0),
        (r"\bdaños a propiedad\b", 2.5),
        (r"\brompieron vidrios\b", 2.0),
    ],
    PostCategory.EMERGENCIA: [
        (r"\b911\b", 2.5),
        (r"\bc[oó]digo rojo\b", 2.5),
        (r"\bemergencia\b", 2.0),
        (r"\bprotecci[oó]n civil\b", 2.0),
        (r"\bPC Quer[eé]taro\b", 2.0),
    ],
    PostCategory.RESCATE: [
        (r"\brescate\b", 3.0),
        (r"\bextricaci[oó]n\b", 2.5),
        (r"\bsalvavidas\b", 2.0),
        (r"\bretiraron cuerpo\b", 2.0),
    ],
    PostCategory.NOTICIA_LOCAL: [
        (r"\binformamos\b", 1.5),
        (r"\bte contamos\b", 1.5),
        (r"\b#Quer[eé]taro\b", 1.0),
        (r"\b#Qro\b", 1.0),
        (r"\bautoridades informan\b", 2.0),
        (r"\bcomunicado\b", 1.5),
    ],
    PostCategory.POLITICA: [
        (r"\belecciones\b", 2.5),
        (r"\bdiputad[oa]\b", 2.0),
        (r"\balcalde\b", 1.5),
        (r"\bgobernador\b", 2.0),
        (r"\bmorena\b", 1.5),
        (r"\bencuesta\b", 2.0),
        (r"\bvotaci[oó]n\b", 2.0),
        (r"\bcandidat[oa]\b", 2.0),
    ],
    PostCategory.DEPORTES: [
        (r"\bliga mx\b", 3.0),
        (r"\bcruz azul\b", 3.0),
        (r"\bchivas\b", 2.5),
        (r"\bpumas\b", 2.0),
        (r"\bf[uú]tbol\b", 2.0),
        (r"\bgol\b", 1.5),
        (r"\btorneo\b", 1.5),
        (r"\baficionados festejan\b", 3.0),
    ],
    PostCategory.CULTURA: [
        (r"\bteatro\b", 2.5),
        (r"\bobra de teatro\b", 3.0),
        (r"\bescena cultural\b", 2.5),
        (r"\bmuseo\b", 2.0),
        (r"\bfestival cultural\b", 2.5),
    ],
    PostCategory.ESPECTACULO: [
        (r"\bconcierto\b", 3.0),
        (r"\bartista\b", 1.5),
        (r"\btour\b", 2.0),
        (r"\bestadio\b", 2.0),
        (r"\bcazzu\b", 3.0),
        (r"\bgrupo musical\b", 2.0),
    ],
    PostCategory.GOBIERNO: [
        (r"\bsecretar[ií]a de\b", 2.0),
        (r"\bmunicipio de quer[eé]taro\b", 2.5),
        (r"\bjornada del sat\b", 2.5),
        (r"\batenci[oó]n ciudadana\b", 2.0),
        (r"\bprograma social\b", 1.5),
    ],
    PostCategory.HOMICIDIO: [
        (r"\bhomicidio\b", 3.5),
        (r"\basesinato\b", 3.0),
        (r"\bejecutaron\b", 2.5),
        (r"\bmataron a\b", 2.5),
        (r"\bcuerpo sin vida\b", 2.5),
    ],
    PostCategory.FEMINICIDIO: [
        (r"\bfeminicidio\b", 4.0),
        (r"\bviolencia de g[eé]nero\b", 3.0),
        (r"\bestrangulad[oa]\b", 2.5),
        (r"\bpareja sentimental\b.{0,30}agredi", 2.5),
    ],
    PostCategory.TREN_FERROCARRIL: [
        (r"\btren embiste\b", 4.0),
        (r"\blocomotora\b", 3.0),
        (r"\bv[ií]as del tren\b", 2.5),
        (r"\bferrocarril\b", 2.0),
    ],
    PostCategory.INMUEBLES: [
        (r"\binmobiliaria\b", 2.5),
        (r"\bfraccionamiento\b", 2.0),
        (r"\bvivienda\b", 1.5),
        (r"\bdesalojo\b", 2.5),
    ],
    PostCategory.COMUNIDAD: [
        (r"\bgracias a mis amigas\b", 3.0),
        (r"\bfeliz cumpleaños\b", 2.0),
        (r"\bfamilia\b", 1.0),
    ],
    PostCategory.RELIGION: [
        (r"\biglesia\b", 2.0),
        (r"\bparroquia\b", 2.0),
        (r"\bmisa\b", 2.0),
        (r"\barzobispado\b", 2.5),
    ],
    PostCategory.LABORAL: [
        (r"\bhuelga\b", 3.0),
        (r"\bparo laboral\b", 3.0),
        (r"\bsindicato\b", 2.0),
        (r"\btrabajadores\b.{0,20}exigen", 2.0),
    ],
    PostCategory.ANIMAL: [
        (r"\brescate animal\b", 3.0),
        (r"\bmaltrato animal\b", 3.0),
        (r"\bperro\b.{0,20}atropellad", 2.0),
    ],
    PostCategory.AMBIENTE: [
        (r"\bcontaminaci[oó]n\b", 2.5),
        (r"\bbasurero clandestino\b", 2.5),
        (r"\btala ilegal\b", 2.5),
    ],
    PostCategory.TRANSPORTE_PUBLICO: [
        (r"\bqrobus\b", 2.5),
        (r"\btransporte p[uú]blico\b", 2.0),
        (r"\bruta de camión\b", 2.0),
    ],
    PostCategory.RUIDO_PUBLICIDAD: [
        (r"\bpromoci[oó]n\b", 2.0),
        (r"\boferta\b", 1.5),
        (r"\bventa\b", 1.0),
        (r"\binbox\b", 2.0),
        (r"\bwhatsapp\b", 1.0),
        (r"\bprecio especial\b", 1.5),
        (r"\benv[ií]os a todo\b", 1.5),
    ],
    PostCategory.RUIDO_FARANDULA: [
        (r"\bchisme\b", 2.5),
        (r"\bfar[aá]ndula\b", 2.0),
        (r"\bcelebridad\b", 1.5),
        (r"\binfluencer\b", 1.5),
        (r"\bespect[aá]culos\b", 1.5),
    ],
    PostCategory.RUIDO_ENGAGEMENT: [
        (r"\bsorteo\b", 2.5),
        (r"\bgiveaway\b", 2.5),
        (r"\bsíguenos para\b", 2.0),
        (r"\bcomenta y gana\b", 2.5),
        (r"\bcomparte y gana\b", 2.5),
        (r"\betiqueta a\b", 1.5),
    ],
    PostCategory.RUIDO_OTRO: [
        (r"\bclick aqu[ií]\b", 2.0),
        (r"\benlace en bio\b", 2.0),
        (r"\bmeme\b", 1.5),
        (r"\bfrase del d[ií]a\b", 1.5),
    ],
}

NOISE_STRONG = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bsorteo\b",
        r"\bgiveaway\b",
        r"\bsíguenos para\b",
        r"\bcomenta y gana\b",
    )
]


def score_categories(text: str) -> dict[PostCategory, float]:
    scores: dict[PostCategory, float] = dict.fromkeys(PostCategory, 0.0)
    for category, patterns in CATEGORY_PATTERNS.items():
        for pattern, weight in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                scores[category] += weight
    return scores


def classify_by_rules(text: str) -> tuple[PostCategory, str, float, dict[str, float]]:
    scores = score_categories(text)
    for pat in NOISE_STRONG:
        if pat.search(text):
            scores[PostCategory.RUIDO_ENGAGEMENT] += 3.0

    scores = boost_scores_from_context(text, scores)

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    best_cat, best_score = ranked[0]

    if best_score < 0.8:
        if best_score >= 0.4:
            confidence = min(0.65, 0.42 + best_score * 0.08)
            label_es = CATEGORY_LABELS_ES[best_cat]
            top3 = {k.value: v for k, v in ranked[:3] if v > 0}
            cat, label, conf = refine_category(text, best_cat, label_es, confidence, scores)
            return cat, label, conf, top3
        fallback = PostCategory.NOTICIA_LOCAL
        return (
            fallback,
            CATEGORY_LABELS_ES[fallback],
            0.48,
            {k.value: v for k, v in scores.items() if v > 0},
        )

    confidence = min(0.95, 0.45 + best_score * 0.12)
    label_es = CATEGORY_LABELS_ES[best_cat]
    top3 = {k.value: v for k, v in ranked[:3] if v > 0}
    cat, label, conf = refine_category(text, best_cat, label_es, confidence, scores)
    return cat, label, conf, top3
