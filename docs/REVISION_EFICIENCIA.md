# Revisión de eficiencia y fiabilidad del Espacio arqueológico

Revisión posterior a las fuentes 0.7.1 (1 de diciembre de 2026). Se concentró en la
primera prioridad del proyecto: datos, guardado, recuperación y funciones
esenciales del Espacio arqueológico integrado en el Hub.

## Qué cambió

| Problema comprobado | Cambio | Archivo |
|---|---|---|
| Cada avance de un lote (dos avisos por elemento) recargaba y decodificaba **todos** los registros y reconstruía la lista en QML, con pérdida de selección y desplazamiento | Señales separadas `projectChanged`, `recordsChanged` y `tasksChanged`; el avance de tareas se agrupa cada 150 ms y sólo actualiza la lista de tareas; sólo se notifica lo que cambió | `ui/archaeology/ArchaeologyController.*` |
| La página QML convertía la lista de registros a JavaScript en cada uno de sus nueve accesos | Una propiedad `recordRows` convierte una vez por cambio; los contadores de avance se calculan en una pasada | `ui/pages/ArchaeologyPage.qml` |
| La importación abría y sincronizaba en disco una transacción por fila y podía quedar a medias si se interrumpía | Una transacción para toda la tabla con un `SAVEPOINT` por fila; las filas rechazadas se revierten solas | `core/archaeology/ProjectStore.cpp` |
| `summary()` copiaba la lista de cada estado por cada registro (coste cuadrático) | Agrupación lineal | `core/archaeology/ProjectStore.cpp` |
| El historial de un registro y sus hijos se consultaban recorriendo tablas completas | Esquema 2 con índices `history_record`, `records_parent` y `record_links_target` | `core/archaeology/ProjectStore.cpp` |
| No había mecanismo de migraciones: cualquier diferencia de versión impedía abrir el proyecto | Migraciones versionadas con instantánea previa verificada, transacción única, entrada de auditoría y rechazo explícito de versiones futuras | `core/archaeology/ProjectStore.cpp`, `Contracts.h` |
| Las pruebas del controlador y del SIG no se ejecutaban en CI | Nuevo job `archaeology-app` en Ubuntu | `.github/workflows/ci.yml` |
| README indicaba «versión de desarrollo 0.6.2» | Corregido | `README.md` |

