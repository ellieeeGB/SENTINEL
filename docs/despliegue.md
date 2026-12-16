# Despliegue

Todos los comandos se ejecutan desde la raíz del repositorio. Cada servidor tiene su propio `.env`, creado a partir de `.env.example`.

## 1. Base de datos

```bash
docker compose --env-file .env -f despliegue/base_de_datos/docker-compose.yml up -d --build
```

Abre los puertos 5432 y 9000 solo a las IP de los otros nodos.

Para restaurar un respaldo en formato custom:

```bash
bash despliegue/base_de_datos/restaurar_respaldo.sh backups/respaldo.dump
```

## 2. Procesador

En `.env`, apunta `POSTGRES_HOST`, `MINIO_ENDPOINT` y `MINIO_PUBLIC_ENDPOINT` al servidor de base de datos.

```bash
docker compose --env-file .env -f despliegue/procesador/docker-compose.yml up -d --build
```

## 3. Scraper

Inicia sesión una vez en una máquina con pantalla y copia el archivo de sesión a `data/lake/session/`.

```bash
python -m sentinel iniciar-sesion-facebook
python -m sentinel repartir-paginas --pages-per-scraper 10 --shared-fb-session
docker compose --env-file .env -f despliegue/scraper/docker-compose.yml -f despliegue/scraper/docker-compose.scrapers.yml up -d --build
```

## Sincronizar el reparto entre servidores

El procesador genera `data/trabajadores.json`. Para que un scraper lo reciba, crea una llave SSH restringida a ese archivo y programa:

```bash
PROCESSOR_SSH=usuario@host bash despliegue/scraper/sincronizar_reparto.sh
```
