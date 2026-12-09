# Herramientas PDF locales

Gestión documental → Herramientas PDF conserva copias de los originales y crea
resultados nuevos. El nombre de cada archivo incluye fecha e identificador único.
No utiliza cuentas, facturación, telemetría, servidores ni servicios de conversión.

**Uso personal y de bajo riesgo.** Las marcas de firma son nombres declarados y
consentimientos locales: no verifican identidad ni generan firmas cualificadas,
reguladas o certificados de tiempo. No uses este flujo en trámites regulados.

## Empezar

En el Hub instalado, abre Gestión documental → Herramientas PDF e importa los
archivos. El motor PDF, PDFium y OCR se incluyen en la instalación Windows. No se
cargan modelos ni motores hasta utilizarlos. Resúmenes y conexiones siguen usando
Ollama local opcional; las operaciones PDF no necesitan Ollama.

Para probar el mismo motor desde fuentes con Python 3.12, este único comando
prepara un entorno propio y crea un almacén vacío funcional:

```text
python tools/pdf_local.py --setup --store ./local-pdf-store
```

`--setup` autoriza explícitamente descargar pypdf, Pillow y PDFium; no transmite
archivos. Se instalan en `.local/pdf-environment`. Usa un destino fuera de Git para
trabajo real. Los datos de prueba `local-pdf-store/` se ignoran. Después utiliza el
Python de ese entorno para repetir el comando sin `--setup` y añadir `--request
solicitud.json`. El archivo de solicitud contiene el protocolo siguiente:

```json
{"op":"pdf.import","paths":["/ruta/al/documento.pdf"]}
```

Las respuestas devuelven identificadores. Ejemplo de operación:

```json
{"op":"pdf.transform","documents":["identificador-devuelto"],"warningsAccepted":true,"options":{"action":"rotate","angle":90,"pages":"1,3-5"}}
```

Este arranque mínimo no instala OCR, Antiword ni LibreOffice. El paquete completo
del Hub incluye los dos primeros; consulta BUILDING.md para prepararlos desde
fuentes. LibreOffice se configura por separado si se necesita Office a PDF. No
hay instalación automática de dependencias al abrir la aplicación.

## Encontrar y abrir resultados

Cada operación deja sus resultados en el almacén local indicado en pantalla.
El primer resultado queda seleccionado y abre una vista previa cuando es PDF.
**Abrir PDF** utiliza el visor asociado del sistema; **Mostrar en carpeta** abre
su carpeta. Antes de abrir un documento administrado se verifican su hash,
disponibilidad y caducidad. La ruta completa aparece en **Opciones avanzadas**.

El botón principal lleva el nombre de la tarea; si está apagado, encima se explica qué
falta. **Más** reúne la carpeta de copias, el respaldo, la restauración y el historial.

**Guardar una copia…** permite elegir una carpeta externa. Al terminar aparece
**Última copia exportada**, con la ruta completa, **Abrir copia exportada** y
**Mostrar carpeta de exportación**. Este acceso se conserva al reiniciar
la aplicación, actualizar el listado o ver otra página. Si la copia se
movió o borró, se informa del problema y se puede exportar otra.

## Operaciones y límites

- Combinar: orden de selección de hasta 32 PDF, máximo 400 páginas en total.
- Dividir: extraer páginas en un PDF o producir uno por página seleccionada.
- Reordenar: indicar todas las páginas, una sola vez, en el orden deseado.
- Girar: 90, 180 o 270 grados, por selección de páginas.
- Comprimir: compresión de flujos sin pérdida; la opción de tamaño pequeño
  rasteriza a 100 dpi y elimina texto, formularios y enlaces. Algunos PDF ya
  comprimidos pueden crecer; compara los tamaños antes de sustituir una copia.
- Marca de agua: texto impreso; anotación: nota editable. Ninguna elimina el
  contenido debajo. La anotación puede verse de forma diferente según el visor.
