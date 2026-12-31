# Open Library

Cómo se comporta la API de la que Catálogo sacará los libros, sus límites y cómo conviene usarla. Es la base de la
integración (C4), el rate limit y la caché (C10), el circuit breaker (C11) y la ficha técnica (Q5).

- **Documentado** es lo que dice Open Library en sus páginas, consultadas el 31/12/2026.
- **Observado** sale de 24 peticiones hechas ese día, de una en una, con pausa y sin identificarse. Es una muestra
  pequeña: los tiempos son orientativos.

## En resumen

| Para | Endpoint | Peticiones |
|---|---|---|
| Alta por ISBN | `/search.json?q=isbn:…` → `/books/{id}.json` → `/works/{id}.json` | 3 |
| Alta, si la búsqueda no lo encuentra | `/isbn/{isbn}.json`, siguiendo la redirección | 2, y después obra y autores |
| Volcado: encontrar libros | `/search.json` con `fields` y `limit` | 1 por página |
| Volcado: ediciones de un libro | `/works/{id}/editions.json?limit=50` | 1 por cada 50 ediciones |
| Portada | `https://covers.openlibrary.org/b/id/{id}-L.jpg` | Ninguna del micro: la carga el navegador |
| Miles de libros | [Volcados mensuales](https://openlibrary.org/developers/dumps), no la API | — |

## Límites y normas (documentado)

| Qué | Límite | Fuente |
|---|---|---|
| Sin identificarse | 1 petición por segundo | [API](https://openlibrary.org/developers/api) |
| Con `User-Agent` identificado | 3 peticiones por segundo | [API](https://openlibrary.org/developers/api) |
| Portadas por ISBN, OCLC o LCCN | 100 por IP cada 5 minutos; al pasarse, 403 | [Covers](https://openlibrary.org/dev/docs/api/covers) |
| Portadas por id de portada u OLID | Sin ese límite | [Covers](https://openlibrary.org/dev/docs/api/covers) |
| RecentChanges | `limit` hasta 1.000 y `offset` hasta 10.000 | [RecentChanges](https://openlibrary.org/dev/docs/api/recentchanges) |

- **Identificarse** es enviar el nombre de la aplicación y un correo o teléfono de contacto. En Catálogo sale de
  `CATALOGUE_OPENLIBRARY_USER_AGENT`.
- **Uso previsto:** la API no está pensada como fuente de datos de servicios de terceros, sobre todo si son masivos o
  comerciales con mucho tráfico. Dan prioridad, entre otros, a proyectos de código abierto y educativos
  ([API](https://openlibrary.org/developers/api)).
- **Registro:** piden registrar la aplicación en un formulario, enlazado en
  [esa página](https://openlibrary.org/developers/api). No dicen que sea obligatorio.
- **Piden** guardar las respuestas en caché y usar `search.json` para los lotes.
- **No permiten** cientos de peticiones libro a libro, repartirlas entre varias IP, extraer datos de las páginas HTML
  ni usar la API como base de un servicio comercial con mucho tráfico. Pueden limitar o bloquear a quien lo haga.
- **Datos masivos:** hay volcados mensuales. El de ediciones ocupa unos 9,2 GB y el de obras, 2,9 GB. Las portadas
  tampoco se pueden descargar en masa.
- **Pueden cambiar** los campos de la búsqueda, y RecentChanges es experimental.

**No está documentado:** qué código devuelve al superar el límite general, si ese límite va por IP, ni el máximo de
`limit` en la búsqueda. No se ha forzado ningún límite para averiguarlo.

## Endpoints (observado)

Casi todas las respuestas tardaron entre 0,5 y 0,9 s. Ninguna respuesta JSON trajo `Cache-Control`.

| Petición | Código | Tiempo | Tamaño |
|---|---|---|---|
| ISBN que existe (13 o 10 dígitos) | 302 y 200 | 1,0–1,2 s en total | 1,3 KB |
| ISBN válido que no existe | 404, **en HTML** | 0,85 s | 47 KB |
| ISBN mal formado | 404, en JSON | 0,56 s | 44 B |
| Búsqueda por un ISBN | 200 | 0,50 s | 0,6 KB |
| Búsqueda por tres ISBN | 200 | 0,57 s | 1,6 KB |
| Búsqueda sin resultados | 200, con `docs` vacío | 0,49 s | 0,2 KB |
| Búsqueda con `limit=1500` | 200 | 3,14 s | 41 KB |
| Obra | 200 | 0,56 s | 4,3 KB |
| Obra que no existe | 404, en JSON | 0,51 s | 48 B |
| 50 ediciones de una obra | 200 | 0,78 s | 47 KB |
| Autor | 200 | 0,50 s | 3,8 KB |
| Portada, por id o por ISBN | 302 a archive.org | 0,5–0,6 s, sin la imagen | — |
| RecentChanges | 200 | 0,5–0,6 s | 0,4–1,8 KB |

### ISBN: `/isbn/{isbn}.json`

- Redirige a `/books/{id}.json`, así que cuesta dos peticiones.
- Da la edición: `title`, `publishers`, `publish_date`, `number_of_pages`, `languages`, `series`, `covers` y `works`. De
  los autores y la obra solo da el id.
- **Puede faltar el ISBN buscado.** Al pedir `9788437604947`, la edición solo traía `isbn_10`. Hay que guardar el que
  se pidió y convertirlo con `catalogue/isbn.py`.
- **El idioma llega como `/languages/spa`** (`spa` en la búsqueda) y el modelo guarda `es`: hay que convertirlo.
- **También pueden faltar las páginas,** como en la edición de `9780307474728`. No hay que rellenarlas con
  `number_of_pages_median`, de la búsqueda: es un dato de la obra, no de la edición.
- **Hay fichas falsas.** `9780000000002` es un ISBN correcto que alguien usó para un libro con `isbn_10` `0000000000`.
- Conviene validar el ISBN antes de llamar y mirar el código de respuesta antes de leer el JSON: el 404 puede ser HTML.

### Búsqueda: `/search.json`

| Parámetro | Para qué |
|---|---|
| `q` | `isbn:9788437604947`, `title:dune language:spa` o varios: `isbn:(A OR B OR C)` |
| `fields` | Solo los campos que hacen falta. Los de la edición, como `editions.title` |
| `lang=es` | Prefiere las ediciones en español, sin excluir el resto |
| `limit`, `page` | Paginación; `page` empieza en 1 |

- Cada resultado es una **obra**, con la edición que mejor encaja en `editions.docs`. Da los nombres de los autores y
  `first_publish_year`, que `/isbn` no tiene.
- `editions.docs` trajo siempre una sola edición, aunque `editions.numFound` fuera 4 o 6.
- Se pidió `editions.number_of_pages` y no llegó en ningún resultado: las páginas hay que sacarlas de la edición.
- `isbn` mezcla los de 10 y 13 dígitos. Los resultados no siguen el orden en que se piden los ISBN: hay que
  emparejarlos por su valor.
- El título de la obra puede estar en inglés («The Hobbit») y el de la edición, en español.

### Obras: `/works/{id}.json` y `/works/{id}/editions.json`

- La obra da `title`, `description`, `subjects`, `covers` y el id de los autores, no su nombre.
- **Una obra fusionada responde 200, no 302** (visto en un solo caso). El cuerpo trae
  `"type": {"key": "/type/redirect"}` y la obra buena en `location`. Sin comprobarlo se guardaría un libro vacío.
- Las ediciones se paginan con `limit` y `offset`. `size` es el total y `links.next`, la página siguiente.
- Faltan muchos datos. De 50 ediciones de *Cien años de soledad*, 36 tenían páginas, 25 portada y 21 `isbn_13` (39,
  `isbn_10`); a 7 les faltaba el idioma. Las fechas venían como `1988`, `May 02, 2015` o `1975?`.

### Autores: `/authors/{id}.json`

Da `name`, `alternate_names`, `bio`, fechas y `remote_ids`. Si se usa la búsqueda no suele hacer falta: ya trae el
nombre y el id.

### Portadas: `covers.openlibrary.org`

- `/b/id/{id}-{S|M|L}.jpg`, con el id de `covers` o `cover_i`.
- Responde con una redirección a archive.org. Quien la descargue tiene que seguirla.
- **Una portada que no existe da 200** y un GIF de 1×1. Con `?default=false` da 404.
- La portada de la edición y la de la obra pueden ser distintas.
- La URL por ISBN es la que tiene el límite de 100. Los ejemplos de `catalogue.yaml` la usan; el seeder ya guarda la
  URL por id.

### RecentChanges: `/recentchanges.json`

- Se filtra por fecha y tipo, por ejemplo `/recentchanges/2026/12/30/merge-works.json`, y con `bot=false`.
- Cada cambio trae `kind`, `timestamp`, `changes` (id y revisión) y `data`. En `merge-works`, `data` indica la obra que
  queda (`master`) y las que desaparecen (`duplicates`).
- Mezcla los libros con listas y cuentas nuevas: hay que filtrar por tipo.
- Incluye `author` e `ip` de quien edita. Son datos personales y no hay que guardarlos ni escribirlos en los logs.

## Recomendaciones

Son propuestas a partir de lo anterior. Se deciden en cada tarea.

### Integración (C4)

- Para cada alta: la búsqueda da la obra, los autores y el año; `/books/{id}.json`, la edición con sus páginas;
  `/works/{id}.json`, la sinopsis y los temas. El método para géneros, títulos y años está en la issue de C4.
- Si la búsqueda no encuentra el ISBN, probar con `/isbn` antes de responder que no existe. Es una precaución: no se ha
  comprobado si la búsqueda tarda en incluir los libros nuevos.
- En el volcado, pedir páginas de 50 a 100 resultados y solo los campos necesarios.
- Guardar la portada por id y dejarla en `null` si no hay.

### Ritmo y caché (C10)

- **Ritmo:** 1 petición por segundo sin `User-Agent` y 2 con él, para dejar margen hasta las 3. Las redirecciones de
  `/isbn` cuentan como otra petición.
- **El límite es de todo el micro.** El volcado y cada proceso de gunicorn tienen que compartirlo: un contador en
  memoria no basta.
- **Un 429 o un 403:** parar y esperar lo que diga `Retry-After` o, si no viene, un minuto. No reintentar enseguida.

| Qué guardar | Cuánto |
|---|---|
| Ediciones, obras y autores | 7 días |
| Búsquedas | 1 día |
| ISBN que no existe | 1 hora, por si alguien lo añade |
| Errores, 429 y 5xx | Nada |
| Imágenes de las portadas | Nada: solo se guarda la URL |

### Circuit breaker (C11)

- **Timeout de cada petición:** 3 s para conectar y 5 s para leer en el alta; 15 s de lectura en el volcado, que pide
  páginas grandes.
- **Máximo para toda el alta: 10 s,** con las esperas del rate limit incluidas. Los timeouts de cada petición no bastan:
  tres peticiones pueden sumar 24 s y el camino por `/isbn`, con al menos cinco, 40 s. El gateway corta a los 15 s y
  gunicorn, por defecto, a los 30 s. Si se agota, responder 503 `EXTERNAL_API_UNAVAILABLE` sin crear nada.
- **Cuentan como fallo** los timeouts, los errores de conexión, los 5xx, el 429 y el 403. Un 404 o una búsqueda vacía,
  no: son respuestas correctas.
- Con el circuito abierto, responder 503 `EXTERNAL_API_UNAVAILABLE` con `Retry-After`, como dice el contrato.
