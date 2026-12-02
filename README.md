# ArchaeoHub

Hub de herramientas arqueológicas con **C++20, Qt 6 y QML**. Reúne herramientas
independientes en una misma interfaz y procesa los datos en el equipo, sin cuentas ni
servidores. La versión vigente es **0.7.1**, en la rama `release/0.7.1`, que es el punto
de partida de este repositorio.

![Captura real de ArchaeoHub](docs/preview.png)

## Herramientas

- **Espacio arqueológico:** proyectos locales con pozos, contextos, catálogo, diarios,
  medios, mapa, conjuntos fotogramétricos/RTI, tareas recuperables e intercambio de datos.
  Se abre desde el Hub o con `ArchaeoWorkspace.exe`. Véase la
  [guía en español](docs/GUIA_ARQUEOLOGICA.md).
- **Inventario de materiales:** un archivo `.ahinv` por inventario, con:
  - [fichas de ingreso](docs/SPECIALIZED_INTAKE_TEMPLATES.md) de las seis colecciones del
    MNCR, [formularios editables, adjuntos y etiquetas QR](docs/INVENTORY_FORMS.md);
  - [Localizar y explorar](docs/INVENTORY_EXPLORER.md): lector de QR, cajas y bolsas,
    ficha y fotografías de cada material, también HEIC;
  - [Laboratorio](docs/INVENTORY_LAB.md): movimientos, descartes, situaciones, separaciones,
    conteos, asociaciones y bitácora, sin borrar lo ingresado;
  - [Fotogrametría y RTI](docs/INVENTORY_CAPTURES.md) en la ficha de cada material;
  - [importación, análisis y exportación](docs/INVENTORY.md) CSV/XLSX, con una hoja por
    colección según los Anexos 3-8 del manual del MNCR. No certifica la recepción, que
    corresponde al MNCR.
- **Catálogo fotográfico:** contexto arqueológico, miniaturas, visor con zoom bajo
  el cursor, carga de catálogos existentes y exportación Excel.
- **Coordenadas:** PROJ, CRS por EPSG, 201 accesos predefinidos, zonas UTM,
  conversión individual o por lotes e importación/exportación XLSX/CSV.
- **Transcripción:** audio y video, Whisper/Parakeet, subtítulos y minutas.
- **Gestión documental:** PDF, DOCX, Word binario y Markdown; OCR local, conversión
  a Markdown, resúmenes y conexiones para Obsidian, y un
  [espacio PDF](docs/PDF_WORKBENCH.md) con copias conservadas, historial, respaldos y
  consentimiento de bajo riesgo.

Incluye proyectos con estructura de carpetas, favoritos, actividad, registro de
volúmenes, temas claro/oscuro/sistema y opciones de accesibilidad. Los motores se
cargan al utilizarlos.

## Estado

Las novedades y la verificación están en [la entrega 0.7.1](docs/ENTREGA_0.7.1.md). La
aplicación completa se compila y prueba en **Windows x64**. GitHub Actions comprueba las
pruebas Python, el Core y el Espacio arqueológico en Windows y Linux; no la aplicación
completa. Linux y macOS son objetivos de portabilidad, sin validación completa.

Este repositorio contiene fuentes y pruebas; no incluye instaladores, fotografías,
audios, bases arqueológicas ni pesos grandes de IA. Los dos recursos ONNX pequeños
de preprocesamiento/VAD conservan sus atribuciones MIT en [THIRD_PARTY.md](THIRD_PARTY.md).
Ollama y los modelos para resúmenes son dependencias locales opcionales, no incluidos.
OCR español/inglés y Word binario `.doc` se procesan localmente en un motor separado.
Office a PDF requiere LibreOffice local opcional.

## Compilar y colaborar

- [Compilación y modos de pruebas](BUILDING.md)
- [Arquitectura](ARCHITECTURE.md) y [módulos](MODULES.md)
- [Pruebas y alcance verificado](docs/TESTING.md)
- [Contratos del Espacio arqueológico](docs/ARCHAEOLOGY_CONTRACTS.md) y [revisión de eficiencia](docs/REVISION_EFICIENCIA.md)
- Entregas: [0.7.1](docs/ENTREGA_0.7.1.md) y [0.7.0](docs/ENTREGA_0.7.0.md)
- [Contribuir](CONTRIBUTING.md) y [seguridad](SECURITY.md)
- [Preparación de publicaciones](docs/PUBLISHING.md)

El Core puede compilarse sin el SDK de transcripción. La aplicación completa
requiere preparar los SDK y los motores descritos en BUILDING.md; no hay descargas
silenciosas al arrancar ni una dependencia de las carpetas del desarrollador.

## Inicio del motor PDF desde fuentes

```text
python tools/pdf_local.py --setup --store ./local-pdf-store
```

La preparación descarga dependencias explícitamente; los documentos se procesan
localmente. El Hub completo conserva su compilación C++/Qt descrita en BUILDING.md.

## Licencia

El código propio de ArchaeoHub se publica bajo [MIT](LICENSE), según la decisión
del titular. Las dependencias, código adaptado y recursos de terceros conservan
sus licencias; MIT no las sustituye. Consulta [THIRD_PARTY.md](THIRD_PARTY.md).