El procedimiento de migración y sus límites se documentan en
[ARCHAEOLOGY_DATA.md](ARCHAEOLOGY_DATA.md#versiones-del-esquema-y-migraciones).

## Qué se comprobó

Entorno: contenedor Linux x86-64 (Ubuntu 24.04, GCC 13, Python 3.13). **Qt 6.4.2**
del sistema, porque los servidores de Qt no eran accesibles desde ese entorno; para
compilar se rebajó temporalmente la versión mínima de Qt en una copia local, sin
cambiar el `CMakeLists.txt` publicado. `services/Settings.cpp` requiere Qt 6.5 o
posterior, por lo que el ejecutable `ArchaeoHub` completo **no** se compiló.

- 130 pruebas Python: correctas (1 omitida por motor opcional).
- Suites C++ `archaeology.*` (almacén, medios, tareas, aceptación, importación,
  controlador y SIG) y `coordinates.text`: correctas antes y después de los cambios.
- Pruebas nuevas:
  - importación con una fila inválida entre dos válidas;
  - resumen por estados;
  - migración de la versión 1 con copia previa;
  - rechazo de una versión futura sin crear copias;
  - lote de 120 huellas sin ninguna recarga de registros.
- Migración real: un proyecto creado con el código **original** de 0.7.1 se abrió
  con el código nuevo. Conservó sus dos registros, creó los índices y la copia
  `migrations/project-v1-….sqlite` y registró la migración en el historial. El
  código 0.7.1 rechazó después la base migrada sin modificarla.
- `ArchaeologyPage.qml` cargada en Qt 6.4 sin pantalla con un controlador real:
  - las propiedades nuevas se evaluaron;
  - un lote de 60 elementos terminó sin recargar registros;
  - la lista se actualizó al guardar un registro.

  Los avisos restantes proceden del arnés de prueba, que no registra `hub`,
  `preferences` ni el proveedor de iconos.

Medición sintética (8.000 contextos bajo un pozo, base en sistema de archivos
en memoria; en disco real la ganancia de la importación debería ser mayor porque
desaparece una sincronización por fila):

| Operación | 0.7.1 | Ahora |
|---|---|---|
| Importar 8.000 filas | 5.629 ms | 1.429 ms |
| Reimportar 8.000 filas con «Actualizar» | 5.961 ms | 2.101 ms |
| `summary()` | 1.088 ms | 92 ms |
| 50 consultas de historial de un registro | 181 ms | 2 ms |

## Quinta etapa: avisos de sangría engañosa del compilador

La primera revisión compiló con `-Wall -Wextra` sólo el Core (`WORKBENCH_BUILD_APP=OFF`),
porque `services/Settings.cpp` requiere Qt 6.5 (`QStyleHints::colorScheme`,
`colorSchemeChanged`) y aquí sólo había Qt 6.4 del sistema. Esta etapa compiló
con `-Wall -Wextra` y `WORKBENCH_BUILD_APP=ON` todo lo que no depende de
`Settings.cpp` (`ArchaeoWorkspace`, `CoordinateWorker` y las suites de prueba,
incluidas `archaeology.controller` y `archaeology.gis`, que antes nunca se
habían compilado con avisos), usando `make -k` para no detenerse en el primer
aviso.

Aparecieron 20 avisos `-Wmisleading-indentation` en `TaskService.cpp`,
`ProjectStore.cpp`, `WorkspaceWindow.cpp`, `CoordinateText.cpp` y `worker.cpp`
(coordenadas). Se examinó cada uno por separado: todos siguen el mismo patrón
de este código, muy compacto —`if(condición) return/throw/continue; siguiente;`
con varias instrucciones por línea—, donde la instrucción que sigue a la
guarda **no** pertenece a su cuerpo y nunca perteneció. Se confirmó con un caso
mínimo reproducido aparte (`if (a) return; b();` en un bloque anidado) que GCC
avisa igual aunque el comportamiento sea correcto, y que envolver sólo la
instrucción de la guarda en llaves —cambio semánticamente nulo en C++— lo
silencia sin alterar nada más. Se aplicó esa envoltura mínima en los 20 sitios
(más uno nuevo que apareció al corregir el primero, en el `if/else if/else`
de despacho de `worker.cpp`), sin reformatear el resto de cada archivo.

**Verificación.** Las suites `archaeology.*`, `coordinates.text` y las 130
pruebas Python siguen en verde tras el cambio. Además, como estas líneas
tocan el binario `CoordinateWorker`, se montó un motor PROJ real (la
`libproj.so` del sistema con su `proj.db`, vía `--engine-dir`) y se probaron
sus cuatro rutas por stdin/stdout: `search` (EPSG:4326), `describe`
(EPSG:4326↔EPSG:5367), un `op` inválido (rechazado con `input.request`) y
`convert` de un punto real, que transformó -84.1°,9.95° (WGS84) a
489035,45 E / 1.100.216,02 N en CRTM05 (EPSG:5367) — exactamente el par que
corresponde a esa coordenada en la proyección oficial de Costa Rica.

Compilación completa con avisos: `ArchaeoHub` en sí (y `workbench_tests`, los
contratos del Core) siguen sin poder compilarse aquí por la limitación de Qt
6.5 de `Settings.cpp`, no por el contenido de este cambio.

## Cuarta etapa: una sola consulta para la lista de tareas

`TaskService::tasks()` consultaba primero los identificadores y luego, por cada
tarea, su fila y sus recuentos por separado: `1 + 2N` consultas SQLite. Ahora
una única consulta con `LEFT JOIN items ... GROUP BY j.id` resuelve la lista
completa. `task()` (la búsqueda de una sola tarea) usa la misma consulta con
`WHERE j.id=?`, y ambas comparten la función que construye el mapa de
resultado, para que sus claves no puedan divergir.

**Equivalencia.** Se montó una base `tasks.sqlite` real con tareas en cola,
manual en ejecución, completada, parcial (con una fila fallida) y cancelada, y
se comparó la consulta antigua con la nueva sobre esa misma base, clave por
clave y tipo por tipo (`QVariant::typeName()`), sin ignorar nada salvo las
marcas de tiempo. Las cinco tareas coincidieron exactamente.

**Medición** (tareas ya resueltas, 20 elementos cada una, sólo la consulta):

| Tareas | Consulta antigua (1+2N) | Consulta nueva |
|---|---|---|
| 200 | 38 ms | 4 ms |
| 1.000 | 1.187 ms | 20 ms |

Las suites `archaeology.task_service` y `archaeology.controller` siguen en
verde, incluida la prueba que comprueba que el avance de un lote no dispara
`recordsChanged`.

## Tercera etapa: pérdida de transacción durante la importación

El informe de la segunda etapa dejaba sin verificar un riesgo señalado por una
revisión externa: si SQLite revertía por su cuenta toda la transacción de
`importRows` (disco lleno, error de E/S o falta de memoria), el destructor de
`Transaction` ejecutaba `ROLLBACK TO <savepoint>` ignorando si tenía éxito. Con
el savepoint ya inexistente, esa llamada fallaba en silencio; la fila siguiente
abría un `SAVEPOINT` que SQLite trata como una transacción nueva (al no haber
ninguna abierta), y su `RELEASE` la confirmaba por sí sola, sin que el `COMMIT`
final lo supiera.

**Reproducción.** Se confirmó con dos métodos:

1. Un `tmpfs` de 2 MiB montado en el contenedor (se requiere `root`, disponible
   aquí). Con el código de la segunda etapa, 4 de 4 intentos dejaron entre 69 y
   71 registros de contexto escritos en disco a pesar de que `importRows()`
   lanzaba una excepción, que el controlador trata como «no se guardó nada».
2. Un disparador SQLite `AFTER INSERT ... RAISE(ROLLBACK, …)`, que fuerza el
   mismo mecanismo de forma determinista sin depender del sistema de archivos:
   se comprobó aparte que `RAISE(ROLLBACK, …)` revierte la transacción completa,
   no sólo el `SAVEPOINT` activo. Esto permitió escribir una prueba permanente
   de CI (`engineRollbackDuringImportRefusesFurtherWritesUntilReopened`), que
   falla contra el código de la segunda etapa (deja 1 registro a medias) y pasa
   contra el corregido.

**Corrección** (`core/archaeology/ProjectStore.cpp`): `Transaction` ahora
comprueba si `ROLLBACK TO` (o `ROLLBACK` en el nivel más externo) tiene éxito.
Si falla, marca la instancia de `ProjectStore` como «transacción perdida»; toda
construcción de `Transaction` posterior se niega de inmediato con un mensaje
claro, y `importRows` detiene el bucle en la fila donde se detecta la pérdida
en lugar de seguir rechazando filas una por una. La instancia sólo vuelve a
aceptar escrituras si se reabre el proyecto (una `ProjectStore` nueva), momento
en el que `PRAGMA quick_check` revisa otra vez la base.

Documentado en
[ARCHAEOLOGY_DATA.md](ARCHAEOLOGY_DATA.md#importación).

## Segunda etapa: carga paginada de registros

La página del Hub recibía la lista completa de registros. Cada cambio la
convertía a JavaScript y la recorría en filtros, contadores, mapa y selectores
(con 50.000 registros, solo leerla desde SQLite tardaba 1.073 ms).

| Cambio | Archivo |
|---|---|
| `recordPage`, `recordCounts`, `recordReferences` y `mapPoints` resuelven filtro, página, recuentos, medios y mapa en SQL | `core/archaeology/ProjectStore.*` |
| El controlador mantiene una página de 200 registros con `setRecordFilter`, `loadRecordPage`, `recordById` y `parentOptions`; conserva la página al reabrir el mismo proyecto tras adjuntar, respaldar o importar | `ui/archaeology/ArchaeologyController.*` |
| La página QML tiene un paginador («1–200 de 451 registros», **Anterior**, **Siguiente**). La búsqueda espera 250 ms antes de consultar y los selectores de padre del editor y de la importación incluyen un campo de búsqueda | `ui/pages/ArchaeologyPage.qml` |

Medición sintética (100 pozos y 50.000 contextos, base en memoria):

| Operación | Tiempo |
|---|---|
| `records()` completo (método anterior) | 1.073 ms |
| Primera página de 200 | 21 ms |
| Última página | 129 ms |
| Filtro por avance | 156 ms |
| Búsqueda de texto | 151 ms |
| Recuentos | 157 ms |
| Pozos para el mapa / medios | < 1 ms |

Comprobación:

- Pruebas nuevas del almacén:
  - filtros y página;
  - comodines buscados literalmente;
  - recuentos, referencias y puntos.
- Pruebas nuevas del controlador:
  - páginas y límites;
  - página conservada tras guardar;
  - filtros y ficha fuera de página;
  - selector de padre.
- La página QML real se cargó en Qt 6.4 sin pantalla con 451 registros:
  - el paginador avanza hasta 401–451 y desactiva los botones en los extremos;
  - la búsqueda «piso» se aplica tras la espera (45 resultados);
  - una selección fuera de la página se muestra;
  - el editor conserva el padre actual entre 202 opciones y lo mantiene al
    filtrar a 51;
  - no hubo avisos QML atribuibles a la página.

## Sexta etapa: confirmación real en GitHub Actions, incluido Windows

Las cinco etapas anteriores se verificaron en este contenedor Linux, con Qt 6.4
rebajado localmente sólo para poder compilar. Con acceso de escritura al
repositorio, se publicó la rama `revision-eficiencia` y se dejó correr el CI
real de GitHub Actions dos veces (commits `abf6f75` y `538b11f`).

**`core` (ya existía, sin cambios de este trabajo):** `ubuntu-24.04` y
`windows-2022` con MSVC y Qt 6.8.3 real pasaron sus 7 pruebas
(`workbench.contracts`, `coordinates.text` y los cinco contratos
`archaeology.*` del almacén y las tareas) — exactamente donde viven la
transacción perdida, las migraciones y el `LEFT JOIN` de tareas de las etapas
3 y 4. `macos-14` falló por un problema de infraestructura del runner
("configuración no soportada"), ajeno a este código y presente también en la
rama `v0.7.1` sin tocar.

**`archaeology-app`** (el job de esta revisión) se extendió a
`[ubuntu-24.04, windows-2022]`. `WorkbenchArchaeologyGis` sólo necesita la
cabecera `proj.h` en tiempo de compilación —PROJ se carga en tiempo de
ejecución con `QLibrary`, igual que hace `CoordinateWorker`—, así que en
Windows bastó con que el `vcpkg` ya instalado en el runner instalara el
paquete `proj` (3,3 min, con su cadena de dependencias: curl, libjpeg-turbo,
liblzma, nlohmann-json, sqlite3, tiff) para obtener esa cabecera; no hizo
falta enlazar la librería ni preparar un motor. Se agregaron además
`ArchaeoWorkspace` y `CoordinateWorker` a los objetivos, para compilar también
`WorkspaceWindow.cpp` y `worker.cpp` (los de la etapa 5) en ambas plataformas.

Resultado en `windows-2022`, MSVC 19.44, Qt 6.8.3 real: **14/14** pruebas
`archaeology.*` entre los dos jobs, incluidas `archaeology.controller` y
`archaeology.gis` —las únicas que antes sólo se habían corrido con Qt 6.4
local—, y compilación limpia de `ArchaeoWorkspace`/`CoordinateWorker`. El
fallo preexistente de `source-python` (un test de `pdf_workbench_tests.py`
que no omite su prueba cuando falta `pypdfium2`) ya estaba en la rama
`v0.7.1` sin tocar y no pertenece a este trabajo.

Con esto, cada archivo modificado en esta revisión —`ProjectStore.cpp`,
`TaskService.cpp`, `ArchaeologyController.cpp`, `ArchaeologyPage.qml`,
`WorkspaceWindow.cpp`, `worker.cpp`, `CoordinateText.cpp`— quedó compilado y
probado en Windows real, no sólo en este contenedor Linux.

## Séptima etapa: compilación real del Hub completo en Windows

Las etapas anteriores dejaron sin hacer, por falta de Qt 6.8 y del SDK de
transcripción en este entorno, compilar `ArchaeoHub.exe` (el Hub completo,
no sólo `ArchaeoWorkspace`) y correr `tools/verify_integrated_archaeology.py`
contra el ejecutable real. El usuario lo hizo con una compilación real en
Windows (Qt 6.8.3, MSVC 19.51.36260.0, `WORKBENCH_BUILD_APP=ON`, SDK de
transcripción y PROJ reales, `WORKBENCH_BUILD_INTEGRATION_TESTS=ON`) y
reportó el resultado:

- Compilación: exit 0. CTest: 10/10 suites, 0 fallos.
- `verify_integrated_archaeology.py` contra el `.exe` real: 6/6 escenarios,
  cero avisos QML.
- 5 avisos del compilador (`C4458`, variable `data` que oculta un miembro de
  clase) en `WorkspaceWindow.cpp`, líneas 193, 315, 345, 881 y 895. Se
  confirmó contra el código fuente original (`a00303a`) que las cinco ya
  existen ahí, palabra por palabra: preexistentes, ajenas a esta revisión.
- Una primera ejecución con las tres ramas de esta revisión en simultáneo
  tuvo fallos por contención de recursos de la máquina (incluido un
  `archaeology.controller` que superó un límite de 15 s, necesitando ~21,7 s
  según QTest); la repetición secuencial dio 10/10 en cada rama.

## Octava etapa: CI sin macOS

`core (macos-14)` falló de forma consistente desde antes de esta revisión por
un problema de infraestructura del runner ("configuración no soportada"), sin
relación con el código. Nadie en el equipo tiene un Mac para diagnosticarlo
ni para validar manualmente ese resultado, así que se quitó `macos-14` de la
matriz de `core` en `.github/workflows/ci.yml` en vez de dejar un job rojo
permanente sin nadie que pueda corregirlo. macOS sigue siendo un objetivo de
portabilidad del producto (sin validación completa, como ya aclaraba el
README); lo que cambia es que deja de tener un job de CI que nunca pasa.

## Qué sigue pendiente

- Los filtros por avance o revisión y la búsqueda recorren el JSON de todos los
  registros (unos 150 ms con 50.000). Si hiciera falta, una migración futura
  podría añadir columnas generadas e índices para esos campos.
- La búsqueda no ignora mayúsculas en letras con tilde (limitación de `LIKE`
  en SQLite).
- La lista de casillas «Archivos de entrada» de una captura muestra todos los
  medios del proyecto; con miles de medios necesitaría su propia búsqueda.
