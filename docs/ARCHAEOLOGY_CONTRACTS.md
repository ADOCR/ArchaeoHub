# Contratos del espacio arqueológico (0.7.0)

Contrato compartido antes de delegar la implementación. El Hub QML y sus motores
existentes se conservan. Un espacio adicional Qt Widgets utiliza servicios C++20
y proyectos portables elegidos por el usuario. No se convierten automáticamente
inventarios anteriores ni se modifican sus archivos.

## Identidad, relaciones y validación

Namespace `workbench::archaeology`. `ProjectStore.h` es la API común. Las funciones
que no pueden completarse lanzan `std::exception` con mensaje comprensible en español.
`ProjectStore` sólo se utiliza desde su hilo propietario. El procesador utiliza
su propia conexión SQLite y base `tasks.sqlite` en el mismo proyecto.

Cada proyecto contiene `project.sqlite`, `attachments/` y, si hay trabajos,
`tasks.sqlite`. IDs internos UUID en texto, `originalId` siempre texto (incluye
ceros iniciales). `kind`: pit, context, observation, material, sample, medium,
transcript, capture, deliverable. Campos comunes de un registro QVariantMap:
`id`, `kind`, `originalId`, `parentId`, `title`, `workState`, `reviewState`,
`data` (QVariantMap), `links` (QStringList de UUID del mismo proyecto).
Se devuelven también fechas/responsables y `revision` cuando corresponda.
Pit cuelga del proyecto (parentId vacío); context de pit; observation/material/sample
de pit o context; los demás pueden vincularse al proyecto o a un registro.
Las claves foráneas, los estados y los límites de profundidad se validan al escribir.
No se borran registros mediante esta API. Cambiar un dato requiere actor y motivo.
Las actualizaciones incluyen la revisión leída para detectar ediciones obsoletas.

Datos ausentes: QVariant nulo/clave ausente; cero: valor numérico 0;
incertidumbre: `data.uncertainty` y `reviewState=flagged`.
Profundidades: `data.depthTop`, `data.depthBottom`, `data.depthUnit` (cm o m).
Coordenadas originales: `data.longitude`, `data.latitude`, `data.sourceCrs`;
alturas separadas en `data.height`, `data.heightReference`.
Propuestas automáticas se guardan como tales en data (`origin=automatic`,
`proposal`, `source`) y no se validan automáticamente. Validación humana exige actor.
Fechas almacenadas UTC ISO 8601; presentación en `project.timeZone`, inicialmente
America/Costa_Rica. `project.demo` identifica datos de demostración.

## Contratos de módulos independientes

`GisService` (modules/archaeology/GisService.h): `static QVariantMap transform(double
longitude, double latitude)` devuelve easting, northing, operation, accuracy,
sourceCrs, targetCrs; `static void exportRecords(const QVariantList &, const QString
&path, const QString &format)` acepta csv, geojson, gpkg; `static QVariantList
readLayer(const QString &path)` devuelve geometrías de puntos locales. Cada registro
exportado conserva originalId y extrae coordenadas de data. PROJ y GDAL se descubren
al usarse, sin activar red. Si faltan, informa la dependencia; no simula resultados.

`MediaService` (modules/archaeology/MediaService.h), construido con `ProjectStore &`:
`QString saveTranscript(const QVariantMap &, const QString &actor, const QString &reason)`;
`QString saveCapture(const QVariantMap &, const QString &actor, const QString &reason)`;
`QVariantMap inspectFile(const QString &path)`; `QVariantMap runLocalTool(const
QString &program, const QStringList &arguments, const QString &workingDirectory)`.
Los dos primeros reciben el registro común; fragmentos incluyen `data.mediumId`,
`data.page`, `data.startSeconds`, `data.endSeconds`, `data.text`, `data.uncertainty`.
Capturas registran método, escala/unidad, software, parámetros, etapas y QA en data.
La ejecución externa es explícita, sin shell y separada del guardado; no ejecutarla
en el hilo gráfico. El editor manual funciona sin motores adicionales.

`TaskService` (services/archaeology/TaskService.h), QObject construido con directory
y QObject parent: `QString enqueue(const QString &name,const QVariantList &items,
const QString &operation,const QVariantMap &options={})`; `QVariantList tasks() const`;
`QVariantList items(const QString &taskId) const`; `void start(const QString &id)`;
`void cancel(const QString &id)`; `void retryFailed(const QString &id)`;
`void recover(const QString &id)`; señal `changed()`. Operaciones inicialmente hash
y copy, items mapas con path y opcional destination. Un solo trabajador, progreso
por elementos terminados, checkpoint transaccional por elemento. Metadatos options:
priority, responsible, dueDate, dependencies (IDs). No simular reconstrucciones.

`ImportService` (modules/archaeology/ImportService.h): `static QVariantMap preview(const
QString &path)` retorna columns y rows (listas de mapas, valores originales texto
en CSV); `static QVariantList mapRows(const QVariantList &, const QVariantMap &mapping,
const QString &kind,const QString &parentId={})`. Mapping: campo destino a columna
fuente; campos desconocidos van en data; commit sólo en ProjectStore.importRows con
conflictPolicy reject/skip/update. Informe accepted/rejected/pending con número de
fila, motivo y registro. Update exige una decisión explícita; reintentos idempotentes.

## Propiedad de archivos y coordinación

Coordinador: contratos, CMake, integración con Hub, ImportService, scripts de
compilación y manifiesto final. Datos: ProjectStore.cpp y pruebas project_store_tests.cpp.
SIG: GisService.h/.cpp y gis_service_tests.cpp, docs/ARCHAEOLOGY_GIS.md.
Medios: MediaService.h/.cpp, media_service_tests.cpp, docs/ARCHAEOLOGY_MEDIA.md.
Tareas: TaskService.h/.cpp, task_service_tests.cpp, docs/ARCHAEOLOGY_TASKS.md.
Interfaz: ui/archaeology/*, app/archaeology_main.cpp, docs/GUIA_ARQUEOLOGICA.md;
packaging/windows/archaeohub.iss, tools/build_inno.ps1.
Revisión independiente: docs/ARCHAEOLOGY_REVIEW.md y pruebas adicionales separadas.
No modificar archivos de otros responsables sin coordinar. Integración y compilación
finales en el coordinador. Toda prueba usa un directorio temporal sintético y Qt
offscreen; no abrir apps, instalar, desinstalar ni alterar la sesión de juego.
