# Compilar ArchaeoHub

## Entrega 0.7.1 para Windows 11 x64

El ejecutable `ArchaeoHub.exe` mantiene los módulos anteriores. El nuevo
`ArchaeoWorkspace.exe` usa Qt Widgets y abre desde **Espacio arqueológico**.
Los dos comparten la versión de CMake. Los proyectos se crean en carpetas
elegidas por el usuario y usan SQLite local.

Usa una terminal de desarrollo MSVC x64. Instala CMake 3.24 o posterior, Ninja
y un SDK Qt 6.8 o posterior con Core, GUI, SQL/SQLite, Concurrent, Widgets,
Quick, QuickControls2, Network, LinguistTools y Test. La referencia compilada
usa Qt 6.9.3 y MSVC 19.51. El motor SIG usa PROJ 9.8.1 y `ogr2ogr`/`ogrinfo`
de GDAL 3.13. Las dos utilidades GDAL y sus DLL deben provenir del mismo runtime.
Consulta `requirements-build.txt` y `requirements-reading.txt` para el entorno
Python de construcción. El usuario final no necesita instalar Python.

Configura `QT_ROOT`, `PROJ_INCLUDE_DIR`, `TRANSCRIPTION_SDK` y `ONNXRUNTIME_ROOT`
en esa terminal para usar el preset. Los SDK de transcripción se preparan como
indica la sección de aplicación completa. El preset no descarga dependencias.

```powershell
cmake --preset windows-release
cmake --build --preset windows-release
```

También puedes ejecutar `./tools/build_windows.ps1 -Jobs 1 -SkipTests` con un
`.local/build-environment.json` configurado como en `config/build-environment.example.json`.
El modo `core-release` construye los servicios y pruebas sin los ejecutables ni
los SDK de inferencia y PROJ. Conserva los motores preparados en `build/modules`
según las instrucciones más abajo. Regenera el lector XLSX con
`python tools/build_spreadsheet_engine.py` al modificar su código.

Prepara una carpeta de distribución nueva. Los argumentos apuntan a SDK y
runtimes ya disponibles. PROJ se distribuye desde el motor de coordenadas
preparado por `stage_coordinate_engine.py`. GDAL incluye sus recursos de datos
y las DLL necesarias en su propia carpeta para no mezclarlas con Qt.

```powershell
./tools/deploy_windows.ps1 -QtRoot $env:QT_ROOT -PythonExe $pythonBuild -StagingDirectory dist/ArchaeoHub-0.7.1 -GdalBinDirectory $gdalBin -GdalDataDirectory $gdalData
./tools/build_inno.ps1 -PayloadDirectory dist/ArchaeoHub-0.7.1 -CompilerPath $iscc
```

La segunda orden requiere `ISCC.exe` de Inno Setup. El `.iss` prepara una
instalación por usuario con accesos directos y desinstalador. Usa la carpeta
`ArchaeoHub-Desktop` para coexistir con la instalación histórica de NSIS.
Como alternativa de compilación conserva el instalador NSIS del proyecto:

```powershell
& $pythonBuild tools/build_installer.py --payload dist/ArchaeoHub-0.7.1 --nsis $makensis --icon resources/app.ico --output dist/ArchaeoHub-0.7.1-Setup-x64.exe
```

Para distribuir la misma carpeta como paquete portable con verificación CRC y
SHA-256, ejecuta:

```powershell
& $pythonBuild tools/build_portable.py --payload dist/ArchaeoHub-0.7.1 --output dist/ArchaeoHub-0.7.1-Portable-x64.zip
```

Si ISCC no está disponible, el instalador alternativo de esta versión usa el
compilador C# de .NET Framework de Windows y el ZIP portable ya verificado.
El resultado instala por usuario y agrega accesos directos y un desinstalador.
La aplicación incluida es la misma compilación Release de C++ y Qt.

```powershell
& $pythonBuild tools/build_portable_setup.py --zip dist/ArchaeoHub-0.7.1-Portable-x64.zip --output dist/ArchaeoHub-0.7.1-Setup-x64.exe
```

