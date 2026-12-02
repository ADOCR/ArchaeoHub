# Guía breve del espacio arqueológico

El acceso principal abre `ArchaeoHub.exe`, con la navegación y el diseño del Hub.
Entra en **Espacio arqueológico** para gestionar los proyectos. Si usas el ZIP
portable, extrae la carpeta completa antes de abrir el ejecutable. Conserva los módulos anteriores del Hub:
catálogo fotográfico, convertidor, transcripción, documentos, PDF e inventarios.
Los proyectos nuevos no convierten ni modifican automáticamente esos inventarios.

## Trabajo desde el Hub

1. Pulsa **Nuevo**, selecciona una carpeta de destino y escribe el nombre y el
   responsable. Para continuar un proyecto existente, pulsa **Abrir** y elige
   la carpeta que contiene `project.sqlite`.
2. **Registros** permite buscar por identificador o título y filtrar por tipo
   y avance. Los indicadores **Planificado**, **Ejecutado** y **Verificado**
   aplican el filtro de los registros que justifican su recuento. La lista
   muestra 200 registros por página; usa **Anterior** y **Siguiente** y consulta
   el rango y el total bajo la lista. La búsqueda se aplica al dejar de escribir
   y no distingue mayúsculas en letras sin tilde (por ejemplo, `piso` encuentra
   `Piso`, pero `ÁREA` no encuentra `área`). La exportación incluye todos los
   registros del tipo elegido, no sólo la página visible.
3. Pulsa **Registrar** o selecciona una fila y pulsa **Editar**. El formulario
   incluye el identificador original, título, relación con otro registro,
   estados de trabajo y revisión, responsable y motivo de la modificación.
   Introduce profundidades, unidad, cantidad, notas e incertidumbre en sus
   campos. Los atributos JSON quedan disponibles como opción avanzada.
4. **Adjuntar** incorpora un archivo administrado por el proyecto y lo relaciona
   con la fila seleccionada. **Historial** muestra los cambios del registro.
5. Para un fragmento de **Transcripción**, elige el medio original y completa
   la página o intervalo en segundos. Puedes abrir el archivo original;
   las imágenes compatibles se muestran en el formulario. Revisa el texto,
   indica pasajes ilegibles o inciertos y marca la revisión humana cuando
   corresponda. La transcripción manual funciona sin conexión.
6. Para una **Captura**, indica fotogrametría o RTI, selecciona los medios de
   entrada y registra software, escala y controles de calidad. Crea un
   **Entregable** vinculado y adjunta los resultados disponibles. Registrar una
   captura no ejecuta una reconstrucción.
7. **Importar** abre CSV o XLSX y muestra hasta 30 filas de vista previa.
   Selecciona tipo de registro, relación y columnas. El identificador original
   es obligatorio. Asigna coordenadas, profundidades, cantidades y notas si
   existen. La casilla WGS84 confirma explícitamente el sistema cuando no hay
   una columna de CRS. Elige rechazar, omitir o actualizar duplicados; actualizar
   requiere confirmación. Consulta el informe de filas aceptadas, rechazadas
   y pendientes antes de reintentar.
8. **Exportar** permite elegir CSV, GeoJSON o GeoPackage. La pestaña **Mapa**
   muestra un esquema local de pozos y capas de puntos. Seleccionar un pozo
   permite abrir su ficha. No incluye un mapa base en línea.
9. En **Tareas**, crea un trabajo manual o un lote de huellas SHA-256 o copias.
   Puedes seleccionar archivos o escribir una ruta absoluta de Windows por
   línea. Para copiar, elige una carpeta de destino. Completa responsable,
   prioridad, fecha límite ISO 8601 y dependencias según corresponda. Selecciona
   la tarea para iniciarla, solicitar cancelación, recuperar pendientes o
   reintentar fallidos. Los resultados se consultan por elemento.
