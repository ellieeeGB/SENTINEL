# Modelo de datos

El esquema completo está en [esquema.sql](../despliegue/base_de_datos/esquema.sql).

| Tabla | Contenido |
|---|---|
| `paginas` | Fuentes monitoreadas |
| `ciclos` | Ejecuciones de cada worker |
| `publicaciones` | Publicaciones con su análisis |
| `comentarios` | Comentarios de publicaciones prioritarias |
| `engagement_snapshots` | Evolución de reacciones, comentarios y compartidos |
| `post_entities` | Entidades detectadas |
| `post_hashtags` | Hashtags |
| `data_quality_checks` | Controles de calidad de datos |
| `post_media` | Imágenes asociadas |
| `eventos` | Hechos agrupados |
| `evento_publicaciones` | Relación entre eventos y publicaciones |
| `staging_files` | Estado de cada archivo de staging |
| `pipeline_errors` | Errores de procesamiento |
| `metricas_diarias` | Totales por fecha y categoría |

## Relaciones

```mermaid
erDiagram
    ciclos ||--o{ data_quality_checks : tiene
    ciclos ||--o{ engagement_snapshots : tiene
    ciclos ||--o{ eventos : tiene
    ciclos ||--o{ pipeline_errors : tiene
    ciclos ||--o{ publicaciones : tiene
    ciclos ||--o{ staging_files : tiene
    eventos ||--o{ evento_publicaciones : tiene
    paginas ||--o{ publicaciones : tiene
    publicaciones ||--o{ comentarios : tiene
    publicaciones ||--o{ data_quality_checks : tiene
    publicaciones ||--o{ engagement_snapshots : tiene
    publicaciones ||--o{ evento_publicaciones : tiene
    publicaciones ||--o{ post_entities : tiene
    publicaciones ||--o{ post_hashtags : tiene
    publicaciones ||--o{ post_media : tiene
```