Para ejecutar las pruebas del preset, añade el `bin` del SDK Qt al `PATH` de
esa terminal y configura `QT_PLUGIN_PATH` con su directorio de plugins. Para
activar las pruebas SIG señala los ejecutables `ogr2ogr` y `ogrinfo` con
`ARCHAEOHUB_OGR2OGR` y `ARCHAEOHUB_OGRINFO`, y usa `ARCHAEOHUB_PROJ_LIBRARY`
y `ARCHAEOHUB_PROJ_DATA` para el runtime PROJ. Ejecuta `ctest --preset windows-release`.
Los informes detallados QtTest quedan en `build/*-results.txt`. Las pruebas
gráficas de paquete usan `ArchaeoWorkspace.exe --smoke-test --report informe.json`.
Añade `--check-gis` para comprobar los componentes SIG desplegados y
`--check-xlsx` con un libro sintético cuya única fila tenga la columna `pozo`
con el identificador `0007`. Consulta el [informe de entrega](docs/ENTREGA_0.7.1.md)
para conocer qué verificaciones se ejecutaron.

## Referencia de construcción anterior

Referencia: C++20, CMake >=3.24, Qt >=6.8 y Python 3.12. La entrega completa 0.5.4
se validó en Windows x64 con MSVC y Qt 6.9.3. Los flujos de CI no acreditan por sí
solos el funcionamiento completo en Linux/macOS.

## Core sin modelos, PROJ ni SDK de inferencia

Qt Core, Gui, Sql, Concurrent y Test son suficientes. Añade el prefijo de Qt a
`CMAKE_PREFIX_PATH`; en Windows utiliza una terminal con MSVC configurado.

```text
cmake -S . -B build-core -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=<Qt-SDK> -DWORKBENCH_BUILD_APP=OFF -DWORKBENCH_BUILD_INTEGRATION_TESTS=OFF
cmake --build build-core --config Release --parallel 2
ctest --test-dir build-core -C Release --output-on-failure
```

Este modo compila Core, servicios y formatos de coordenadas con sus contratos;
no produce la aplicación ni pretende sustituir los módulos reales.

## Python y pruebas de dominio

Crea un entorno de desarrollo e instala explícitamente los requisitos:

```text
python -m venv .venv
<python-del-entorno> -m pip install -r requirements.txt
<python-del-entorno> -m unittest discover -s tests -p "*tests.py" -v
```

Para congelar workers instala `requirements-build.txt`. `requirements-geodesy.txt`
añade pyproj para comparaciones geodésicas opcionales. No hay dependencias Python
globales obligatorias en el programa instalado.

## Aplicación completa

Por defecto `WORKBENCH_BUILD_APP`, `WORKBENCH_BUILD_TRANSCRIPTION_WORKER` y
`WORKBENCH_BUILD_INTEGRATION_TESTS` están activados. Se requieren además Qt Quick,
QuickControls2, Network y LinguistTools; Widgets en el worker de transcripción.

1. **PROJ 9.x:** proporciona `proj.h` mediante `WORKBENCH_PROJ_INCLUDE_DIR`. El worker
   carga un runtime PROJ y su `proj.db` compatibles al utilizar coordenadas.
