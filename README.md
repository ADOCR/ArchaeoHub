# ArchaeoHub

La versión 0.7.1 incorpora **Espacio arqueológico** en la barra lateral del Hub.
Los registros, el mapa, las tareas y el intercambio de datos se usan en la
interfaz Qt Quick de referencia. El acceso principal del instalador abre
`ArchaeoHub.exe`. Consulta [el informe de integración](docs/ENTREGA_0.7.1.md).

La versión 0.7.0 añade **Espacio arqueológico**, una aplicación Qt Widgets C++20
para proyectos locales relacionados: pozos, contextos, catálogo, diarios, medios,
conjuntos fotogramétricos/RTI y tareas recuperables. Se abre desde Inicio/Proyectos
del Hub o con `ArchaeoWorkspace.exe`. Los módulos existentes continúan disponibles.

Consulta la [guía en español](docs/GUIA_ARQUEOLOGICA.md), el
[informe de entrega y límites](docs/ENTREGA_0.7.0.md) y los
[contratos compartidos](docs/ARCHAEOLOGY_CONTRACTS.md).

Hub de herramientas arqueológicas con **C++20, Qt 6 y QML**. Integra herramientas
independientes dentro de una misma interfaz y mantiene el procesamiento local.

![Captura real de ArchaeoHub](docs/preview.png)

## Herramientas

- **Catálogo fotográfico:** contexto arqueológico, miniaturas, visor con zoom bajo
  el cursor, carga de catálogos existentes y exportación Excel.
- **Coordenadas:** PROJ, CRS por EPSG, 201 accesos predefinidos, zonas UTM,
  conversión individual o por lotes e importación/exportación XLSX/CSV.
- **Transcripción:** audio y video, Whisper/Parakeet, subtítulos y minutas.
- **Gestión documental:** PDF, DOCX, Word binario y Markdown; OCR local, conversión
  a Markdown, resúmenes y conexiones para Obsidian. Añade un espacio PDF con
  operaciones, copias conservadas, historial, respaldos y consentimiento de bajo riesgo.
- **Inventario:** trazabilidad, cantidades, importaciones conservadas y tablas
  CSV/XLSX; formularios editables, adjuntos, etiquetas QR y ubicación de cajas y
  bolsas. Exporta una hoja por colección con las columnas de los Anexos 3-8 del
  manual del MNCR (fragmentarias, artefactuales, restos óseos, fauna, botánica,
  carbón), llenadas sólo donde el Hub tiene el dato sin ambigüedad; no certifica
  conformidad de recepción, que corresponde al MNCR (ver `docs/INVENTORY.md`).

Incluye proyectos con estructura de carpetas, favoritos, actividad, registro de
volúmenes, temas claro/oscuro/sistema y opciones de accesibilidad. Los motores se
cargan al utilizarlos. El vidrio difumina el fondo de la aplicación; los formularios
y tablas conservan superficies sólidas.

## Estado

Versión de fuentes **0.7.1**, con cambios posteriores descritos en [la revisión de eficiencia](docs/REVISION_EFICIENCIA.md). La aplicación completa y el instalador han sido
compilados y probados localmente en **Windows x64**. Linux y macOS son objetivos
de portabilidad; todavía no se afirma una validación completa allí. La CI propuesta
comprueba contratos del Core y pruebas Python, no la aplicación completa por SO.

Este repositorio contiene fuentes y pruebas; no incluye instaladores, fotografías,
audios, bases arqueológicas ni pesos grandes de IA. Los dos recursos ONNX pequeños
de preprocesamiento/VAD conservan sus atribuciones MIT en [THIRD_PARTY.md](THIRD_PARTY.md).
Ollama y los modelos para resúmenes son dependencias locales opcionales, no incluidos.
OCR español/inglés y Word binario `.doc` se procesan localmente en un motor separado.
Office a PDF requiere LibreOffice local opcional.

Consulta [Herramientas PDF: inicio con un comando, permisos, almacén y respaldo](docs/PDF_WORKBENCH.md).
Consulta [Formularios, QR, ubicación y respaldo de inventarios](docs/INVENTORY_FORMS.md).

## Compilar y colaborar

- [Compilación y modos de pruebas](BUILDING.md)
- [Arquitectura](ARCHITECTURE.md) y [módulos](MODULES.md)
- [Pruebas y alcance verificado](docs/TESTING.md)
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
