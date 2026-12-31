# g1-catalogue

Micro de **Catálogo** de bUkS: catálogo global de libros y sus ediciones.

Django 5.2 + DRF + `django-mongodb-backend` + drf-spectacular, con Python 3.12.

## Arrancar en local

### Con Docker

Levanta el micro y su MongoDB:

```bash
cp .env.example .env               # y cambia los CAMBIAME de Django y de MongoDB
docker compose up --build
```

El usuario y la contraseña de `MONGODB_URI` son los mismos que en `MONGO_INITDB_*`. Mejor solo con letras
y números. En "Servicios", el broker y SPACE todavía no se usan.

En menos de un minuto, `docker compose ps` muestra `app` como `healthy`. El micro queda en el puerto 8001 y
MongoDB en el 27018; se cambian con `APP_PORT` y `MONGO_PORT`. Auth usa 8000 y 27017 y Catálogo 8001 y 27018,
para poder tener los dos levantados a la vez.

`docker compose down` lo para; con `-v` borra también los datos.

### Con `runserver`

Para programar sin reconstruir la imagen. Con el `.env` ya creado, levanta solo MongoDB:

```bash
docker compose up -d db
```

En el `.env`, cambia `db:27017` por `localhost:27018` en `MONGODB_URI`: el nombre `db` solo existe dentro de
Docker. Para volver a levantar el micro con Docker, deshaz ese cambio.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver 8001
```

Swagger en <http://localhost:8001/api/v1/catalogue/docs>. Para las rutas protegidas, pulsa
**Authorize** y pega un token (ver [Autenticación](#autenticación)).

### Con el gateway

Lo normal es usar el compose global de [`app`](https://github.com/fis-library/app). Para conectar solo este
micro, con el [gateway](https://github.com/fis-library/gateway) ya arrancado:

```bash
docker network connect --alias catalogue buks buks-catalogue-app-1
curl http://localhost:8080/api/v1/catalogue/health
```

Hay que repetirlo cada vez que se vuelva a crear el contenedor. CORS lo configura el gateway, no el micro.

## Variables de entorno

Están todas en [`.env.example`](.env.example). Con `ENV=prod` son obligatorias `DJANGO_SECRET_KEY`,
`MONGODB_URI` y una de las dos del JWT: `JWT_PUBLIC_KEY` o `JWT_JWKS_URL`.

La base de datos es la de `MONGODB_DB_NAME`. Si falta, la que lleve `MONGODB_URI` en la ruta y, si no,
`buks_catalogue`.

`CATALOGUE_OPENLIBRARY_USER_AGENT` es cómo nos identificamos ante Open Library: `bUkS-catalogue (<correo del
equipo>)`. El valor real va solo en el `.env`. Es opcional: vacía, el micro arranca igual, pero el límite baja de 3
peticiones por segundo a 1. Todavía no la usa ningún código. Endpoints, límites y qué guardar en caché:
[Open Library](docs/open-library.md).

## Autenticación

Las rutas protegidas piden `Authorization: Bearer <token>`, con uno de estos dos:

- **El JWT de Auth.** El micro comprueba la firma con la clave pública, sin llamar a Auth en cada petición. La
  clave es `JWT_PUBLIC_KEY` y, si está vacía, la que publica Auth en `JWT_JWKS_URL`.
- **`dummy-<userId>`**, para trabajar sin Auth. Solo vale con `ENV=local` o `ENV=ci`. Si falta `ENV` se toma
  `local`, así que en producción hay que poner `ENV=prod`.

Si un token bueno da 401, mira el log: avisa cuando el problema es la clave y no el token. Cómo conseguir un token
y qué URL poner: [guía del JWT](https://github.com/fis-library/docs/blob/main/infrastructure/jwt-guide.md).

## Endpoints

Prefijo `/api/v1/catalogue/`. Todas las rutas piden token
salvo `health`, `ready`, `docs` y `openapi.json`.

| Método | Ruta | Para qué |
|---|---|---|
| GET | `health` | Liveness, sin tocar la base de datos |
| GET | `ready` | 200 si conecta con MongoDB; si no, 503 |
| GET | `docs`, `openapi.json` | Swagger UI y esquema OpenAPI |
| GET | `books?q=` | Búsqueda paginada; sin `q`, todos los libros por título |
| GET | `books?ids=a,b&view=summary` | Hasta 50 fichas condensadas |
| GET | `books/{bookId}` | Ficha con sus 20 ediciones más recientes (`?view=summary` la condensa) |

`q` busca, sin distinguir tildes ni mayúsculas, en el título, en el de cualquier edición y en los autores. Tienen que
estar todas las palabras y al menos una, completa: `anos de soledad` encuentra *Cien años de soledad*, pero `sole` no.
Las demás pueden ser parte de otra palabra, así que `cien sole` también lo encuentra.

Los libros salen de MongoDB: hasta que se cargan los [datos iniciales](#datos-iniciales), la lista está vacía.
Cada base de datos genera sus propios `bookId`, así que cambian de un entorno a otro y no hay que fijarlos en el
código.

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
- **El título del libro es el de su edición principal**, igual que la portada. Quien da de alta el libro elige
  esa edición: en español si la hay; si no, en inglés; si no, cualquiera. La búsqueda encuentra el libro por el
  título de cualquiera de sus ediciones.
- **`migrate` crea los índices y las reglas** (ISBN único e índice de texto). El usuario de MongoDB necesita
  los roles `readWrite` y `dbAdmin` sobre la base del micro; con solo `readWrite`, `migrate` falla.

## Datos iniciales

```bash
python manage.py migrate
python manage.py seed_catalogue                 # con Docker: docker compose exec app python manage.py ...
python manage.py seed_catalogue --file otro.json
```

Carga géneros, autores y libros de [`catalogue/seed/books.json`](catalogue/seed/books.json). No se ejecuta solo
al arrancar, no llama a ninguna API y no borra nada: si se repite, solo añade lo que falta.

- **Si el JSON está mal formado** o usa un género o un autor que no existe, no escribe nada.
- **Si un libro no es válido,** avisa, carga los demás y termina con error.
- **Si un ISBN ya está en otro libro,** avisa y lo omite.

En cada libro, la primera edición es la principal: de ella salen el título y la portada. El año del libro
(`first_published_year`) es el de la obra original y cada edición tiene el suyo en `published_date`.

Son 300 libros con 743 ediciones. 28 libros tienen varias, para probar la ficha y la búsqueda con otros idiomas.

Los datos se descargaron en diciembre de 2026 de [Open Library](https://openlibrary.org). Los años y los nombres
de los autores son los de [Wikidata](https://www.wikidata.org) cuando los tiene. Los géneros se calcularon con la
clasificación Dewey y los temas de cada libro, así que alguno puede no encajar. A mano se corrigieron unos 100
títulos y 33 años; estos últimos, sin contrastar con otra fuente. Las obras antiguas llevan el año de su primera
edición impresa. Las sinopsis son las de Open Library, en el idioma en que estén, y algunas pueden tener derechos
de autor.

## Eventos

Ninguno todavía.

## Tests

```bash
pytest                  # todos; sin MongoDB se saltan los que lo necesitan
pytest -m "not mongo and not e2e"   # solo los que no lo necesitan
```

Los que llevan la marca `mongo` usan la base `test_<nombre>`, que se crea y se borra sola. Con `ENV=ci`
fallan si no hay MongoDB, en vez de saltarse.

Los de `tests/out_of_process` llaman por HTTP al micro ya levantado y solo se ejecutan si se piden. `BASE_URL` cambia la
dirección (por defecto, `http://localhost:8000`; con Docker es `http://localhost:8001`):

