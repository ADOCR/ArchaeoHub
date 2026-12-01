# SIG del espacio arqueológico

## Comportamiento implementado

`GisService` pertenece al módulo C++ del espacio arqueológico. Carga PROJ al
transformar coordenadas y ejecuta GDAL/OGR en procesos separados al exportar
GeoPackage o abrir capas. El proyecto local funciona sin cuenta en línea.

La transformación acepta **longitud, latitud**, en grados decimales, declaradas
como EPSG:4326, y devuelve **Este, Norte**, en metros, en EPSG:5367. Utiliza los
CRS de `proj.db`, `proj_create_crs_to_crs_from_pj`, normalización de ejes,
`ALLOW_BALLPARK=NO` y `ONLY_BEST=YES`. Desactiva la red del contexto PROJ. No
aplica una fórmula aproximada propia ni cambia silenciosamente a EPSG:8908.

Se rechazan coordenadas no finitas, fuera de los límites mundiales y fuera del
ámbito de EPSG:5367 declarado por la base utilizada. El mensaje solicita revisar
orden de ejes, signos y grados. El límite se obtiene del CRS, por lo que incluye
su área marítima declarada y no constituye una prueba de pertenencia a una finca.

La salida conserva los valores originales y registra nombre, pipeline y WKT
de la operación realmente utilizada, precisión declarada en metros (nulo cuando
se desconoce), versión PROJ y versión EPSG. Los decimales mostrados no son una
estimación de precisión de la medición. No se introduce una altura del registro
en la transformación horizontal; no se devuelve ni transforma su altura. El
contexto 2D utiliza el componente vertical auxiliar cero que requiere la API
PROJ. Para alturas, épocas GNSS o datums verticales se necesita un flujo aparte.

CR05 / CRTM05 y CR-SIRGAS / CRTM05 son CRS distintos. Esta función cumple la
conversión solicitada a **EPSG:5367**. No acredita por sí sola su idoneidad para
un levantamiento que exija CR-SIRGAS, una época específica o control topográfico.

## Exportación

| Formato | Contenido y referencia |
|---|---|
| CSV | UTF-8, comas, campos entre comillas, finales CRLF; identificadores originales de texto y JSON con datos originales. Las columnas ausentes quedan vacías, los ceros se conservan. No transforma coordenadas. |
| GeoJSON | FeatureCollection RFC 7946 con puntos longitud/latitud WGS84; no incluye un miembro `crs` heredado. Los registros sin posición tienen `geometry: null`. Conserva propiedades y el objeto `data`, incluida la altura como atributo. |
| GeoPackage | Archivo SQLite creado por el controlador GDAL GPKG. Capa `archaeology` con CRS EPSG:4326 declarado y geometría de punto 2D; atributos originales e identificadores de texto, `data` como JSON. |

La exportación geográfica exige que la posición esté identificada como
`data.sourceCrs=EPSG:4326`; no interpreta coordenadas proyectadas como si fueran
grados. Rechaza coordenadas incompletas, lógicas o no numéricas. Una exportación
no sustituye un archivo ya existente. Elija un nombre nuevo. `ogr2ogr` construye
el GeoPackage en una carpeta temporal junto al destino. El programa lo publica
después de que GDAL termina correctamente.
Si no hay coordenadas, el registro permanece sin geometría y con sus atributos.

## Capas del visor local

Se leen archivos locales GeoJSON, GeoPackage y Shapefile de **puntos** mediante
GDAL, respetando el CRS declarado de cada capa. Se normalizan los ejes y se
transforman a longitud/latitud para el visor. La transformación desactiva red,
prohíbe ballpark y exige la mejor operación disponible según GDAL/PROJ; recursos
faltantes producen un error. Se rechazan capas sin CRS y geometrías de líneas,
polígonos o múltiples. El visor limita la lectura a 128 capas, 100 000 entidades,
64 MiB de salida JSON por proceso y un minuto por operación.

Las posiciones de una capa local son para visualización: la salida indica
`displayOnly=true` y `data.coordinateUse=display-only`, con precisión desconocida.
No se incorporan al inventario como mediciones validadas. Los registros sin
geometría no se dibujan. El visor no solicita mapas base de internet.

## Configuración de distribución y desarrollo

La distribución Windows x64 usa PROJ de la serie 9, mínimo 9.2, y GDAL 3.13
con `ogr2ogr` y `ogrinfo`. Los recursos `proj.db` deben corresponder al entorno
que los interpreta. La descarga de rejillas queda desactivada.

Distribución esperada:

```text
ArchaeoWorkspace.exe
modules/coordinates/engine/engine.json
modules/coordinates/engine/<biblioteca-PROJ>
modules/coordinates/engine/data/proj.db
modules/gis/engine/ogr2ogr.exe
modules/gis/engine/ogrinfo.exe
modules/gis/engine/<biblioteca-GDAL>
modules/gis/engine/data/
```

