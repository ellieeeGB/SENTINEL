# Arquitectura

SENTINEL tiene tres nodos que se despliegan juntos o por separado.

| Nodo | Carpeta | Responsabilidad |
|---|---|---|
| Base de datos | `despliegue/base_de_datos` | PostgreSQL, pgAdmin y MinIO |
| Procesador | `despliegue/procesador` | Descarga staging, analiza y guarda |
| Scraper | `despliegue/scraper` | Navega, captura y sube staging |

## Modos de un worker

| `WORKER_MODE` | Qué ejecuta |
|---|---|
| `scraper` | Solo captura |
| `processor` | Solo análisis |
| `full` | Ambos, para desarrollo |

## Flujo de un archivo

1. El scraper escribe `<id>.tmp.jsonl`.
2. Al cerrar el ciclo lo renombra a `<id>.ready.jsonl` y lo sube a MinIO.
3. El procesador lo descarga, lo reclama en `staging_files` y extrae las publicaciones.
4. Cada publicación se normaliza, deduplica, analiza y valida.
5. El archivo se mueve a `staging/archive/`.

El archivo de `archive/` no se borra solo. Conviene depurarlo periódicamente para no llenar el disco.
