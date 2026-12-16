# g1-catalogue

Micro de **Catálogo** de bUkS (G1). Catálogo global de libros y sus ediciones: búsqueda,
ficha del libro, consulta por ISBN y fichas condensadas para otros micros.

Stack: Python 3.12, Django 5.2, Django REST Framework, `django-mongodb-backend` y
drf-spectacular. Sigue [`fis-library/docs/infrastructure/conventions.md`](https://github.com/fis-library/docs/blob/main/infrastructure/conventions.md).
El contrato de la API es `fis-library/docs/openapi/catalogue.yaml`.

> **Estado: esqueleto C1.** `health` y `ready` son definitivos. Los endpoints de libros son
> **stubs** que leen de un JSON fijo ([`catalogue/data/books.json`](catalogue/data/books.json))
> con la forma final del contrato. El modelo en MongoDB (C2/C3) y Open Library (C4) llegan después.

## Arrancar en local

Requisitos: Python 3.12 y Docker (para MongoDB).

```bash
# 1. MongoDB local
docker compose up -d

# 2. Entorno de Python
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

# 3. Configuración
cp .env.example .env               # y ajusta lo que haga falta

# 4. Arrancar
python manage.py migrate
python manage.py runserver 8000
```

- Salud: <http://localhost:8000/api/v1/catalogue/health>
- Disponibilidad (comprueba Mongo): <http://localhost:8000/api/v1/catalogue/ready>
- Swagger UI: <http://localhost:8000/api/v1/catalogue/docs>
- OpenAPI: <http://localhost:8000/api/v1/catalogue/openapi.json>

Para probar desde Swagger, pulsa **Authorize** y escribe `dummy-<userId>` (por ejemplo `dummy-u-123`).

```bash
curl -H "Authorization: Bearer dummy-u-123" "http://localhost:8000/api/v1/catalogue/books?q=sombra"
```

## Tests

```bash
pytest
```

- `tests/in_process/`: con el cliente de pruebas de Django, sin servidor ni MongoDB (el ping a Mongo se simula).
- `tests/out_of_process/`: contra el micro levantado (marca `e2e`, se saltan por defecto). Aún vacíos.

## Variables de entorno

| Variable | Por defecto (fuera de `prod`) | Para qué |
|---|---|---|
| `ENV` | `local` | `local`, `ci` o `prod`. En `prod` son obligatorias `DJANGO_SECRET_KEY` y `MONGODB_URI` |
| `PORT` | `8000` | Puerto del micro (lo usará gunicorn en la imagen, tarea I1) |
| `LOG_LEVEL` | `INFO` | Nivel de log |
| `DJANGO_SECRET_KEY` | clave insegura de desarrollo | Clave de Django |
| `DJANGO_DEBUG` | `0` | Modo debug si vale exactamente `1` |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Hosts permitidos, separados por comas |
| `MONGODB_URI` | `mongodb://localhost:27017/buks_catalogue` | Conexión a MongoDB. La base sale de la ruta; si no la trae, `buks_catalogue` |
| `CATALOGUE_MONGODB_TIMEOUT_MS` | `3000` | Tiempo máximo para encontrar Mongo (`/ready` da 503 pasado este tiempo) |
| `CATALOGUE_MONGO_PORT` | `27017` | Puerto del Mongo del `docker-compose.yml` local |

En local se puede usar un `.env` en la raíz (se carga con `python-dotenv` si está instalado).
Nunca se sube al repo ni va dentro de la imagen.

## Endpoints

Prefijo `/api/v1/catalogue/`. Todo pide `Authorization: Bearer ...` salvo `health`, `ready`,
`docs` y `openapi.json`. Mientras no esté el JWT de Auth se acepta `Bearer dummy-<userId>`.

| Método | Ruta | Para qué | Estado |
|---|---|---|---|
| GET | `health` | Liveness, sin tocar la BD | Definitivo |
| GET | `ready` | Readiness: 200 si conecta con Mongo, 503 `NOT_READY` si no | Definitivo |
| GET | `books` | Búsqueda (`q`, `genre`, `author`, `language`, `yearFrom`, `yearTo`, `sort`) o lectura por `?ids=` | Stub |
| GET | `books?ids=a,b&view=summary` | Hasta 50 fichas condensadas para otros micros | Stub |
| GET | `books/new` | Novedades de la última actualización periódica | Stub |
| GET | `books/{bookId}` | Ficha con sus ediciones (`?edition=` elige la edición; `?view=summary` la condensa) | Stub |
| GET | `books/{bookId}/editions` | Ediciones paginadas | Stub |
| GET | `editions/{isbn}` | ¿Está este ISBN (10 o 13, con o sin guiones) en el catálogo? | Stub |
| GET | `genres` | Géneros para el filtro | Stub |
| GET | `authors?q=` | Autocompletar autores | Stub |
| GET | `saved-searches` | Mis búsquedas guardadas (siempre vacía en C1) | Stub |

Convenciones de la API: campos en `camelCase`, paginación `?limit=20&offset=0` con respuesta
`{items, total, limit, offset}`, y errores `{code, message, details?}`.

Aún no están: `POST books/isbn/{isbn}` (alta por ISBN, C4) y el resto de rutas de búsquedas guardadas.
Tampoco las restricciones de plan con SPACE (`403 FEATURE_NOT_IN_PLAN`).

## Eventos

Ninguno todavía. Publicará `catalog.book.created`, `catalog.books.updated` y
`catalog.savedsearch.matched`, y escuchará `user.deleted` (ver el contrato).

## Estructura

```
config/              settings (solo variables de entorno) y urls
catalogue/
  views.py           endpoints
  serializers.py     forma de las respuestas y de los parámetros (y del OpenAPI)
  repository.py      fuente de datos de los stubs; se sustituye por MongoDB en C2/C3
  authentication.py  Bearer dummy-<userId> (se sustituye por el JWT de Auth)
  errors.py          formato de error común
  isbn.py            normalización ISBN-10/13
  data/books.json    datos fijos de los stubs
tests/in_process/    tests con el cliente de Django
```
