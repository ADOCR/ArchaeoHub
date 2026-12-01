# Revisión independiente del espacio arqueológico 0.7.0

Fecha: 10 de noviembre de 2026. Esta revisión distingue inspección del código,
pruebas automatizadas, prueba visual e instalación. Una categoría no sustituye
las demás. Los datos utilizados por las pruebas nuevas son sintéticos y se crean
en directorios temporales.

## Configuración de trabajo observada

Se acordó el contrato `docs/ARCHAEOLOGY_CONTRACTS.md` antes de repartir archivos.
El coordinador integra arquitectura, importación, CMake, compilación y entrega.
Hay responsables separados para persistencia, SIG, medios, tareas e interfaz y
distribución, además de esta revisión independiente. Los subagentes utilizan el
modelo heredado sin selección explícita de otro modelo. El identificador exacto
del modelo no está expuesto en los archivos de compilación ni se deduce de ellos.

El Hub QML existente se conserva y el incremento añade un espacio Qt Widgets.
Son dos puntos de entrada de la misma distribución; los datos anteriores no se
convierten automáticamente al esquema de proyectos nuevo.

## Pruebas independientes añadidas

`tests/archaeology_acceptance_tests.cpp` comprueba desde la API pública:

1. Crear un pozo con identificador `0007`, contexto `00`, material `0000`, muestra
   y observación; cerrar y reabrir el proyecto conserva relaciones e identificadores.
2. Distinguir cantidad cero, peso nulo y medición ausente después de persistir.
3. Rechazar relaciones y enlaces a registros pertenecientes a otro proyecto.
4. Rechazar una edición con revisión obsoleta sin sobrescribir la corrección vigente.
5. Respaldar y restaurar evidencia administrada aunque el archivo fuente ya no esté.
6. Rechazar un respaldo cuyo archivo SQLite se modificó después del sellado.
7. Rechazar validación directa de una propuesta automática sin revisión humana;
   aceptar después el texto revisado manteniendo la propuesta original.

El primer caso reúne la persistencia y la distinción entre cero, nulo y ausente.
La suite tiene seis casos. Pasó en el primer recorrido de CTest con datos
sintéticos y sin mostrar ventanas.

## Compilación y primer recorrido

La compilación Release produjo `ArchaeoHub.exe` y `ArchaeoWorkspace.exe` para
Windows 11 x64 con Qt 6.9.3. El primer recorrido de CTest pasó cuatro de ocho
suites, incluidas las de aceptación independiente, medios, contratos existentes
y texto de coordenadas. El conjunto excluyó `modules.native_controllers`.

El diagnóstico de persistencia confirmó diez verificaciones de la suite,
incluidas su preparación y limpieza, y detectó un fallo al omitir duplicados de
raíz. El diagnóstico GIS confirmó la transformación local PROJ y el control de
magnitud del meridiano. La lectura posterior de GeoPackage quedó bloqueada por la
carga de GDAL en ese entorno de prueba. El diagnóstico aislado de tareas pasó
sus seis casos, tras un fallo intermitente en CTest. La prueba de importación
también requirió revisar la declaración de CRS de sus datos sintéticos.

Tras las correcciones, CTest aprobó las ocho suites de contratos, coordenadas,
persistencia, medios, tareas, aceptación independiente, importación y SIG. La
suite de controladores nativos se registra aparte cuando concluya su ejecución.

## Verificación final de integración

El coordinador comprobó el paquete desplegado con `PATH` limitado a Windows.
La prueba oculta de `ArchaeoWorkspace.exe` abrió un proyecto sintético, leyó
un XLSX, ejecutó PROJ, escribió y releyó GeoPackage y comprobó el botón
«Guardar». El diagnóstico de `ArchaeoHub.exe` registró cinco herramientas.
La suite SIG anterior a la corrección final de carga de DLL tuvo nueve
verificaciones aprobadas y cero omitidas. En la suite de controladores
nativos, 12 verificaciones pasaron y dos fallaron. La inicialización del
transcriptor excedió el plazo de la prueba y el resumen documental no
recibió modelos desde el servidor local de prueba. Los resultados y los
límites de instalación figuran en [el informe de entrega](ENTREGA_0.7.0.md).

