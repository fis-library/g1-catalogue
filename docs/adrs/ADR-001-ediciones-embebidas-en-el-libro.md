# ADR-001 · Las ediciones van embebidas en el libro

- **Estado:** aceptada
- **Fecha:** 21/12/2026
- **Deciden:** G1 (Catálogo)
- **Tarea:** C2 · Modelo del catálogo

## Contexto

Un libro (obra) agrupa una o varias ediciones, y cada edición se identifica por su ISBN-13. Los demás
micros solo guardan el `bookId`.

El micro guarda sus datos en MongoDB, una base de datos documental. Este ADR no trata esa elección, sino
cómo guardar en ella la relación entre libro y ediciones. El modelo tiene que cumplir tres reglas:

1. Un ISBN no se repite en el catálogo.
2. Un libro siempre tiene al menos una edición, también si un alta falla a mitad.
3. La portada, el año y el número de ediciones del libro cuadran con sus ediciones.

Y servir a estos usos:

- **Carga inicial, volcado de Open Library y alta por ISBN:** añaden libros y ediciones, a veces a la vez.
- **Ficha:** muestra el libro con sus ediciones.
- **Lectura para otros micros:** hasta 50 libros resumidos de una vez.
- **`GET /editions/{isbn}`:** busca una edición y devuelve también su `bookId`.
- **Búsqueda:** devuelve libros, pero filtra también por datos de la edición (ISBN, idioma).

## Opciones

**A. Embebidas en el libro**

```json
{ "_id": "b1", "title": "Cien años de soledad", "edition_count": 2,
  "editions": [{ "isbn13": "9788437604947", "language": "es" },
               { "isbn13": "9780060883287", "language": "en" }] }
```

**B. Colección aparte**

```json
{ "_id": "b1", "title": "Cien años de soledad", "edition_count": 2 }

{ "_id": "e1", "book_id": "b1", "isbn13": "9788437604947", "language": "es" }
```

En B, un libro nuevo son varias escrituras, así que hay que elegir qué pasa si falla a mitad:

- **B1. Con una transacción:** se deshace todo. Necesita MongoDB en réplica, también en local y en la CI, y
  repetir la operación si dos altas chocan.
- **B2. Sin transacción:** se borra el libro si falla la edición. Si el proceso se cae antes, queda un libro
  sin ediciones que hay que ocultar o limpiar.

### Comparación

| | A. Embebidas | B. Aparte |
|---|---|---|
| Alta de libro o edición | Una sola escritura: se guarda entera o no se guarda | Varias escrituras (B1 o B2) |
| ISBN repetido en dos libros | Índice único | Índice único |
| ISBN repetido en el mismo libro | Regla de validación en la colección | El mismo índice único |
| Ficha completa | 1 consulta | 2 consultas |
| Buscar por ISBN o idioma | En el mismo documento | Cruza las dos colecciones o copia datos en el libro |
| `GET /editions/{isbn}` | Encuentra el libro por el índice y saca de él la edición | Directo |
| Uso del ORM de Django | Parcial: añadir ediciones y crear las reglas va con operaciones de MongoDB | Casi completo |
| Libros con muchísimas ediciones | El documento crece | Sin problema |

## Decisión

**Opción A:** cada libro es un documento que contiene la lista de sus ediciones.

- **Libro y ediciones cambian juntos.** Forman un agregado con el libro como raíz: una edición no existe sin
  su libro, y al añadirla cambian los datos del libro. MongoDB garantiza que la escritura de un documento es
  atómica, así que las reglas 2 y 3 se cumplen sin transacciones ni limpieza posterior.
- **Se leen juntos.** La ficha y los filtros de la búsqueda se resuelven en una sola colección.
- **La base de datos impide los ISBN repetidos**, con dos mecanismos:
  - un índice único en `editions.isbn13`, que evita que un ISBN esté en dos libros;
  - una regla de validación en la colección, que evita que se repita dentro del mismo libro. El índice único
    no cubre este caso. La misma regla impide guardar un libro sin ediciones.

## Consecuencias

**A favor**
- No hace falta MongoDB en réplica para dar de alta libros.
- Dos altas a la vez sobre el mismo libro no se pisan, si usan la función de alta.

**En contra, y cómo se trata**
- **`django-mongodb-backend` 5.2 no crea índices únicos dentro de listas embebidas**, y `unique=True` se
  ignora sin avisar. El índice y la regla de validación se crean a mano en una migración, con tests que
  comprueban que funcionan.
- **Guardar el libro entero con `save()` puede pisar ediciones** añadidas mientras tanto. Todas las altas
  pasan por una única función, que añade la edición y recalcula los datos del libro en la misma escritura.
- **El documento crece con cada edición.** Con el volumen previsto no es un problema. El volcado de Open
  Library debe limitar cuántas ediciones trae por libro.
- **Crear la regla de validación exige el rol `dbAdmin`** sobre la base del micro, además de `readWrite`. Hay
  que tenerlo en cuenta al crear el usuario en Atlas.
- **El backend no ejecuta los validadores de las ediciones** al validar un libro. Lo hace `Book.clean()`.
- **La base de datos no convierte ISBN-10 a ISBN-13.** Lo hace el código antes de guardar.
- **El índice de texto usa por defecto el campo `language` como idioma del documento**, y falla con idiomas
  que no conoce o con valores nulos. Se crea indicando otro nombre de campo.

## Cuándo revisarla

- Si hay libros con tantas ediciones que leerlos resulta lento.
- Si otros micros empiezan a guardar ediciones en lugar de libros.
- Si se sube a `django-mongodb-backend` 6.0.2 o posterior: ya permite declarar estas restricciones en el
  modelo, y sobraría parte de la migración.

## Comprobaciones

Con `django-mongodb-backend` 5.2.4 y MongoDB 7 y 8 en local, sin réplica. Están en los tests del repo:

- 60 altas de 30 ISBN sobre un mismo libro, 16 a la vez: se guardan las 30, sin pérdidas ni repetidos, y el
  número de ediciones es correcto.
- Un ISBN repetido se rechaza en otro libro y en el mismo, también escribiendo sin pasar por el ORM.
- Un libro nuevo con un ISBN que ya existe falla y no deja nada guardado.

Falta comprobarlo en Atlas, cuando esté disponible la URI. Son funciones estándar de MongoDB y se espera el
mismo resultado.

## Referencias

- [Contrato de la API de Catálogo](https://github.com/fis-library/docs/blob/main/openapi/catalogue.yaml)
- [MongoDB: reglas para diseñar el esquema](https://www.mongodb.com/company/blog/mongodb/6-rules-of-thumb-for-mongodb-schema-design)
- [MongoDB: transacciones](https://www.mongodb.com/docs/manual/core/transactions/)
- [Modelos en Django MongoDB Backend](https://www.mongodb.com/docs/languages/python/django-mongodb/current/model-data/models/)