2. **Whisper/ggml:** prepara un SDK en un directorio propio. La referencia utiliza
   [whisper.cpp](https://github.com/ggml-org/whisper.cpp), revisión
   `0c7be696371069e0baa2515ed7aa08d5a5473aa6`. Estructura esperada:

   ```text
   <sdk>/third_party/whisper.cpp/include/whisper.h
   <sdk>/third_party/whisper.cpp/ggml/include/ggml-backend.h
   <sdk>/build/third_party/whisper.cpp/src/<whisper-library>
   <sdk>/build/third_party/whisper.cpp/ggml/src/<ggml-libraries>
   ```

   CMake permite indicar explícitamente `WHISPER_LIBRARY`, `GGML_LIBRARY` y
   `GGML_BASE_LIBRARY` si tu generador produce otra estructura. Compila para la misma
   arquitectura y toolchain de Qt. CUDA es una opción del SDK, no del Core.
3. **ONNX Runtime:** la referencia usa 1.25.0. Extrae el SDK oficial para el sistema
   objetivo y pasa `WORKBENCH_ORT_ROOT`; debe contener `include/` y `lib/`.
4. **FFmpeg:** se ejecuta por separado en el runtime de transcripción. No se incluye
   su binario en Git. Identifica compilación, fuentes correspondientes y licencia.

```text
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=<Qt-SDK> -DWORKBENCH_PROJ_INCLUDE_DIR=<PROJ-include> -DWORKBENCH_TRANSCRIPTION_SDK=<SDK-transcripcion> -DWORKBENCH_ORT_ROOT=<ONNX-Runtime-SDK> -DWORKBENCH_BUILD_INTEGRATION_TESTS=OFF
cmake --build build --config Release --parallel 4
```

Para desarrollar sólo la interfaz, `WORKBENCH_BUILD_TRANSCRIPTION_WORKER=OFF`
omite inferencia nativa y no pide ese SDK. No presenta un transcriptor funcional
si su motor no está instalado; no distribuyas ese modo como paquete completo.

## Preparar motores y pruebas de integración en Windows

Desde un entorno Python con `requirements-build.txt`:

```text
python tools/build_catalog_engine.py
python tools/build_spreadsheet_engine.py
python -m pip install -r requirements-reading.txt
python tools/prepare_document_reading.py
python tools/build_document_engine.py
python tools/build_inventory_engine.py
python tools/stage_coordinate_engine.py --destination build/modules/coordinates/engine --bin <PROJ-bin> --data <PROJ-data>
python tools/stage_transcription_engine.py --runtime <runtime-transcripcion>
```

El último comando utiliza las bibliotecas Whisper/ggml/ONNX/CUDA, FFmpeg y plugins
Qt de un runtime preparado por el desarrollador. Consulta su lista explícita en
el script; un SDK de cabeceras por sí solo no es un runtime. No se copian los pesos
grandes de IA. Los dos modelos auxiliares MIT ya están en los recursos del worker.
Después reactiva `WORKBENCH_BUILD_INTEGRATION_TESTS=ON`, recompila y ejecuta CTest.

`tools/build_windows.ps1` puede leer `.local/build-environment.json`. Crea ese archivo
a partir de [config/build-environment.example.json](config/build-environment.example.json)
y sustituye los marcadores por tus rutas. No lo añadas a Git. El script sólo es una
comodidad para el build Windows completo; para Core usa los comandos CMake anteriores.

## Staging e instalador

Con PowerShell 7, Qt SDK, Python de desarrollo y motores ya preparados:

```powershell
./tools/deploy_windows.ps1 -QtRoot <Qt-SDK> -PythonExe <Python-desarrollo> -StagingDirectory dist/ArchaeoHub-0.7.1
python tools/build_installer.py --payload dist/ArchaeoHub-0.7.1 --nsis <makensis.exe> --icon resources/app.ico --output dist/ArchaeoHub-0.7.1-Setup-x64.exe
```

El paquete no incluye bibliotecas de depuración de Qt ni de Visual C++;
`build_portable.py` rechaza la distribución si aparecen.

Usa staging nuevo y verifica los módulos con un PATH mínimo antes de empaquetar.
Los scripts de deployment buscan la carpeta `build`; con un generador multi-config
debes preparar los ejecutables de Release en la estructura esperada. La referencia
local Windows usa Ninja. El instalador no lleva modelos grandes, conserva archivos
ajenos al desinstalar y exige aceptación explícita de avisos de terceros.

No hay publicación automática de binarios. La revisión del SDK/GIS y las obligaciones
de redistribución del paquete completo están separadas de la licencia MIT de las
fuentes; consulta [publicación](docs/PUBLISHING.md) y [terceros](THIRD_PARTY.md).

## OCR y Word binario

`prepare_document_reading.py` descarga versiones fijadas por hash explícitamente,
compila Antiword separado con CMake y prepara idiomas rápidos spa/eng. Conserva
licencias y fuentes correspondientes GPL en el runtime. Necesita CMake y un
compilador C; en Windows usa una terminal de desarrollo MSVC. El script de
congelado crea una generación nueva y renombra la anterior sin sobrescribir
archivos que pudieran estar enlazados a entregas existentes. La instalación
final no necesita Python global. LibreOffice no se incluye ni se instala
silenciosamente. Consulta docs/PDF_WORKBENCH.md para operaciones y límites.