## Criterios de aceptación y alcance

El estado se basa en los resultados de esta compilación y en la inspección de
código. Los ensayos de instalación y los de uso de aplicaciones externas se
indican por separado.

| Requisito | Evidencia que se exige | Estado observado |
|---|---|---|
| Proyecto portable fuera de instalación | Creación, reapertura y consulta de cadena arqueológica | Comprobado desde la API pública en datos sintéticos |
| Identificadores y datos inciertos | `0007`, cero, nulo, ausente y revisión de origen | Comprobados en persistencia. Revisión visual pendiente |
| Auditoría y correcciones | Historial y control de revisiones | Comprobados, incluida la revisión obsoleta |
| CSV/XLSX con conflictos | Filas válidas, erróneas, duplicadas y reintento | CSV, persistencia y reintento aprobados en CTest. Cinco pruebas de hojas de cálculo pasaron y se reconstruyó el lector |
| Coordenadas 4326 a 5367 | Ejes, ámbito, operación, precisión y puntos independientes | PROJ local y control analítico de magnitud comprobados. Quedan pendientes puntos geodésicos independientes |
| GeoJSON/GeoPackage reales | Exportar, reabrir, verificar CRS y atributos | CSV, GeoJSON y GeoPackage aprobados en la suite SIG. El paquete también escribió y releyó GeoPackage |
| Diario y medios | Original, fragmento, intervalo/página y revisión humana | Suite de medios y validación humana aprobadas. OCR, voz y uso visual pendientes |
| Fotogrametría y RTI | Gestión de captura distinta de ejecución real | Registro de captura comprobado en la suite de medios. Reconstrucción real pendiente |
| Tareas en segundo plano | Cancelación, parciales y recuperación tras reinicio | Seis casos aprobados en el diagnóstico aislado y suite corregida aprobada en CTest. La interrupción se simula a partir de un checkpoint |
| Copia de seguridad y restauración | Datos y adjuntos, integridad, no sobrescritura | Comprobado con adjuntos sintéticos, bloqueo de tareas y rechazo de una copia alterada |
| Funciones principales sin conexión | Perfil aislado, runtimes locales, sin credenciales | Flujos de datos y medios manuales comprobados localmente. El paquete ejecutó XLSX, PROJ y GDAL con sus componentes locales |
| Accesibilidad, idioma y escalado | Teclado, diferentes tamaños, escalados reales y diálogos en español | Textos propios y atajos inspeccionados. La compilación integra una traducción de respaldo para controles comunes de Qt. Prueba visual pendiente |
| Release Windows x64 | Compilar el código final y resolver DLL locales | Compilación Release ejecutada y diagnósticos aprobados en ambos ejecutables desplegados |
| Instalador Inno Setup | Compilación, instalación y apertura | Receta preparada. No se encontró ISCC y la descarga oficial falló por DNS. El compilador NSIS disponible tampoco se inició en este entorno, con WinError 623. No se generó un instalador de 0.7.0 |
| Windows sin herramientas de desarrollo | Entorno independiente sin SDK/Qt/Python de desarrollo | Pendiente; no equivalente a este equipo |
| Actualización y desinstalación | Instalación de versiones y conservación de proyectos | Pendiente; no ejecutar durante la sesión de juego |
| ArcGIS Pro, QGIS y QField | Apertura y uso en cada aplicación/versiones concretas | Pendiente; lectura GDAL no equivale a estas pruebas |

## Límites científicos que deben seguir visibles

Una comparación con pyproj comparte PROJ y no constituye un motor matemático
independiente. Un control de proyección en el meridiano central tampoco verifica
por sí solo la transformación del datum WGS84 a CR05. El control publicado del
método Transverse Mercator británico que ya existe en el repositorio comprueba
otro sistema; no sustituye puntos de referencia independientes de Costa Rica.
La precisión declarada de una operación no es la exactitud del levantamiento de
campo. La transformación horizontal no debe corregir ni reinterpretar alturas.

