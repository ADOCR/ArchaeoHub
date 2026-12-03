# Fotogrametría y RTI en la ficha del material

En **Inventario › Localizar y explorar**, la ficha de cada material incluye **Fotogrametría
y RTI**. Un material puede tener varias capturas. Se ofrece en todas las colecciones.

## Agregar

1. Pulsa **Agregar fotogrametría** o **Agregar RTI**.
2. Completa los datos conocidos; ninguno es obligatorio.
3. Elige la carpeta completa, para conservar el modelo con sus texturas o el RTI con sus
   fotografías, o archivos sueltos. Guarda.

Los archivos se copian a `<inventario> - capturas`, junto al archivo `.ahinv`. Cada copia se
relee y se compara por SHA-256. Los originales no se mueven, modifican ni borran. Para
respaldar o trasladar el inventario, lleva juntos el `.ahinv` y esa carpeta.

**Respaldar inventario** crea el `.ahinv` y su propia carpeta `<respaldo> - capturas`, con
todas las capturas registradas, también las retiradas, releídas y comparadas. Si un archivo
falta o cambió, respalda lo demás y lo avisa. Los archivos puestos a mano en la carpeta, sin
registrarlos en una ficha, no se copian.

- Lo guardado no se reemplaza. Si un nombre se repite con otro contenido, el lote completo
  queda en una subcarpeta `v2`, `v3`… Los archivos iguales no se repiten.
- Si un archivo guardado falta en el disco, volver a agregarlo lo repone.
- Cancelar o un error retira sólo lo que esa operación había copiado.
- Se rechazan enlaces, más de 5.000 archivos por operación y rutas de más de 250 caracteres.
- **Retirar** pide un motivo, no borra del disco y se puede recuperar.

## Consultar

- **Abrir modelo / Abrir RTI** usa el programa instalado para ese formato. ArchaeoHub no
  incluye visor 3D ni RTI y no ejecuta reconstrucciones. Sólo abre formatos de consulta; para
  los demás usa **Abrir carpeta**.
- La ficha avisa si falta un archivo o cambió de tamaño. **Comprobar archivos** relee todo.
- La miniatura es una imagen de la captura; se puede elegir otra.
- El filtro **3D/RTI** encuentra materiales con fotogrametría, con RTI o sin ninguna.
- Excel agrega `Capturas - 3D y RTI` y `Capturas - Archivos`, sin cambiar los formularios MNCR.

## Límites

Las capturas del Espacio arqueológico no se enlazan todavía con el inventario. La
comprobación indica si un archivo cambió; no certifica la exactitud métrica del modelo.

## Implementación

`modules/inventory/inventory_captures.py` (`captures.save`, `captures.verify`,
`captures.cover`, `captures.retire`), tablas aditivas `capture_sets`, `capture_files`,
`capture_events` y `capture_folder`; `ui/pages/InventoryCaptures.qml`;
`tests/inventory_captures_tests.py`.
