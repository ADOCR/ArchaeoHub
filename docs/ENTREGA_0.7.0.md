# ArchaeoHub 0.7.0 para Windows 11 x64

El Espacio arqueológico añade una aplicación Qt Widgets en español, enlazada
desde el Hub existente. El proyecto vive en una carpeta elegida por su
responsable. SQLite conserva pozos, contextos, registros de campo, medios,
entregables y tareas. Los estados de trabajo, revisión y procesamiento se
registran por separado. Los cambios de datos conservan su historial.

## Archivos y compilación

El código C++20, los presets CMake y las recetas de empaquetado están en el
repositorio. [BUILDING.md](../BUILDING.md) explica cómo reconstruir los dos
ejecutables y preparar sus dependencias. La compilación Release usó MSVC
19.51, CMake 4.3.1-msvc1, Ninja 1.13.2 y Qt 6.9.3. El lector de hojas se
congeló con Python 3.12.10, openpyxl 3.1.5, PyInstaller 6.22.3 y pefile
2024.8.26. El componente geográfico usa PROJ 9.8.1 y GDAL 3.13.

La carpeta `dist/ArchaeoHub-0.7.0` contiene `ArchaeoWorkspace.exe`,
`ArchaeoHub.exe` y sus componentes. Abre el primero para trabajar en un
proyecto y el segundo para acceder a las herramientas anteriores. Consulta
la [guía de uso](GUIA_ARQUEOLOGICA.md) para crear un proyecto fuera de esa
carpeta y respaldar los datos. El paquete portable conserva la estructura
completa de esa distribución.

`dist/ArchaeoHub-0.7.0-Setup-x64.exe` instala la misma distribución portable
por usuario. Incluye un asistente en español, accesos directos en Inicio y
un desinstalador. Usa una carpeta nueva y conserva archivos agregados o
modificados al desinstalar. El asistente se compiló con .NET Framework.

La receta Inno Setup sigue disponible en `packaging/windows/archaeohub.iss`
y `tools/build_inno.ps1`. La descarga oficial de ISCC falló al resolver el
servidor. El compilador NSIS disponible tampoco inició, con WinError 623.

## Pruebas y alcance

| Área | Verificación |
| --- | --- |
| Persistencia | Creación y reapertura con identificadores de texto, cero y ausencia. Jerarquía, historial, revisión de propuestas y bloqueo de cambios obsoletos. |
| Importación | CSV con filas válidas, duplicadas y erróneas, y reintentos. Cinco pruebas Python de XLSX pasaron, incluida la conservación del identificador `0007`. |
| Respaldo | Restauración de una copia con adjuntos, comprobación de integridad y rechazo de respaldo modificado. |
| Tareas | Cancelación parcial y recuperación de resultados guardados. La cola es local al proyecto. |
| SIG | Suite PROJ/GDAL aprobada con nueve verificaciones QtTest, sin omisiones. Exportación y relectura de GeoPackage, controles de CRS, CSV y GeoJSON. |
| Paquete Release | Con `PATH` limitado a Windows y sin rutas de SDK configuradas, el Espacio arqueológico abrió un proyecto sintético, mostró cuatro secciones, leyó `0007` desde XLSX, transformó un punto con PROJ y escribió y releyó un GeoPackage con GDAL. Se verificó el texto «Guardar» del control Qt. El diagnóstico del Hub registró sus cinco herramientas. |
| Instalador alternativo | Se ejecutó en modo de prueba dentro de una carpeta aislada. El ejecutable instalado pasó las comprobaciones de arranque, XLSX y SIG. El desinstalador retiró la aplicación y conservó un archivo agregado después de instalar. El modo de prueba omitió el registro de Windows y los accesos directos. |
| Controladores anteriores | La ejecución diagnóstica registró 12 verificaciones aprobadas y dos fallidas. El arranque del transcriptor superó el límite de 15 s de la prueba y el resumen documental no recibió la lista de modelos de su servidor local simulado. |

La prueba independiente de proyección comprueba la magnitud en el meridiano
central. Queda por contrastar la transformación completa con puntos de
control geodésicos independientes de Costa Rica. La precisión declarada de
PROJ se registra por operación. Las alturas se conservan por separado.

El visor integrado admite capas de puntos. El motor de exportación releyó
los archivos SIG que generó. Queda por abrirlos en ArcGIS Pro, QGIS y QField.
Los diarios se editan manualmente sin conexión. El menú de herramientas
locales permite ejecutar una CLI elegida por el usuario y revisar el resultado.
Quedan por probar motores OCR, reconocimiento de voz y reconstrucciones
fotogramétricas o RTI reales desde esa opción. El centro unificado entre el
Hub y varios proyectos y los adaptadores de modelos externos siguen pendientes.

Se probaron datos sintéticos en este equipo. Quedan pendientes el recorrido
visual de accesibilidad y escalado, los accesos directos y el registro en una
instalación interactiva, y la validación en un Windows 11 limpio. La
[revisión independiente](ARCHAEOLOGY_REVIEW.md) registra los hallazgos de
los subagentes y su contraste con los criterios de aceptación.