La revisión del código y las pruebas de esta sesión no acreditan una instalación
limpia ni compatibilidad de una versión de Windows diferente de la comprobada.
Tampoco acreditan reconstrucción fotogramétrica o RTI, OCR o reconocimiento de
voz real cuando sólo se registran entradas, propuestas y resultados manuales.

## Seguimiento

| Hallazgo de revisión | Cambio acordado con responsable | Verificación |
|---|---|---|
| El progreso incluía entradas canceladas sin procesar | Progreso por completadas/fallidas e indicador terminal separado | Suite de tareas aprobada tras la corrección |
| Completar tarea manual podía saltar dependencias | Exigir ejecución iniciada y dependencias satisfechas | Suite de tareas aprobada |
| Repetir hash con el mismo nombre/ruta reutilizaba un resultado anterior | Idempotencia sólo con clave de solicitud explícita | Suite de tareas aprobada |
| Persistencia permitía validar una propuesta automática sorteando el servicio de medios | Validación humana comprobada en ProjectStore | Casos independiente y de persistencia aprobados |
| Respaldo podía coexistir con trabajador que escribe archivos | Bloqueo coordinado `tasks.lock`. La interfaz cierra el servicio de tareas durante la copia | Prueba de bloqueo aprobada e integración inspeccionada |
| Capas locales podían usar reproyección aproximada por defecto | GDAL con ballpark desactivado y mejor operación local; resultado marcado para visualización | Pendiente de pruebas finales |
| Posiciones de exportación podían convertir booleanos a 0/1 | Rechazo explícito de valores lógicos como coordenadas | Pendiente de pruebas finales |
| Cambio de zona horaria no enviaba la revisión vigente del proyecto | Pasar la revisión al actualizar preferencias | Corregido en código. Prueba de persistencia aprobada |
| Asignación de importación de coordenadas no declaraba su CRS | Asignar o confirmar EPSG:4326 expresamente | Corregido en el formulario |
| Resultado estructurado de tarea se mostraba como cadena vacía | Representar el resultado estructurado en el detalle | Corregido en código |
| Copia sin carpeta elegida podía resolver el directorio actual | Exigir destino explícito antes de crear el lote | Corregido en el formulario |
| Adjuntar archivos, confirmar importación y leer capas seguían haciendo trabajo prolongado en GUI | Ejecutar las operaciones en segundo plano | Corregido en código. Prueba visual pendiente |
| Duplicados raíz podían pasar al guardado como registros nuevos | Normalizar los padres ausentes en la búsqueda SQL | Suite de persistencia aprobada en CTest |
| La actualización por importación podía perder campos no asignados | Conservar campos previos cuando la importación carece de esos datos | Suite de persistencia aprobada en CTest |
| Una corrección de coordenadas podía conservar una transformación derivada de la revisión anterior | Invalidar el resultado derivado al cambiar la posición original | Suite de persistencia aprobada en CTest |
| Una importación podía mantener el visto bueno de la versión anterior al cambiar los datos | Enviar la revisión a pendiente cuando cambien los datos de una ficha validada | Suite de persistencia aprobada en CTest |
| La validación de Inno rechazaba la base `proj.db` del runtime | Permitir exclusivamente la ruta relativa de este recurso geográfico | Corregido en la receta. Compilación de Inno pendiente |
| El runtime GDAL entraba en conflicto con DLL de la aplicación en Windows | Ejecutar las herramientas OGR con sus bibliotecas y un entorno de proceso separado | Cambio inspeccionado. Pendiente de prueba de la distribución |

Los hallazgos concretos se comunican al coordinador y al responsable del archivo
para corregirlos antes de repetir las pruebas afectadas. Este documento se
actualiza después de revisar los archivos finales y recibir la evidencia de
ejecución; no debe presentarse una casilla pendiente como aprobada.