```bash
pytest tests/out_of_process -m e2e
```

Antes de subir cambios, pasa también el lint: `ruff check .` (con `--fix` arregla lo que puede).

La CI ([`ci.yml`](.github/workflows/ci.yml)) pasa el lint, la validación del OpenAPI y todos los tests en cada PR y en
cada push a `develop` o `main`. En esos push, si todo está en verde, publica la imagen en GHCR.

El job `Contrato` compara el OpenAPI del código con el acordado en `fis-library/docs`
([`compare_openapi.py`](scripts/compare_openapi.py)). De momento solo informa.

## Estructura

```
config/              settings y urls
catalogue/
  models.py          libro, ediciones, autores y géneros
  services.py        altas de libros y ediciones
  selectors.py       lecturas de libros; las vistas no consultan la base de datos
  isbn.py            validación y conversión de ISBN
  migrations/        colecciones, índices y reglas
  seed/              datos iniciales
  management/        comando seed_catalogue
  views.py           endpoints
  serializers.py     forma de respuestas y parámetros (y del OpenAPI)
  tokens.py          validación del JWT con la clave pública de Auth
  authentication.py  usuario de la petición, según el token
  errors.py          formato de error {code, message, details?}
docs/adrs/           decisiones de arquitectura
docs/open-library.md  cómo se comporta la API de Open Library y sus límites
tests/
  in_process/        con el cliente de Django
  out_of_process/    contra el micro levantado (marca e2e)
```
