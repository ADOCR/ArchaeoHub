<a href="https://github.com/ADOCR/ArchaeoHub"><img src="docs/img/banner.svg" alt="ArchaeoHub: herramientas arqueológicas que trabajan en tu equipo" width="100%"></a>

<p align="center">
  <a href="LICENSE"><img alt="Licencia MIT" src="https://img.shields.io/badge/licencia-MIT-2fb8a4?labelColor=15181e"></a>
  <img alt="Versión 0.7.1" src="https://img.shields.io/badge/versi%C3%B3n-0.7.1-2fb8a4?labelColor=15181e">
  <img alt="C++20, Qt 6 y QML" src="https://img.shields.io/badge/C%2B%2B20-Qt%206%20%C2%B7%20QML-2fb8a4?labelColor=15181e">
  <img alt="Windows x64" src="https://img.shields.io/badge/Windows-x64-2fb8a4?labelColor=15181e">
  <a href="https://github.com/ADOCR/ArchaeoHub/actions/workflows/ci.yml"><img alt="Pruebas" src="https://img.shields.io/github/actions/workflow/status/ADOCR/ArchaeoHub/ci.yml?branch=release%2F0.7.1&label=pruebas&labelColor=15181e"></a>
</p>

**ArchaeoHub** reúne en una sola aplicación las herramientas que una excavación necesita
cada día: inventario de materiales, coordenadas, catálogo fotográfico, documentos y
transcripción. Todo se procesa en tu equipo, **sin cuentas, sin servidores y sin enviar
tus datos a ningún lado**.

<p align="center">
  <a href="https://github.com/ADOCR/ArchaeoHub/releases/tag/release/0.7.1"><img alt="Descargar para Windows" src="https://img.shields.io/badge/Descargar-para%20Windows%20x64-2fb8a4?style=for-the-badge&labelColor=15181e"></a>
</p>

<p align="center">
  <a href="#empieza-aquí">Empieza aquí</a> ·
  <a href="#cómo-funciona">Cómo funciona</a> ·
  <a href="#qué-incluye">Qué incluye</a> ·
  <a href="#capturas">Capturas</a> ·
  <a href="#estado-y-alcance">Estado</a> ·
  <a href="#compilar-y-colaborar">Compilar</a> ·
  <a href="#licencia">Licencia</a>
</p>

## Empieza aquí