10. **Más** reúne cambio de responsable, respaldos, restauración y ejecución
    manual de herramientas locales de línea de comandos. Los argumentos de
    una herramienta se escriben uno por línea, sin añadir comillas para agrupar
    espacios; su resultado se muestra al terminar. Debes disponer del programa
    y conocer sus parámetros. No configura automáticamente motores OCR,
    reconocimiento de voz, fotogrametría o RTI.

**Más → Abrir ficha avanzada en otra ventana** cierra el proyecto en el Hub y
lo abre en `ArchaeoWorkspace.exe`. Allí están las opciones detalladas descritas
a continuación, incluidos referencias externas, revisión de enlaces, zona
horaria y formularios especializados. Antes de volver a abrir el mismo proyecto
en el Hub, cierra la ficha avanzada. Los datos de ambos accesos usan el mismo
formato de proyecto.

## Opciones de la ficha avanzada

Las rutas de menús de los apartados siguientes corresponden a
`ArchaeoWorkspace.exe`.

## Crear y abrir un proyecto

1. Elige **Proyecto → Nuevo proyecto** (`Ctrl+N`). Escribe el nombre y responsable,
   selecciona dónde guardarlo e indica una carpeta nueva.
2. Guarda los proyectos fuera de la carpeta de instalación. El proyecto contiene
   `project.sqlite`, sus adjuntos administrados y, si hay tareas, `tasks.sqlite`.
3. Para continuar, elige **Proyecto → Abrir proyecto** (`Ctrl+O`) y selecciona
   la carpeta que contiene `project.sqlite`.
4. La zona horaria inicial es **America/Costa_Rica**. Se cambia en **Proyecto →
   Zona horaria**. Las fechas se almacenan en UTC y se muestran en la zona elegida.

Los proyectos de prueba indican **DATOS DE DEMOSTRACIÓN**. La aplicación no crea
registros de demostración dentro de los proyectos reales.

## Registrar pozos, niveles y hallazgos

En **Pozos y catálogo**, pulsa **Nuevo** y selecciona el tipo. También puedes
usar el menú **Registros** para abrir directamente un tipo de ficha.

- Un pozo pertenece al proyecto. Un nivel o contexto pertenece a un pozo.
- Observaciones, materiales y muestras se relacionan con un pozo o contexto.
- Medios, fragmentos de diario, conjuntos de captura y entregables pueden
  relacionarse con el registro correspondiente.

El **identificador original es texto**: `0007` conserva sus ceros. Cada registro
tiene además un identificador interno independiente. Deja un campo vacío cuando
no exista el dato; escribe `0` sólo si el valor conocido es cero. Anota la
incertidumbre en su campo y marca la revisión como **Observado** cuando proceda.

Escribe profundidades con su unidad. Las coordenadas de esta ficha se introducen
como **longitud y latitud WGS84 en grados decimales**. La altura y su referencia
se guardan separadas. Los números aceptan punto o coma decimal, sin separadores
de miles. Se comprueban campos y relaciones antes de guardar.

Los estados son independientes:

| Eje | Estados |
| --- | --- |
| Trabajo arqueológico | Planificado, Ejecutado, Verificado |
| Revisión del dato | Pendiente, Observado, Validado, Rechazado |
| Procesamiento | En cola, En ejecución, Completado, Parcialmente completado, Fallido, Cancelado |

Cada guardado exige responsable y motivo. La barra inferior confirma el guardado.
**Historial** conserva las versiones y procedencia del registro seleccionado.
Los datos adicionales se pueden consultar en el panel inferior y editar como
objeto JSON en la ficha avanzada; el uso normal no exige editar JSON.

`Ctrl+F` lleva a la búsqueda. Los filtros por tipo, trabajo y revisión se pueden
combinar. Doble clic abre una ficha. `Ctrl+S` abre la edición del registro
seleccionado; dentro de la ficha guarda el cambio. Los indicadores del **Resumen
del proyecto** se abren con doble clic o Intro y muestran los registros contados.
Cada indicador cuenta estados actuales excluyentes; «Ejecutado» no incluye a los
registros cuyo estado actual ya es «Verificado».

## Adjuntar y localizar archivos

