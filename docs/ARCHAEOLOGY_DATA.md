# Datos arqueológicos locales

El espacio nuevo usa una base `project.sqlite` por proyecto y no altera las bases
del Hub, los catálogos existentes ni los inventarios anteriores. La carpeta la
elige el usuario. Un bloqueo exclusivo impide abrir el mismo proyecto con dos
instancias del espacio arqueológico. SQLite usa claves foráneas, WAL y
`synchronous=FULL`.

`ProjectStore` almacena UUID internos y conserva `originalId` como texto. No admite
identificadores numéricos que hayan perdido ceros. Proyecto, pozo, contexto/nivel,
observación, material, muestra, medio, transcripción, captura y entregable están
relacionados en una base local; los enlaces entre registros tienen claves foráneas.
Los valores nulos se mantienen separados de cero. Se validan estados, referencias,
unidades y orden de profundidades. Los campos longitud/latitud requieren EPSG:4326;
la altura se conserva por separado y no se transforma en esta capa de datos.

Cada escritura exige responsable y motivo. Las revisiones impiden guardar una ficha
obsoleta sobre otra más reciente. El historial conserva instantáneas completas antes
y después y fecha UTC. Cambiar la zona horaria del proyecto modifica la presentación,
no los instantes almacenados. La marca `demo` es explícita y vale falso al crear.
La API no ofrece borrado de registros.

Una propuesta con `data.origin=automatic` necesita procedencia `data.source`.
Para validarla, la escritura debe incluir `data.humanReviewed=true` como booleano
y responsable; la transcripción además requiere texto revisado. La regla se aplica
en persistencia, también al importar y al editar campos genéricos. `data.proposal`
se conserva junto al texto revisado y a las instantáneas del historial.

## Importación

Toda la tabla se importa dentro de una sola transacción SQLite y cada fila usa su
propio `SAVEPOINT`. Una fila inválida se revierte sola y no afecta a las aceptadas;
las aceptadas se confirman juntas al final. Si la aplicación se interrumpe durante
la importación, la base queda como estaba antes de empezar, no a medias. El informe devuelve accepted/rejected/pending,
contadores, número de fila, motivo y registro. Los errores de tipado de la vista
previa se transmiten mediante `importError` y se rechazan antes de escribir.

Si el propio motor SQLite revierte la transacción completa por su cuenta —disco
lleno, un error de E/S o falta de memoria— un `SAVEPOINT` posterior ya no existe.
`ProjectStore` detecta ese caso (el `ROLLBACK TO` de limpieza falla) y detiene la
importación en vez de seguir fila por fila, que habría abierto transacciones
nuevas sin que el código lo notara y confirmado algunas filas de forma aislada.
Una vez detectada la pérdida, la instancia abierta rechaza cualquier escritura
nueva («La transacción anterior se perdió…») hasta reabrir el proyecto, momento
en el que `PRAGMA quick_check` vuelve a comprobar la base. El comportamiento se
reproduce de forma determinista con un disparador `RAISE(ROLLBACK,…)` en
`tests/project_store_tests.cpp` (`engineRollbackDuringImportRefusesFurtherWritesUntilReopened`).

Las decisiones de conflicto son explícitas: reject rechaza duplicados; skip los
deja pendientes sin escritura; update actualiza el mismo UUID, combina los campos
de datos suministrados y registra el cambio. Los estados y los datos no asignados
se conservan. Si cambian la longitud, la latitud o el CRS original, la derivación
previa se retira del registro vigente y queda en el historial. La identidad única es tipo + padre +
identificador original. Un reintento no crea una segunda copia de ese registro.

## Consulta paginada

`recordPage(filter, offset, limit)` filtra en SQLite por `kind`, `kinds`,
`workState`, `reviewState`, `parentId`, `excludeId` y `search`, y devuelve la
página ordenada por tipo, identificador original y UUID junto con el total.
`search` busca en el identificador original, el título y el código de tipo; los
caracteres `%` y `_` se buscan literalmente. SQLite sólo ignora mayúsculas en
ASCII. `recordCounts()` agrupa por avance, revisión y tipo sin decodificar las
fichas; `recordReferences(kinds)` devuelve campos ligeros (los medios incluyen
ruta y si son administrados) y `mapPoints()` sólo los pozos con longitud y
latitud numéricas. `records()` sigue disponible para exportar y para la ficha
avanzada.

