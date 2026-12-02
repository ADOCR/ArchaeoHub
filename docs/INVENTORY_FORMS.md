# Formularios y etiquetas de inventario

## Uso

En **Inventario → Cargar inventario → Formularios y QR**, crea una plantilla,
define sus campos y guarda una respuesta. También puedes iniciar un inventario
nuevo. El motor está incluido: no requiere servidor, Node ni cuentas externas.

Tipos: texto corto/largo, correo, número, lista, opciones exclusivas, casilla y
adjunto. Permite campos obligatorios, reordenación y visibilidad condicionada a
una opción o casilla anterior. Las condiciones no ejecutan código. Una casilla
obligatoria requiere aceptación explícita. El motor valida todos los valores.

Para crear materiales con cada respuesta, activa esa opción y vincula los campos
al inventario. **Operación debe ser obligatoria y no condicional.** Vincula las
cantidades a sus categorías explícitas; los vacíos siguen siendo desconocidos,
no cero. Se mantienen las reglas de discrepancias y exclusión del análisis.
Una ficha independiente no modifica los conteos del inventario.

Las respuestas se pueden buscar, ordenar por fecha, consultar y exportar a
CSV/XLSX. La exportación incluye todas las respuestas del formulario, incluso
versiones anteriores; no sólo la página o filtro visible. Los adjuntos se
exportan aparte. Los valores que podrían ser fórmulas se exportan como texto.

## Etiquetas y ubicación

Materiales y envases reciben UUID persistentes. El QR contiene:
`archaeohub:inventory:<inventory-uuid>:<label-uuid>`. No incluye rutas, datos
personales, coordenadas ni cantidades. El UUID del inventario evita confusiones
entre archivos de proyectos diferentes.

En **Envases y QR**, selecciona la caja o bolsa, registra depósito/estante/posición
y exporta PNG, SVG o una hoja HTML imprimible autocontenida. Puedes exportar todas
las etiquetas de la página actual para imprimirlas. La ubicación se hereda del
envase más cercano: una bolsita sin ubicación propia usa la de su bolsa o caja.
Consultar una caja incluye los materiales de sus descendientes.

Pega el código o usa un lector USB configurado como teclado en **Localizar**.
El lector debe transmitir el texto y Enter. No hay cámara ni seguimiento de
escaneos. Un teléfono puede leer el texto; esta versión no publica un sitio web
ni registra un protocolo que abra el Hub. Se consulta con el inventario abierto.

Los colores conservan módulos oscuros, fondo claro, contraste mínimo 4,5:1 y
margen de cuatro módulos. Comprueba una etiqueta impresa antes de producir un
lote. No se superponen logos ni se modifica el patrón de búsqueda del código.
Mover/copiar `.ahinv` conserva las etiquetas; las copias son respaldos del mismo
inventario, no proyectos nuevos ni archivos que puedan sincronizarse solos.
Cambiar el estante no exige reimprimir: se actualiza la ubicación en la base.

### Etiquetas según el MNCR

**Envases y QR → Imprimir según el MNCR** genera PDF carta a 300 ppp con Arial
(`modules/inventory/inventory_labels.py`). Manual MNCR 2016:

- **Cajas** (p. 55 y 61, Figura 20): encabezado Arial 14 negrita, cuerpo Arial 11;
  incluye contexto y bienes. Materia prima de artefactos: línea para llenar a mano.
- **Bolsas y muestras** (p. 25-27, Figura 3): tarjeta de 10 x 5,5 cm. Por defecto en
  blanco, con guía para escribir con marcador indeleble, porque el manual no
  recomienda imprimirlas. El número encerrado de la Figura 3A no se llena: el manual
  no define qué representa.
- **Empaque individual** (p. 55 y 62, Figura 23): encabezado Arial 20 negrita.

El QR va fuera del cuadro oficial. La arcilla, el material constructivo y las
muestras se rotulan «otro»; no se equiparan con «adobe». La etiqueta de monumentos
varios por provincia (Figura 21) no se genera: el inventario es de un monumento.

## Arquitectura y datos

