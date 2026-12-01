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

Las filas se guardan individualmente de forma transaccional. Una fila inválida no
revierte las aceptadas anteriormente. El informe devuelve accepted/rejected/pending,
contadores, número de fila, motivo y registro. Los errores de tipado de la vista
previa se transmiten mediante `importError` y se rechazan antes de escribir.

Las decisiones de conflicto son explícitas: reject rechaza duplicados; skip los
deja pendientes sin escritura; update actualiza el mismo UUID, combina los campos
de datos suministrados y registra el cambio. Los estados y los datos no asignados
se conservan. Si cambian la longitud, la latitud o el CRS original, la derivación
previa se retira del registro vigente y queda en el historial. La identidad única es tipo + padre +
identificador original. Un reintento no crea una segunda copia de ese registro.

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

La versión inicial del esquema es 1. Las versiones desconocidas o de otra aplicación
se rechazan antes de migrar; no hay todavía una migración de un esquema anterior del
espacio nuevo. Los proyectos del Hub anterior requieren importación explícita.

## Pruebas sintéticas

`tests/project_store_tests.cpp` cubre reapertura, ceros/nulos, jerarquía, auditoría,
revisión obsoleta, filas erróneas/duplicadas/reintentos, adjuntos, relocalización,
respaldo/restauración, alteración del respaldo y bloqueo de apertura concurrente.
El coordinador registra la compilación y ejecución reales en el informe final.
