# Localizar y explorar colecciones

## Guía breve

- **Localizar una caja con QR:** Inventario → Cargar inventario → **Localizar y
  explorar…**. El campo ya está listo: lee la etiqueta. El lector USB debe funcionar
  como teclado y enviar Enter. Si perdiste el campo, pulsa el icono de lectura o Ctrl+L.
- **Explorar su contenido:** entra en las bolsas de la lista. «Sólo lo que está
  directo» separa lo que no está dentro de otra bolsa.
- **Seleccionar un artefacto:** pulsa su fila o usa flechas y Enter. La ficha se abre
  al lado, o en su lugar si la ventana es estrecha.
- **Consultar sus fotografías:** pulsa la imagen. Rueda o Acercar/Alejar para ampliar,
  arrastra para moverte y usa las flechas para cambiar de foto.
- **Regresar a la caja:** flecha de volver o Alt+Izquierda. Se recuperan búsqueda,
  filtros, página, posición y ficha. También puedes pulsar la caja en «Dónde está».
- **Buscar sin lector:** escribe en el mismo campo: `caja 14`, `pozo 3207`, `AR-001`,
  `estante 3`. Las palabras se combinan y no importan mayúsculas ni tildes. Se admite
  también el código corto de 8 caracteres impreso en la hoja de etiquetas.

## Qué muestra y qué no

Todo es consulta: la conexión SQLite queda en `query_only` y las pruebas comparan las
tablas antes y después. Para corregir se abre la ficha existente; para la ubicación y
la impresión, **Etiquetas y códigos QR**.

Los conteos son **registros**, no piezas. Un registro es individual sólo si tiene número
propio y su conteo es 1 o no se registró; una cantidad nunca se convierte en objetos. La
fragmentaria se presenta como conjunto, con su desglose y peso. Vacío es «sin registrar»;
cero es cero. «Documentación pendiente» es una ayuda del Hub; no certifica la ficha.

Las fotos son las vigentes de la respuesta que creó el registro: siguen al material al
cambiar de caja. Una foto sustituida se conserva en la base y deja de mostrarse. La
ubicación es un solo texto libre; no se separa en depósito, estante y posición.

## Lectores y errores

Formato: `archaeohub:inventory:<inventory-uuid>:<label-uuid>`. Un lector con otra
distribución de teclado escribe `Ñ` o `'` en lugar de `:` y `-`; se acepta si los dos
UUID coinciden completos. Se avisa de código inexistente, de otro inventario, incompleto
o con varias lecturas juntas. Si llega otra lectura antes de responder, se muestra la
última. No se usa cámara ni se guarda un historial de lecturas.

## Arquitectura

- `ui/pages/InventoryExplorer.qml`: navegación, filtros, inspector y visor.
- `modules/inventory/InventoryExplorer.*`: puente asíncrono propio, con un canal para
  datos y otro para imágenes. No bloquea el ingreso ni crea entradas de Actividad. Una
  solicitud nueva sustituye a la anterior; plazo de 60 s y 16 MiB por respuesta.
- `modules/inventory/inventory_explorer.py`: `explore.browse`, `search`, `locate`,
  `record`, `thumbnails` y `photo`, por el mismo protocolo stdin/stdout.

No hay tablas ni columnas nuevas y `user_version` sigue en 1: la 0.7.1 abre los mismos
archivos. Se añaden, si faltan, cuatro índices (`explorer_*`) y, en un inventario que
nunca abrió formularios, las tablas y etiquetas aditivas ya existentes. La jerarquía se
lee una vez y los adjuntos se consultan por página; no hay una consulta por fila.

Páginas: 60 registros y 100 envases, todas accesibles. Fotos: se comprueba SHA-256, se
reducen a 320 o 2400 px en una carpeta temporal que se borra al cambiar de inventario o
cerrar (máximo 300 MB), hasta 80 megapíxeles. Una foto dañada no impide ver las demás.

## Límites y trabajo futuro

- HEIC/HEIF de teléfonos se muestra con su orientación, mediante pillow-heif (el mismo
  del Catálogo). El wheel incluye libheif, libde265 y x265, con licencias propias: véase
  THIRD_PARTY.md y `engine/licenses/pillow-heif`. El adjunto original no se convierte.
- Los adjuntos se cargan con las fichas existentes; aquí no se añaden.
- El módulo de fotografías del Espacio arqueológico es otra base y no se enlaza aquí.
- Movimientos, descartes y préstamos: [INVENTORY_LAB.md](INVENTORY_LAB.md).
- Fotogrametría y RTI: [INVENTORY_CAPTURES.md](INVENTORY_CAPTURES.md).
- Futuro: auditoría de estantes por lectura y conservación. No se incluyen.

## Pruebas

```powershell
python -m unittest discover -s tests -p 'inventory*tests.py' -v
python tools/build_inventory_engine.py
python -m pip install --only-binary=:all: zxing-cpp==3.1.1
python tools/verify_inventory_forms.py --payload <paquete> --workdir <carpeta nueva>
```

`zxing-cpp` sólo sirve para verificar; no se incluye en el programa.

`native_controller_tests inventoryExplorerReadsWithoutBlockingEntry` usa el motor
empaquetado. `ArchaeoHub --smoke-test --inventory-open <sintético> --inventory-explore
<código>` simula el lector tecla por tecla; `--inventory-explore-photo` abre el visor y
`--inventory-explore-flow` recorre ficha, caja, filtro, regreso y actualización.