Selecciona un registro y pulsa **Adjuntar**. Elige si copiar el archivo al
proyecto o conservar una referencia externa. La copia administrada forma parte
del respaldo. Una referencia externa depende de la ubicación del archivo y se
registra como tal en el respaldo; no se copia su contenido automáticamente.

En **Registros → Revisar medios y enlaces** puedes ver su disponibilidad y
**Localizar archivo** cuando haya cambiado de ubicación. La relocalización se
registra en el historial. Consulta el resultado de verificación de identidad antes
de sustituir un original por un archivo diferente.

## Diarios y transcripción

1. Adjunta el documento, imagen, audio o video original.
2. Crea un registro **Diarios / transcripciones** y selecciona el medio original.
3. Indica una página (desde 1) o el intervalo de inicio y fin en segundos.
4. Revisa el original y escribe/corrige el texto. Anota pasajes ilegibles e
   incertidumbres; vincula el fragmento al pozo o contexto mediante su padre.

La ficha muestra fotografías y archivos de texto locales junto a la transcripción.
PDF, documentos de Office, audio y video se abren, a solicitud, en su aplicación
local; no hay reproductor de audio/video incorporado en esta ficha. La propuesta
automática se mantiene en un campo separado de la transcripción humana.

La edición manual funciona sin conexión. Los motores OCR y reconocimiento de voz
del Hub conservan su configuración y requisitos. Para ejecutar una herramienta
compatible desde el espacio arqueológico, selecciona el fragmento y elige
**Registros → Ejecutar herramienta local**. Selecciona el ejecutable y escribe un
argumento por línea según su documentación. **Añadir rutas de medios vinculados**
inserta los archivos disponibles. La herramienta se ejecuta en la carpeta del
proyecto durante un máximo de 60 segundos. Para guardar un resultado como
transcripción propuesta, el ejecutable debe terminar correctamente y producir
texto UTF-8 en su salida estándar. **Guardar como propuesta** crea un fragmento
vinculado con las mismas referencias al original. Revisa esa propuesta y registra
tu texto humano en el campo separado antes de marcarla como validada.

## Coordenadas y mapa local

Selecciona un pozo y usa **Intercambio → Transformar pozo seleccionado a CRTM05**.
La operación usa PROJ de **EPSG:4326 → EPSG:5367**, muestra este/norte en metros,
nombre y descripción de la operación, versión de recursos y precisión declarada
cuando existe. Guardar conserva el original y añade la transformación al historial.
No transforma alturas. Consulta las advertencias del ámbito de uso y el informe
de pruebas; la cantidad de decimales no expresa precisión del levantamiento.

**Mapa local** muestra los pozos con coordenadas WGS84 utilizables y permite cargar
una capa local de puntos con CRS definido. Rueda para zoom, arrastrar para
desplazar, doble clic en un pozo para abrir su ficha. Se aplican los filtros de
trabajo y revisión elegidos en el catálogo. Los ejes están en grados: es un plano
de localización y no una herramienta de medición de distancias o superficies.
No descarga mapas base. Las capas con otras geometrías requieren una herramienta
SIG para su visualización completa.

## Importar y exportar

**Importar** acepta CSV y XLSX. Se lee la tabla en segundo plano. La vista previa
muestra hasta 100 filas, el total leído y la asignación de columnas. Selecciona
tipo y contexto, asigna el identificador original y las variables necesarias.
Decide explícitamente si los duplicados se rechazan, se omiten o se actualizan.
La actualización exige confirmación y deja historial.

El informe diferencia aceptadas, rechazadas y pendientes con motivos por fila;
puedes guardarlo como JSON. El identificador original y la política elegida
permiten reconocer reintentos. Revisa las filas rechazadas antes de reimportar.
Consulta las limitaciones del lector XLSX y la representación de identificadores:
una celda numérica que ya perdió sus ceros no puede recuperarse por inferencia.

