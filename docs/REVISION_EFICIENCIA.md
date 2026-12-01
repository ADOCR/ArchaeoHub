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

## Qué sigue pendiente

- Compilar y ejecutar el Hub completo con Qt 6.8 en Windows x64 y repetir
  `tools/verify_integrated_archaeology.py`; aquí no fue posible.
- Confirmar el job de CI `archaeology-app` en GitHub Actions: no se ejecutó.
- `records()` decodifica el JSON de todos los registros en cada recarga; en
  proyectos de decenas de miles de registros convendría paginar o usar un modelo
  `QAbstractListModel` con carga incremental.
- `TaskService::tasks()` consulta los contadores de cada tarea por separado; una
  consulta agrupada reduciría el coste con muchas tareas.
- Si SQLite revierte por sí mismo toda la transacción durante una importación
  (disco lleno o error de E/S), las filas posteriores podrían confirmarse una a
  una antes de que falle el `COMMIT` final, que sí se informa. No se reprodujo.
- Varios archivos de servicios usan líneas muy densas y el compilador avisa de
  sangrías engañosas (`-Wmisleading-indentation`); conviene reformatearlos
  gradualmente, sin cambiar su comportamiento.
