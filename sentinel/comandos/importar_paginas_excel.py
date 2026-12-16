import argparse
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from sentinel.almacenamiento.base_datos import get_analytics_db
from sentinel.captura.urls_facebook import normalize_facebook_url
from sentinel.configuracion.ajustes import get_settings

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _read_xlsx(path: Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as z:
        shared = ET.fromstring(z.read("xl/sharedStrings.xml"))
        strings: list[str] = []
        for si in shared.findall(f".//{_NS}si"):
            t = si.find(f"{_NS}t")
            if t is not None and t.text:
                strings.append(t.text)
            else:
                parts = [r.text or "" for r in si.findall(f".//{_NS}t")]
                strings.append("".join(parts))

        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        rows: list[list[str]] = []
        for row in sheet.findall(f".//{_NS}row"):
            vals: list[str] = []
            for c in row.findall(f"{_NS}c"):
                v = c.find(f"{_NS}v")
                if v is None or v.text is None:
                    vals.append("")
                elif c.get("t") == "s":
                    vals.append(strings[int(v.text)])
                else:
                    vals.append(v.text)
            rows.append(vals)
    return rows


def _parse_rows(rows: list[list[str]]) -> list[dict[str, str]]:
    header_idx = None
    for i, row in enumerate(rows):
        joined = " ".join(c.lower() for c in row)
        if "facebook" in joined and ("sitio" in joined or "url" in joined):
            header_idx = i
            break

    if header_idx is None:
        raise ValueError("No se encontró fila de encabezados en el Excel")

    headers = [c.strip().lower() for c in rows[header_idx]]
    col = {}
    for j, h in enumerate(headers):
        if "sitio" in h or h == "nombre":
            col.setdefault("nombre", j)
        elif "web" in h and "facebook" not in h:
            col.setdefault("web", j)
        elif "facebook" in h:
            col.setdefault("facebook", j)
        elif "categor" in h:
            col.setdefault("categoria", j)

    if "facebook" not in col:
        raise ValueError("Columna URL FACEBOOK no encontrada")

    out: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for row in rows[header_idx + 1 :]:
        if len(row) <= max(col.values()):
            continue
        nombre = row[col.get("nombre", 0)].strip()
        url_fb = row[col["facebook"]].strip()
        if not url_fb or "facebook.com" not in url_fb.lower():
            continue
        url_fb = normalize_facebook_url(url_fb)
        if url_fb in seen_urls:
            continue
        seen_urls.add(url_fb)
        out.append(
            {
                "nombre": nombre or url_fb,
                "url_facebook": url_fb,
                "url_web": row[col["web"]].strip()
                if "web" in col and col["web"] < len(row)
                else "",
                "categoria": row[col["categoria"]].strip()
                if "categoria" in col and col["categoria"] < len(row)
                else "",
            }
        )
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Importar páginas de Facebook")
    parser.add_argument(
        "excel",
        nargs="?",
        default=None,
        help="Ruta al .xlsx (por defecto: PAGINAS_EXCEL_PATH o data/paginas_oficiales.xlsx)",
    )
    args = parser.parse_args()
    settings = get_settings()
    excel_path = Path(args.excel or settings.paginas_excel_path)
    if not excel_path.is_file():
        fallback = Path("/home/labdatos2/Downloads/Paginas Oficiales de Facebook.xlsx")
        if fallback.is_file():
            excel_path = fallback
        else:
            print(f"No se encontró: {excel_path}", file=sys.stderr)
            sys.exit(1)

    rows = _read_xlsx(excel_path)
    paginas = _parse_rows(rows)
    db = get_analytics_db(settings)

    count = 0
    for p in paginas:
        db.upsert_pagina(
            nombre=p["nombre"],
            url_facebook=p["url_facebook"],
            url_web=p["url_web"] or None,
            categoria=p["categoria"] or None,
            activa=True,
        )
        count += 1

    print(f"Importadas {count} páginas desde {excel_path}")
    activas = db.list_paginas_activas()
    print(f"Total activas en BD: {len(activas)}")


if __name__ == "__main__":
    main()
