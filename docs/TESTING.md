# Pruebas y alcance

## 0.7.1, 2/12/2026

193 pruebas Python aprobadas y 1 omitida, y 16 de 16 en `native_controller_tests`, en
Windows x64. `verify_inventory_forms.py` completó 28 operaciones, 2 QR y 9 pantallas con
el motor empaquetado. GitHub Actions ejecuta `source-python`, `core` y `archaeology-app`
en Windows y Ubuntu según corresponda. Detalle y límites:
[ENTREGA_0.7.1.md](ENTREGA_0.7.1.md). Las secciones siguientes son históricas.

No definas `QT_QPA_PLATFORM=offscreen` al ejecutar `native_controller_tests`: el motor de
transcripción hereda la variable y su paquete sólo incluye el complemento `windows`.

## Preparación pública, 17/10/2026

En una carpeta limpia de Windows x64 se ejecutaron 82 pruebas Python (incluidas
cinco de la frontera de publicación), dos contratos C++ del modo Core sin SDK de
inferencia y las tres suites C++ de la compilación completa. Todas pasaron. El
build completo utilizó SDK y runtimes de desarrollo externos, excluidos de Git.
Se verificó la disponibilidad en PyPI de las versiones fijadas. Estos resultados
locales no equivalen a resultados de GitHub Actions ni de otros sistemas.

## Referencia de la aplicación

La referencia local 0.5.4 de Windows x64 pasó tres suites C++, 11 escenarios de
material de vidrio, 18 vistas del Hub, 25 vistas de módulos, cinco del selector
CRS, nueve de unidades, cuatro conversiones y 2.000 acciones de estrés. Se probaron
instalación, reinstalación, desinstalación y actualización 0.5.3→0.5.4 en carpetas
aisladas, conservando archivos y preferencias. No fue una VM independiente.

La CI inicial del commit público de referencia pasó los jobs de Python y Core
en Windows, Linux y macOS. Esto no equivale a validar la aplicación completa.
Sus jobs de Core en Windows/Linux/macOS no prueban inferencia, deployment completo,
hardware gráfico ni el instalador de esos sistemas. No se afirma que esas tres
plataformas estén ya validadas para uso de campo.

## Comprobaciones sin datos privados

```text
python tools/check_publication.py --tracked
python -m unittest discover -s tests -p "*tests.py" -v
ctest --test-dir build-core -C Release --output-on-failure
```

Las pruebas Python usan archivos sintéticos y modelos simulados; no descargan
pesos ni requieren Ollama. Los contratos C++ del Core comprueban manifiestos,
rutas/volúmenes serializados, configuración, SQLite y formato de coordenadas.
La compilación completa con motores preparados habilita native_controller_tests.

Los scripts `verify_*`, `run_ui_chaos.py` y las pruebas de instalador son herramientas
de aceptación independientes, principalmente Windows. Requieren un payload ya
construido, carpetas vacías de QA y, en determinados casos, dependencias o modelos
locales indicados en sus argumentos. No deben ejecutarse todos indiscriminadamente
contra bases reales ni interpretarse como jobs de CI ya aprobados.

Las pruebas geodésicas con pyproj comparten PROJ: no son un motor matemático
independiente. Los ensayos no certifican precisión topográfica de campo.
Los resúmenes y vínculos generados por modelos deben revisarse. No se certifican
ausencia de fallos, recuperación de cualquier desconexión/disco lleno ni legalidad
de redistribuir cualquier SDK que se seleccione.

Los informes locales completos, rutas de unidades, datos arqueológicos y perfiles
se conservan fuera del repositorio público. No se publican para justificar un test.

## Gestión documental 0.6.0 — 18/10/2026

Se ejecutaron 117 pruebas Python en Windows y WSL/Ubuntu 24.04, con los motores
OCR preparados. El conjunto incluye contratos PDF, redacción por rasterización,
texto OCR buscable, consentimiento ligado al documento y sus condiciones,
exportación exclusiva, respaldo/restauración, cancelación y entradas maliciosas.
En entornos sin PDFium o idiomas preparados, las pruebas que los requieren indican
su omisión; no se interpretan como validación de OCR real.

Windows pasó tres suites C++, incluido el adaptador PDF desde el ejecutable
congelado. La aceptación del payload ejecutó importación, giro, división,
reordenamiento, compresión, marca de agua, anotación, redacción, combinación,
OCR y exportación; se verificaron originales intactos, vistas previas cargadas y
tres escenarios QML (oscuro, claro y compacto), sin avisos QML. Se renderizaron
los resultados para comprobar texto visible de anotaciones y zonas eliminadas.
La lectura empaquetada procesó PDF escaneado, DOCX y Word binario sintéticos sin
Python del sistema. El arranque local de un comando también se probó.

En WSLg se compiló la aplicación con Qt 6.8.3/GCC, pasó dos suites C++ y abrió
nueve vistas generales más el espacio PDF con imagen cargada, sin avisos QML.
Se comprobó Word binario y su conversión real a PDF mediante LibreOffice local.
El transcriptor nativo inicializó su worker CPU; **no** se validó inferencia real
de audio ni un instalador Linux. Los motores Python allí usan adaptadores de
desarrollo. No se afirma una validación de la aplicación completa en macOS.

El formulario de consentimiento se revisó en un navegador con datos sintéticos.
La prueba del recorrido completo valida invitación, token, documento, texto y
versión del consentimiento, respuestas duplicadas, sellado SHA-256 y exportación.
No acredita identidad ni validez jurídica o firma regulada.

Las correcciones finales de publicación en sistemas de archivos se someten a
sus contratos específicos antes de entregar. El instalador final exige además
aceptación en directorios aislados de instalación, actualización, bloqueo de
binarios y desinstalación; los informes y comandos exactos se conservan fuera
del repositorio público. La entrega anterior 0.5.4 conservó sus 647 archivos y el
instalador originales, comprobados por hash.

La entrega Windows 0.6.0 pasó instalación, reinstalación y desinstalación reales
en modo TEST con 772 archivos verificados, y actualización 0.5.4→0.6.0. Se
conservaron preferencias, configuración de herramientas, favoritos, proyecto y
archivos del usuario; el registro del usuario permaneció sin cambios. El primer
intento de instalar la versión anterior excedió el límite de 90 segundos del
ensayo. La repetición con un límite de 300 segundos completó el recorrido; ese
margen queda en el helper de aceptación para cargas grandes desde HDD.