Incluya las DLL del mismo entorno GDAL junto a los ejecutables y conserve las
licencias. Cada proceso GDAL recibe su propio directorio de bibliotecas y el
acceso a red de PROJ desactivado. Esta separación evita la colisión entre las
versiones de libxml2 de la compilación Qt y la compilación GDAL de QGIS.

Para una instalación de desarrollo se pueden configurar las rutas antes de
iniciar la aplicación o las pruebas:

```powershell
$env:ARCHAEOHUB_PROJ_LIBRARY = '<ruta-absoluta-a-PROJ>'
$env:ARCHAEOHUB_PROJ_DATA = '<carpeta-con-proj.db>'
$env:ARCHAEOHUB_OGR2OGR = '<ruta-absoluta-a-ogr2ogr.exe>'
$env:ARCHAEOHUB_OGRINFO = '<ruta-absoluta-a-ogrinfo.exe>'
```

La variable de desarrollo `ARCHAEOHUB_GDAL_LIBRARY` también permite localizar
los ejecutables vecinos de esa DLL. Los errores indican el componente o recurso
faltante. El informe de distribución registra las versiones utilizadas.

## Verificación y límites de aceptación

`tests/gis_service_tests.cpp` comprueba la conservación de ceros iniciales y texto
UTF-8, GeoJSON WGS84 sin altura geométrica, valores ausentes, rechazo de errores,
protección de destinos existentes y trazabilidad PROJ. Las integraciones GDAL
crean y leen un GeoPackage real, verifican `gpkg_geometry_columns.srs_id=4326` con
SQLite, contrastan los atributos y leen un GeoJSON. Si no se configura el motor,
las pruebas correspondientes se marcan como omitidas, no como verificadas.

Los límites numéricos usados en el caso de transformación son un control de
ejes y magnitudes. **No son puntos de control geodésico independientes.** No se
presentan los resultados de PROJ, pyproj ni una ida y vuelta como certificación
científica independiente de WGS84 a CR05. Queda pendiente contrastar un conjunto
de puntos con pares originales y transformados, operación/datum/época y tolerancia
documentados por una fuente independiente.

Se añade un control analítico independiente de la magnitud de la proyección:
en el meridiano central se integra numéricamente la curvatura meridiana del
elipsoide WGS84, con a=6378137, 1/f=298.257223563 y escala 0.9999. Se contrasta
con la transformación a latitud 10° y longitud −84°, con tolerancia de 20 m que
admite el desplazamiento entre WGS84 y CR05. Esa tolerancia sólo detecta fallos
de proyección, escala o ejes; no valida los parámetros del cambio de datum ni
representa la precisión declarada de PROJ.

En la revisión de fuentes se encontró el ejemplo primario del IGN con entrada
WGS84 −84.11241, 10.00017 en el manual enlazado debajo; su resultado está en una
imagen que no se pudo recuperar en esta revisión, por lo que no se inventó un
valor esperado para la prueba.

La lectura posterior realizada por GDAL/SQLite no acredita uso interactivo en
ArcGIS Pro, QGIS o QField. Esas comprobaciones quedan pendientes hasta ejecutarlas
en cada producto. Para abrir el entregable, añada el GeoPackage como capa vectorial
o el GeoJSON como datos WGS84; en CSV, seleccione UTF-8 y trate `originalId` como
texto antes de importar para conservar los ceros iniciales.

## Fuentes técnicas consultadas

- [PROJ: funciones C y última operación utilizada](https://proj.org/en/stable/development/reference/functions.html).
- [GDAL: ogr2ogr y opciones de transformación](https://gdal.org/en/stable/programs/ogr2ogr.html).
- [GDAL: ogrinfo y metadatos de capas](https://gdal.org/en/stable/programs/ogrinfo.html).
- [GDAL: orden de ejes](https://gdal.org/en/stable/tutorials/osr_api_tut.html).
- [GeoJSON RFC 7946](https://www.rfc-editor.org/rfc/rfc7946.html).
- [GDAL: GeoPackage](https://gdal.org/en/stable/drivers/vector/gpkg.html).
- [IGN: manual de captura de coordenadas](https://www.snitcr.go.cr/pdfs/tutoriales_presentaciones/ManualCapturaDeCoordenadas.pdf), pp. 15–16.
- [IGN/SNIT: utilidades para geoservicios y parámetros CRTM05](https://geos0.snitcr.go.cr/index.php?Itemid=67&catid=35%3Adocsmanuales&id=58%3Augeo&option=com_content&view=article).
- [IGN: perfil de metadatos de Costa Rica, CRS CR05 y CR-SIRGAS](https://www.snitcr.go.cr/pdfs/normativa_tecnica/NTIG_CR04_10_2020_PERFIL_OFICIAL_DE_METADATOS_GEOGRAFICOS_DE_COSTA_RICA_ISO_19115-1_2014_NOV__19_2020_V2.pdf).

Consultadas el 10 de noviembre de 2026. Estas fuentes definen métodos y formatos;
el informe final debe distinguirlas de las pruebas efectivamente ejecutadas.
