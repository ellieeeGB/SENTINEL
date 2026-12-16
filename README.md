<div align="center">

# SENTINEL

**Monitoreo automatizado de páginas oficiales de Facebook en Querétaro para detectar y priorizar incidentes**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Playwright](https://img.shields.io/badge/Playwright-captura-2EAD33?logo=playwright&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
[![Pruebas](https://github.com/ellieeeGB/SENTINEL/actions/workflows/pruebas.yml/badge.svg)](https://github.com/ellieeeGB/SENTINEL/actions/workflows/pruebas.yml)

</div>

## El problema

Las páginas oficiales avisan de accidentes, cierres viales, incendios y cortes de servicio, pero lo hacen en formatos distintos, a cualquier hora y mezclados con publicidad. Revisarlas a mano no escala.

SENTINEL captura esas publicaciones, las clasifica en español, estima su severidad y ubicación, y las deja en una base de datos lista para analizar.

En el respaldo del 2 de julio de 2026 la base reunía **136 páginas y 18,973 publicaciones**.

## Arquitectura

```mermaid
flowchart LR
    FB[Facebook] --> S[Scrapers<br/>Playwright + GraphQL]
    S -->|JSONL| M[(MinIO)]
    M --> P[Procesador<br/>reglas + DistilBERT]
    P --> DB[(PostgreSQL)]
    DB --> A[Analista<br/>SQL / pgAdmin]
```

La captura y el análisis son independientes. Si Facebook cambia o el análisis falla, los datos crudos se conservan y se pueden reprocesar.

## Qué hace

| Etapa | Detalle |
|---|---|
| Captura | Intercepta respuestas GraphQL, con respaldo por DOM y rotación de sesiones |
| Limpieza | Normaliza texto y elimina duplicados |
| Análisis | Categoría, sentimiento, severidad, ubicación, entidades y hashtags |
| Almacenamiento | Escritura idempotente, registro de errores y control de ciclos |
| Operación | Reparto de páginas entre scrapers y reporte de estado |

## Decisiones técnicas

- **Staging en archivos JSONL** entre captura y análisis, para no perder evidencia ante una falla.
- **Clasificación híbrida**: las reglas resuelven las señales claras y un modelo zero-shot cubre los casos ambiguos.
- **Procesamiento idempotente**: reprocesar un archivo no duplica registros.
- **Los errores son datos**: una línea corrupta se registra y el ciclo continúa.

## Estructura

```text
sentinel/
  captura/          navegador, recorrido de páginas, comentarios e imágenes
  extraccion/       lectura de respuestas GraphQL
  limpieza/         normalización y duplicados
  analisis/         clasificación, sentimiento, severidad y ubicación
  validacion/       esquemas y reglas de calidad
  almacenamiento/   base de datos, MinIO y archivos locales
  orquestacion/     ciclo completo y procesamiento de staging
  trabajadores/     modos, reparto de páginas y estado
  comandos/         tareas que se ejecutan desde la terminal
  configuracion/    ajustes y categorías
despliegue/         Docker para base de datos, procesador y scraper
pruebas/            pruebas de regresión
docs/               arquitectura, despliegue y modelo de datos
scripts/            preparación del entorno
```

## Inicio rápido

Requiere Python 3.11 o superior y Docker.

```bash
git clone https://github.com/ellieeeGB/SENTINEL.git
cd SENTINEL
bash scripts/preparar_entorno.sh
source .venv/bin/activate
```

Edita `.env` con tus contraseñas, pon `MEDIA_STORAGE_BACKEND=local` y levanta la base:

```bash
docker compose --env-file .env -f despliegue/base_de_datos/docker-compose.yml up -d --build
python -m sentinel iniciar-sesion-facebook
python -m sentinel importar-paginas-excel data/paginas_oficiales.xlsx
python -m sentinel ejecutar-worker --once
```

`python -m sentinel` muestra todos los comandos disponibles. Para instalar en servidores, ver [docs/despliegue.md](docs/despliegue.md).

## Pruebas

```bash
python -m unittest discover -s pruebas -t .
```

Las pruebas de base de datos se activan con `RUN_POSTGRES_TESTS=1` y **vacían tablas**: usa solo una base de pruebas.

## Uso responsable

Proyecto académico de la Universidad Politécnica de Querétaro. Trabaja sobre publicaciones de páginas oficiales. La severidad sirve para ordenar la revisión humana, no para declarar hechos. Quien lo use debe respetar los términos de servicio de la plataforma y la legislación de protección de datos. Este repositorio no incluye datos recolectados ni credenciales.
