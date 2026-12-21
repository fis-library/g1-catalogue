# g1-catalogue

Micro de **Catálogo** de bUkS: catálogo global de libros y sus ediciones.

Django 5.2 + DRF + `django-mongodb-backend` + drf-spectacular, con Python 3.12.

## Arrancar en local

Hace falta una MongoDB a la que apunte `MONGODB_URI`, porque `runserver` comprueba las
migraciones al arrancar. Por ejemplo:

```bash
docker run -d -p 27017:27017 mongo:7
```

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
python manage.py migrate
python manage.py runserver 8000
```

Swagger en <http://localhost:8000/api/v1/catalogue/docs>. Para las rutas protegidas, pulsa
**Authorize** y escribe `dummy-<userId>`, por ejemplo `dummy-u-123`.

## Variables de entorno

Están todas en [`.env.example`](.env.example), con sus valores por defecto. Con `ENV=prod`,
`DJANGO_SECRET_KEY` y `MONGODB_URI` son obligatorias.

## Endpoints

Prefijo `/api/v1/catalogue/`. Todas las rutas piden `Authorization: Bearer dummy-<userId>`
salvo `health`, `ready`, `docs` y `openapi.json`.

| Método | Ruta | Para qué |
|---|---|---|
| GET | `health` | Liveness, sin tocar la base de datos |
| GET | `ready` | 200 si conecta con MongoDB; si no, 503 |
| GET | `docs`, `openapi.json` | Swagger UI y esquema OpenAPI |
| GET | `books?q=` | Búsqueda paginada (stub: solo busca en el título) |
| GET | `books?ids=a,b&view=summary` | Hasta 50 fichas condensadas |
| GET | `books/{bookId}` | Ficha con sus ediciones (`?view=summary` la condensa) |

Los endpoints de libros son stubs con datos fijos ([`catalogue/fixtures.py`](catalogue/fixtures.py)).

## Modelo

Tres colecciones, en [`catalogue/models.py`](catalogue/models.py):

| Colección | Qué guarda |
|---|---|
| `books` | El libro, con sus ediciones y sus autores (id y nombre) dentro |
| `authors` | Autores |
| `genres` | Géneros; el id es un slug, como `realismo-magico` |

Por qué las ediciones van dentro del libro: [ADR-001](docs/adrs/ADR-001-ediciones-embebidas-en-el-libro.md).

- **Las altas se hacen siempre con [`catalogue/services.py`](catalogue/services.py)** (`create_book` y
  `add_edition`). Normalizan el ISBN, validan y no pisan otras altas. No uses `Book.save()` para añadir
  ediciones.
- **`migrate` crea los índices y las reglas** (ISBN único e índice de texto). El usuario de MongoDB necesita
  los roles `readWrite` y `dbAdmin` sobre la base del micro; con solo `readWrite`, `migrate` falla.

## Eventos

Ninguno todavía.

## Tests

```bash
pytest                  # todos; sin MongoDB se saltan los que lo necesitan
pytest -m "not mongo and not e2e"   # solo los que no lo necesitan
```

Los que llevan la marca `mongo` usan la base `test_<nombre>`, que se crea y se borra sola. Con `ENV=ci`
fallan si no hay MongoDB, en vez de saltarse.

## Estructura

```
config/              settings y urls
catalogue/
  models.py          libro, ediciones, autores y géneros
  services.py        altas de libros y ediciones
  isbn.py            validación y conversión de ISBN
  migrations/        colecciones, índices y reglas
  views.py           endpoints
  serializers.py     forma de respuestas y parámetros (y del OpenAPI)
  fixtures.py        datos fijos de los stubs
  authentication.py  Bearer dummy-<userId>
  errors.py          formato de error {code, message, details?}
docs/adrs/           decisiones de arquitectura
tests/
  in_process/        con el cliente de Django
  out_of_process/    contra el micro levantado (marca e2e; aún vacío)
```