**Exportar** (`Ctrl+E`) toma los registros visibles del catálogo y genera CSV
UTF-8, GeoJSON WGS84 o GeoPackage real. Para una capa de pozos, filtra primero el
tipo **Pozos** y comprueba sus coordenadas. La exportación corre en segundo plano
y muestra el resultado al terminar. Los mensajes identifican dependencias o filas
que impidan producir un archivo válido. ArcGIS Pro, QGIS y QField pueden requerir
configurar el proyecto, las capas y sus formularios; consulta
`ARCHAEOLOGY_GIS.md` y el informe para distinguir compatibilidad comprobada y pendiente.

## Fotogrametría y RTI

Esta sección corresponde al Espacio arqueológico. Para guardar modelos y RTI en la ficha de
un material del inventario, véase [INVENTORY_CAPTURES.md](INVENTORY_CAPTURES.md).

Crea una ficha **Fotogrametría / RTI**. Selecciona método, entradas, escala/unidad,
software y versión. Registra parámetros, etapas y controles de calidad. Adjunta
los modelos, imágenes o informes como medios/entregables relacionados.

Guardar una ficha documenta el conjunto y su seguimiento. Para ejecutar una
herramienta externa de línea de comandos, selecciona la captura y usa
**Registros → Ejecutar herramienta local**. La ficha registra el programa, las
referencias de entrada, las fechas, el estado y el código de salida. Puedes leer
los mensajes al terminar y adjuntar los archivos resultantes como entregables.
La ejecución está limitada a 60 segundos y muestra hasta 1 MiB de cada canal de
salida. Para reconstrucciones más largas, usa el programa externo y vincula su
resultado a la ficha. Configura las credenciales, si las requiere, en el programa
externo. El proyecto registra la huella de los argumentos de la ejecución.

## Tareas y trabajos por lotes

El **Centro de tareas** reúne las tareas del proyecto abierto. **Nuevo lote**
permite preparar huellas SHA-256, copias de archivos o una tarea manual. Introduce
nombre, elementos, responsable, prioridad, fecha y dependencias. Si hay un registro
seleccionado, su identificador queda vinculado en los metadatos de la tarea.
Pulsa **Iniciar** cuando corresponda.

Los trabajos automáticos usan un trabajador en segundo plano. El progreso refleja
los elementos procesados, y la tabla inferior muestra resultados o errores por
elemento. **Cancelar** solicita una interrupción cooperativa y conserva resultados
terminados. **Reintentar fallidos** procesa los que fallaron. **Recuperar pendientes**
retoma los elementos pendientes después de una interrupción. Las dependencias
deben completarse antes de iniciar una tarea que las requiera.

Las tareas manuales se inician y después se marcan con **Finalizar manual**,
describiendo lo realizado y su comprobación. La aplicación no reúne aquí las
colas históricas de otros proyectos ni las de los motores anteriores del Hub.

## Copias de seguridad y restauración

Espera a que terminen las tareas o solicita su cancelación antes de respaldar.
**Proyecto → Copia de seguridad** crea una carpeta nueva con una instantánea
comprobada de las bases y los adjuntos administrados. Se muestran el destino y
los errores; conserva además una copia independiente del dispositivo de trabajo.

**Restaurar copia en otra carpeta** valida la copia y crea un proyecto en una
ubicación nueva; no sustituye el proyecto abierto ni mezcla carpetas existentes.
Abre el resultado y revisa registros, adjuntos y referencias externas.

## Instalación y actualización

El paquete se prepara para Windows 11 x64. Ejecuta el instalador cuando decidas
instalar: no requiere un entorno C++/Qt en el equipo final. Los accesos separan
el Hub principal y la ficha arqueológica avanzada. El instalador Inno preparado no
abre aplicaciones al terminar, ni solicita reiniciar, ni cierra otras aplicaciones.

Las actualizaciones deben realizarse con ArchaeoHub cerrado y una copia reciente
de los proyectos. El desinstalador retira archivos instalados; los proyectos que
guardaste fuera de la instalación se conservan. Las futuras migraciones de
esquema se controlan desde la persistencia. No se acredita una instalación limpia,
actualización o desinstalación sólo por haber compilado el instalador: revisa el
informe de pruebas de la entrega para conocer qué se ejecutó realmente.