El controlador del Hub mantiene una página de 200 registros (`records`,
`recordPage`), los recuentos, los medios y los puntos del mapa. El selector de
padre consulta hasta 200 pozos o contextos con `parentOptions()` y conserva el
padre actual aunque no coincida con la búsqueda. Una ficha seleccionada fuera de
la página se obtiene con `recordById()`.

## Archivos y respaldo

Los adjuntos administrados se copian a `attachments/<UUID>/<nombre>` y se comprueban
por SHA-256. Las referencias externas conservan su ruta y huella, sin copiarse al
proyecto. `mediaLinks()` informa existencia y ruta resuelta; relocalizar comprueba
la huella antes de aceptar un archivo movido. Una referencia externa sigue siendo
externa tras un respaldo y puede requerir relocalización en otro equipo.

El respaldo exige una carpeta nueva fuera del proyecto. Produce instantáneas SQLite
con `VACUUM INTO` (también para tasks.sqlite si existe), copia adjuntos administrados
y calcula un manifiesto de integridad. La restauración verifica todos los hashes,
la identidad/versión de la base, integridad SQLite y claves foráneas. Publica el
proyecto restaurado en una carpeta nueva y no sobrescribe proyectos existentes.
El respaldo adquiere `tasks.lock`, compartido con el procesador de lotes; el servicio
de tareas debe cerrarse antes de respaldar y puede reconstruirse después. Esta
condición evita una instantánea cruzada mientras un trabajador cambia resultados.
Las carpetas `.partial-<UUID>` de una operación fallida se conservan para inspección
y no se presentan como respaldos completos.

## Versiones del esquema y migraciones

| Versión | Cambio | Desde |
|---|---|---|
| 1 | Tablas `project`, `records`, `record_links`, `history` | 0.7.0 |
| 2 | Índices `history_record`, `records_parent`, `record_links_target` | posterior a 0.7.1 |

Las bases de otra aplicación, con `user_version` menor que 1 o de una versión más
reciente se rechazan sin modificarse. Al abrir una base anterior, ArchaeoHub:

1. comprueba su integridad SQLite y sus claves foráneas;
2. guarda una instantánea con `VACUUM INTO` en
   `migrations/project-v<versión>-<fecha UTC>.sqlite` y verifica esa copia;
3. aplica los pasos pendientes en una sola transacción, actualiza
   `schemaVersion` en la ficha y registra en el historial la migración, con
   responsable `ArchaeoHub` y el nombre de la copia previa;
4. vuelve a comprobar la integridad.

Si un paso falla, la transacción se revierte y la base conserva su versión.
Los proyectos nuevos se crean directamente con la versión vigente, sin copia previa.
Los pasos publicados no se modifican; cada cambio de esquema añade uno nuevo al
final de `migrations()` en `ProjectStore.cpp`.

**Límite:** una versión anterior de ArchaeoHub (por ejemplo, 0.7.1) rechaza una
base ya migrada, sin modificarla. Para volver a esa versión, abra la copia de
`migrations/` en una carpeta de proyecto nueva. La copia no se incluye en los
respaldos del proyecto.

Los proyectos del Hub anterior requieren importación explícita.

## Pruebas sintéticas

`tests/project_store_tests.cpp` cubre reapertura, ceros/nulos, jerarquía, auditoría,
revisión obsoleta, filas erróneas/duplicadas/reintentos, adjuntos, relocalización,
respaldo/restauración, alteración del respaldo, bloqueo de apertura concurrente,
importación en una sola transacción con reversión por fila, resumen por estados,
migración de la versión 1 con copia previa verificada y rechazo de versiones futuras.
El coordinador registra la compilación y ejecución reales en el informe final.