- Eliminar contenido: zona rectangular en una página, seleccionada en la vista
  previa. Reconstruye **todo** el PDF con imágenes a 144 dpi y pinta la zona antes
  de escribirlas. No conserva objetos originales, textos ocultos, capas, adjuntos,
  formularios ni firmas. Máximo 50 páginas por rasterización. Verifica que la zona
  cubra todo lo sensible y revisa el resultado; el original conservado aún lo tiene.
- OCR a PDF: rasteriza y añade una capa invisible de texto buscable con posiciones
  aproximadas, español/inglés. Hasta 50 páginas. El orden de lectura y las cifras
  pueden fallar. El lector para Markdown/resúmenes admite hasta 200 páginas OCR.
- Office a PDF: LibreOffice local, perfil temporal separado, macros y contenido
  activo deshabilitados. Rechaza objetos incrustados/macros y recursos externos
  referenciados en Office XML. Fuentes, saltos y diseño pueden cambiar. No es un
  entorno de aislamiento contra vulnerabilidades de LibreOffice: utiliza una
  instalación actualizada y archivos de confianza, especialmente Office binario.

Cada archivo admite hasta 256 MB. Los workers del Hub tienen un límite de memoria
de 2 GB, progreso y cancelación. Las operaciones publican resultados registrados
al completarse; una interrupción brusca puede dejar archivos huérfanos no
registrados. No se eliminan automáticamente para evitar retirar datos del usuario.

Los PDF cifrados se rechazan: utiliza una copia desbloqueada autorizada. La revisión
informa fuentes, campos y firmas detectados, y exige aceptar los cambios posibles.
Editar un documento puede invalidar firmas previas, incluso cuando sus apariencias
se siguen viendo. No se certifica conservar todas las propiedades de un PDF.

## Consentimiento y marcas de firma

1. Selecciona un PDF, coloca los rectángulos y asigna nombres de firmantes.
2. Acepta el aviso de bajo riesgo y prepara las invitaciones.
3. Exporta el ZIP: contiene el PDF y un HTML por firmante con vistas previas,
   campos, hash del PDF, consentimiento y vencimiento de siete días.
4. Comparte manualmente el HTML correspondiente y el PDF. El Hub registra
   **preparado/exportado**, no inventa un resultado de envío o entrega por correo.
5. El destinatario revisa el PDF, declara su nombre, acepta y guarda una respuesta
   JSON sin subirla a ningún servicio. La invitación funciona en un navegador
   moderno sin servidor. El token permite responder: trátalo como dato privado.
6. Importa las respuestas. Se comprueban token, sesión, documento, campos,
   vencimiento, consentimiento y ausencia de duplicados. El reloj declarado por
   el destinatario se distingue del momento local de recepción.
7. Cuando todos respondan, sella una copia nueva con los nombres y una constancia
   JSON con SHA-256 del original y del PDF final. La sesión no admite otro sellado.

Esto no incluye correo automático, cuentas, identificación gubernamental, firma
criptográfica con certificados, firmas cualificadas ni gobierno documental
empresarial. Un token acredita acceso a una invitación; **no acredita identidad**.
Los campos son posiciones del flujo de consentimiento, no campos de certificado
AcroForm `/Sig`. Comparte paquetes sólo con las personas previstas.

## Datos, permisos y privacidad

Por defecto el almacén está dentro del perfil local de ArchaeoHub, en `pdf-store`.
La ruta completa se muestra en la pantalla y se puede elegir una carpeta vacía o
un almacén existente, incluso en una unidad propia externa. Una unidad desconectada
produce un error recuperable; el Hub no borra su registro ni busca archivos ajenos.

```text
pdf-store/
  pdf-store.json        Identificador y versión
  catalog.sqlite        Documentos, sesiones, consentimientos e historial
  originals/            Copias verificadas, sólo lectura
  outputs/              Resultados únicos, sólo lectura
  previews/             Imágenes de revisión
  invitations/          Paquetes locales privados
```