Frontend `ui/pages/InventoryForms.qml`, puente asíncrono `InventoryController` y
dominio `modules/inventory/inventory_forms.py`, cargado bajo demanda en el motor.
Protocolo `forms.*`/`labels.*` por stdin/stdout, sin HTTP. Usa
[python-qrcode 8.2](https://pypi.org/project/qrcode/8.2/) y Pillow con sus avisos.

Tablas aditivas en el mismo SQLite `.ahinv`: `form_templates`, `form_responses`,
`form_attachments`, `inventory_labels`, `container_locations` y `form_events`.
Cada respuesta conserva su esquema y versión. Editar tiene control de revisión;
archivar impide ingresos nuevos y conserva los anteriores. Las plantillas JSON
permiten intercambio, sin respuestas ni adjuntos. Su slug no cambia al editar.

Los adjuntos se copian como BLOB con nombre y SHA-256; no se ejecutan ni abren.
No dependen de carpetas `uploads/`, ni se registra su ruta local en la respuesta.
Material, respuesta y adjuntos se guardan en una transacción. Un error revierte
el ingreso completo. El historial local no protege contra el dueño del archivo.

### Corregir lo ingresado

Desde **Respuestas → (ficha) → Corregir…** o desde la lista de materiales →
**Corregir…**. Se usan los campos de la versión con que se guardó. El registro y
su etiqueta conservan su identidad; los valores anteriores quedan en
`form_events` (`response.amend`) y `audit` (`update`), y los adjuntos sustituidos
se conservan en la base. Un registro importado de una tabla no se corrige aquí.

La ubicación física puede anotarse al ingresar o corregir. Se guarda en el envase
más cercano que ya la tenga o, si no hay, en el exterior (la caja).

## Permisos, respaldo y límites

Se leen archivos seleccionados y se escribe el inventario elegido. No se
sustituyen originales ni exportaciones existentes. **Respaldar inventario** usa
SQLite Backup: incluye fichas, adjuntos, etiquetas, ubicaciones y registros.
Para restaurar, carga la copia `.ahinv`. Guarda otro respaldo en otra unidad y
comprueba que abre. La base no está cifrada: usa permisos/cifrado del sistema.

Límites: 100 plantillas, 64 campos/plantilla, 100 opciones/lista, 64 KiB de valores
por respuesta, 100.000 respuestas, 25 respuestas/página, 100 etiquetas/página,
200 etiquetas/hoja, 10 MiB/adjunto, 8 adjuntos y 20 MiB/respuesta. El contenido de
un envase muestra hasta 100 materiales e indica si hay más. Hay cancelación.

No hay enlaces públicos, SMTP, webhooks, redirecciones HTTP ni analítica: requieren
un servicio y una política de exposición distintos del modo local. Tampoco pagos,
cuentas, equipos, galería de plantillas ni certificaciones. No se certifica un
formato oficial MNCR. Estos prompts se adaptan al Hub existente, sin replicar sus
stacks web contradictorios ni crear una segunda aplicación.

## Desarrollo y pruebas

Con Python 3.12 y los SDK de BUILDING.md preparados:

```powershell
python -m pip install -r requirements.txt -r requirements-build.txt
python -m unittest discover -s tests -p 'inventory*tests.py' -v
python tools/build_inventory_engine.py
./tools/build_windows.ps1
```

El usuario inicia con el Hub instalado y crea/carga el inventario. No requiere
secretos ni APIs. `.env.example` conserva las opciones del resto del proyecto.
No agregues archivos arqueológicos ni `.ahinv` a Git.

`tools/verify_inventory_forms.py` comprueba el motor congelado con datos
sintéticos y PATH de Windows sin Python. Para contrastar los QR usa sólo en QA
`zxing-cpp==3.1.1`, no añadido al runtime. Su
[API oficial](https://github.com/zxing-cpp/zxing-cpp/blob/master/wrappers/python/README.md)
admite imágenes Pillow para decodificar.

## Colores y selección de etiquetas

El color del código y del fondo se elige con muestras visuales o un selector
personalizado. El código debe ser más oscuro que el fondo y mantener contraste
mínimo 4,5:1; una combinación inválida deja disponible la selección del envase,
pero bloquea la exportación hasta corregirla. Restablecer recupera colores legibles.
Los mismos colores se aplican al PNG, SVG y las hojas imprimibles.

La plantilla de ingreso de material fragmentario incluida en
`resources/form-templates/` tiene su guía en
[MATERIAL_INTAKE_TEMPLATE.md](MATERIAL_INTAKE_TEMPLATE.md). Las cinco plantillas
de ingreso especializado (artefactos, restos óseos humanos, fauna, botánica y
carbón vegetal) tienen su guía en
[SPECIALIZED_INTAKE_TEMPLATES.md](SPECIALIZED_INTAKE_TEMPLATES.md).