| Quieres… | Ve a |
|---|---|
| Ver qué hace cada herramienta | [Qué incluye](#qué-incluye) |
| Usar el Espacio arqueológico | [Guía en español](docs/GUIA_ARQUEOLOGICA.md) |
| Instalarlo en Windows | [Descargar el instalador](https://github.com/ADOCR/ArchaeoHub/releases/tag/release/0.7.1) |
| Llevar un inventario del MNCR | [Inventario](docs/INVENTORY.md) y [fichas de ingreso](docs/SPECIALIZED_INTAKE_TEMPLATES.md) |
| Compilarlo tú mismo | [BUILDING.md](BUILDING.md) |
| Entender cómo está hecho | [Arquitectura](ARCHITECTURE.md) y [módulos](MODULES.md) |
| Ayudar o avisar de un problema de seguridad | [Contribuir](CONTRIBUTING.md) · [Seguridad](SECURITY.md) |

La versión vigente es **0.7.1**, en la rama `release/0.7.1`, que es el punto de partida
de este repositorio.

## Cómo funciona

| Paso | Qué pasa |
|---|---|
| **1. Todo es local** | Las herramientas trabajan con archivos de tu equipo. No hay descargas silenciosas al arrancar ni dependencia de carpetas del desarrollador. |
| **2. Cada motor va aparte** | Los motores (coordenadas, OCR, transcripción, documentos, inventario) se cargan al usarlos y se ejecutan como programas separados. |
| **3. Tus originales no se tocan** | Los documentos se copian a una carpeta de trabajo y el inventario conserva lo ingresado: descartes, movimientos y separaciones se registran, no se borran. |

## Qué incluye

| Herramienta | Qué hace |
|---|---|
| **Espacio arqueológico** | Proyectos locales con pozos, contextos, catálogo, diarios, medios, mapa, conjuntos fotogramétricos/RTI, tareas recuperables e intercambio de datos. Se abre desde el Hub o con `ArchaeoWorkspace.exe`. |
| **Inventario de materiales** | Un archivo `.ahinv` por inventario: [fichas de ingreso](docs/SPECIALIZED_INTAKE_TEMPLATES.md) de las seis colecciones del MNCR, [formularios y etiquetas QR](docs/INVENTORY_FORMS.md), [localizar y explorar](docs/INVENTORY_EXPLORER.md) con lector de QR y fotografías (también HEIC), [laboratorio](docs/INVENTORY_LAB.md), [fotogrametría y RTI](docs/INVENTORY_CAPTURES.md), e [importación, análisis y exportación](docs/INVENTORY.md) CSV/XLSX con una hoja por colección según los Anexos 3-8. No certifica la recepción, que corresponde al MNCR. |
| **Catálogo fotográfico** | Contexto arqueológico, miniaturas, visor con zoom bajo el cursor, carga de catálogos existentes y exportación a Excel. |
| **Coordenadas** | PROJ con CRS del registro EPSG, buscables por nombre y por país, 201 accesos predefinidos, zonas UTM, conversión individual o por lotes e importación/exportación XLSX/CSV. |
| **Transcripción** | Audio y video con Whisper o Parakeet, subtítulos y minutas. |
| **Gestión documental** | PDF, DOCX, Word binario y Markdown: OCR local, conversión a Markdown, resúmenes, conexiones para Obsidian y un [espacio PDF](docs/PDF_WORKBENCH.md) con copias conservadas, historial y respaldos. |

Además: proyectos con estructura de carpetas, favoritos, actividad, registro de
volúmenes, temas claro, oscuro o del sistema y opciones de accesibilidad.

## Capturas

Capturas reales con datos de demostración inventados.

<table>
  <tr>
    <td width="50%"><a href="docs/img/inicio.png"><img src="docs/img/inicio.png" alt="Pantalla de inicio de ArchaeoHub"></a></td>
    <td width="50%"><a href="docs/img/inventario.png"><img src="docs/img/inventario.png" alt="Inventario de materiales"></a></td>
  </tr>
  <tr>
    <td align="center"><sub><i>Inicio: tus herramientas y proyectos</i></sub></td>
    <td align="center"><sub><i>Inventario de materiales</i></sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/img/formularios.png"><img src="docs/img/formularios.png" alt="Ficha de ingreso del Anexo 4 del MNCR"></a></td>
    <td width="50%"><a href="docs/img/documentos.png"><img src="docs/img/documentos.png" alt="Gestión documental con herramientas PDF"></a></td>
  </tr>
  <tr>
    <td align="center"><sub><i>Fichas de ingreso del MNCR</i></sub></td>
    <td align="center"><sub><i>Herramientas PDF</i></sub></td>
  </tr>
  <tr>
    <td width="50%"><a href="docs/img/espacio.png"><img src="docs/img/espacio.png" alt="Espacio arqueológico con registros de ejemplo"></a></td>
    <td width="50%"><a href="docs/img/claro.png"><img src="docs/img/claro.png" alt="ArchaeoHub con el tema claro"></a></td>
  </tr>
  <tr>
    <td align="center"><sub><i>Espacio arqueológico</i></sub></td>
    <td align="center"><sub><i>Tema claro</i></sub></td>
  </tr>
</table>

## Estado y alcance

| Plataforma | Qué se comprueba |
|---|---|
| **Windows x64** | La aplicación completa se compila y se prueba aquí. |
| **Windows y Linux (GitHub Actions)** | Pruebas Python, el Core y el Espacio arqueológico; no la aplicación completa. |
| **Linux y macOS** | Objetivos de portabilidad, sin validación completa. |

Las novedades y la verificación están en [la entrega 0.7.1](docs/ENTREGA_0.7.1.md).

Este repositorio contiene fuentes y pruebas. **No incluye** fotografías, audios, bases
arqueológicas ni pesos grandes de IA. El instalador de Windows se publica aparte, en
[Releases](https://github.com/ADOCR/ArchaeoHub/releases/tag/release/0.7.1); aún no está firmado y se comprobó con datos sintéticos. Los dos recursos ONNX pequeños de
preprocesamiento y VAD conservan sus atribuciones MIT en [THIRD_PARTY.md](THIRD_PARTY.md).
Ollama y los modelos para resúmenes son dependencias locales opcionales; Office a PDF
requiere LibreOffice local opcional. El OCR en español e inglés y Word binario `.doc` se
procesan localmente en un motor separado.

## Compilar y colaborar

| Documento | Para qué |
|---|---|
| [BUILDING.md](BUILDING.md) | Compilación y modos de pruebas |
| [ARCHITECTURE.md](ARCHITECTURE.md) · [MODULES.md](MODULES.md) | Cómo se organiza el código |
| [docs/TESTING.md](docs/TESTING.md) | Pruebas y alcance verificado |
| [Contratos del Espacio arqueológico](docs/ARCHAEOLOGY_CONTRACTS.md) · [revisión de eficiencia](docs/REVISION_EFICIENCIA.md) | Reglas de datos y rendimiento |
| [Entrega 0.7.1](docs/ENTREGA_0.7.1.md) · [0.7.0](docs/ENTREGA_0.7.0.md) | Qué cambió en cada versión |
| [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) | Colaborar y reportar problemas |
| [docs/PUBLISHING.md](docs/PUBLISHING.md) | Preparación de publicaciones |

El Core puede compilarse sin el SDK de transcripción. La aplicación completa requiere
preparar los SDK y los motores descritos en BUILDING.md.

Para iniciar el motor PDF desde las fuentes (descarga las dependencias de forma
explícita; los documentos se procesan localmente):

```text
python tools/pdf_local.py --setup --store ./local-pdf-store
```

## Licencia

El código propio de ArchaeoHub se publica bajo [MIT](LICENSE), según la decisión del
titular. Las dependencias, el código adaptado y los recursos de terceros conservan sus
licencias; MIT no las sustituye. Consulta [THIRD_PARTY.md](THIRD_PARTY.md).