Se necesitan permisos de lectura del original y de lectura/escritura en el almacén,
carpeta de exportación y temporales del sistema. No hace falta ser administrador
para estas operaciones. El almacén no está cifrado: aplica los permisos/cifrado
que correspondan en tu sistema y respalda discos externos.

No se escribe sobre el original externo. Cada copia se verifica con SHA-256 antes
de utilizarla; un cambio de hash bloquea su procesamiento. El atributo sólo lectura
ayuda a evitar cambios accidentales; el propietario del disco puede modificarlo.
El historial tiene triggers contra UPDATE/DELETE y una cadena de hashes con fecha,
entradas, salidas y resultado de exportaciones. Detecta alteraciones dentro de la
cadena, pero no sustituye una autoridad de sellado ni detecta por sí solo que alguien
restauró una versión antigua completa de la base y sus archivos.

No hay credenciales necesarias. `.env.example` documenta ese estado; `.env` y sus
variantes privadas están ignoradas y no deben subirse a Git. Tampoco subas paquetes
de invitación, consentimientos, PDF, copias de seguridad o bases del usuario.

## Exportación, caducidad, borrado y respaldo

**Guardar una copia** escribe un archivo de nombre único fuera del almacén, sin
sobrescribir uno existente; comprueba su hash y registra el resultado.

La caducidad bloquea procesamiento, vista previa y exportación desde el almacén.
Puedes eliminar la copia caducada o conservarla para respaldo. No hay borrado
silencioso ni revocación de copias ya exportadas. Las sesiones de consentimiento
conservan su vencimiento original aunque se amplíe el del documento.

**Borrar esta copia** pide confirmación, retira sus bytes y conserva
metadatos, hash y eventos. Nunca retira el archivo externo. Tampoco borra copias
previas o resultados derivados: selecciona cada archivo que deba retirarse.

**Respaldo** admite hasta 8 GB (con margen para metadatos) y 9.997 archivos administrados por respaldo y muestra progreso. Crea un ZIP nuevo con una instantánea coherente de SQLite, documentos,
invitaciones, vistas previas y un manifiesto de hashes. Guárdalo en otro disco.
**Restaurar respaldo** exige una carpeta nueva y valida rutas, tamaño y hashes;
rechaza traversal, enlaces, duplicados (también por mayúsculas) y archivos alterados. No sobreescribe el
almacén actual. Un respaldo contiene datos y tokens privados: protégelo.

## Arquitectura y pruebas

`PdfController` mantiene la UI QML sin operaciones pesadas y utiliza QProcess para
el DocumentWorker incluido. `pdf_workbench.py` expone operaciones JSON; `pdf_store.py`
administra SQLite y archivos; `pdf_transform.py` implementa transformaciones;
`pdf_signatures.py` mantiene el consentimiento local. No se mezcla la base del
módulo con la base general del Hub. PDFium y Tesseract sólo se cargan al utilizarlos.

```text
python -m unittest discover -s tests -p "*tests.py" -v
ctest --test-dir build --output-on-failure
```

Las pruebas PDF verifican operaciones, originales, texto y píxeles de redacción,
OCR real con runtime preparado, entradas inválidas, cifrado, alteración de hashes,
bitácora, caducidad, ZIP malicioso, respaldo/restauración, cancelación y un recorrido
completo de consentimiento, sellado y exportación. Los tests que necesitan PDFium
o idiomas OCR indican una omisión explícita si no están instalados. El contrato
nativo comprueba el motor empaquetado desde C++.

Referencias técnicas: [pypdf](https://pypdf.readthedocs.io/en/stable/modules/PdfWriter.html),
[parámetros de LibreOffice](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html),
[configuración oficial de seguridad](https://github.com/LibreOffice/core/blob/master/officecfg/registry/schema/org/openoffice/Office/Common.xcs).

Los nombres largos conservan su extensión. Los PDF de versiones anteriores que
perdieron esa extensión se reconocen por cabecera; se exportan con `.pdf`. Al
abrirlos en el visor se crea una copia interna verificada con extensión correcta,
sin renombrar ni modificar el documento registrado.
