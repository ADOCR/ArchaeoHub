# Inventario de materiales

Este documento describe el modelo de datos, la importación y la exportación. El uso diario
está en [formularios y etiquetas](INVENTORY_FORMS.md),
[localizar y explorar](INVENTORY_EXPLORER.md), [Laboratorio](INVENTORY_LAB.md) y
[fotogrametría y RTI](INVENTORY_CAPTURES.md).

Módulo nativo QML/C++ con dominio Python privado SQLite/openpyxl. Se carga al usarlo,
sin otro Python instalado y sin importar código de los scripts históricos. Su base
`.ahinv` es independiente de `workbench.sqlite` y no está dentro de la instalación.

## Comportamiento conservado

El diccionario aportado y el inventario normalizado de 14/10/2026 son la referencia.
Importación JSON (`inv_headers` + `inventario`, o filas objeto), CSV UTF-8 o XLSX
(hoja Inventario/Registros, encabezados normalizados, valores sin fórmulas).
No interpreta otra vez el lenguaje libre de laboratorio ni procesa directamente
libros crudos con títulos/encabezados distintos. Los originales se conservan.

Antes de confirmar: muestra registros, cantidad analizable, excluidos, discrepancias,
duplicados y colisiones. Verifica SHA256 al aplicar; una fuente repetida o ID repetido
aborta toda la transacción. Cada fila conserva todos sus campos y una copia cruda,
hoja/fila fuente, ruta/hash del archivo y fecha de importación. No se reclasifican
automáticamente artefactos, muestras o colecciones MNCR a partir de una abreviatura.

`q_arc` Arcilla; `q_arc_coc` Arcilla cocida; `q_cer` Cerámica; `q_ind` Indeterminado;
`q_lit` Lítica; `q_const` Material constructivo; `q_muestra` Muestra; `q_vidrio` Vidrio.
`n_*` son cantidades descritas/asignadas por subtipo. No sumar como verificadas sin
aplicar `usar_analisis`; los duplicados tampoco se suman. `Ind.` del manual MNCR
significa individuo y no debe confundirse con `q_ind`.

Cantidad original, desglose, diferencia y cantidad analizable son distintos. Vacío
no es cero. Un ingreso nuevo con desglose explícito diferente del original queda
pendiente y excluido; el desglose declarado se conserva. Un desglose explícito sin
cantidad original puede producir cantidad derivada, con estado que lo identifica.
No se adivinan conteos desde comentarios. Las unidades de peso de colecciones
especializadas no se deben mezclar con conteos de piezas.

Niveles combinados se conservan juntos. No se infieren profundidades: 20 cm para
pozos y 10 cm para trincheras correspondían al proyecto histórico, no a una regla
global. Coordenadas y altitud se conservan con sus campos de procedencia; no se
inventa datum vertical ni georreferencia faltante.

## Estructura y uso

Metadata de proyecto/sitio, fuentes, contextos, envases jerárquicos, registros,
materiales en formato largo y auditoría de ingreso. PK/FK y transacciones SQLite;
`application_id` y `user_version` rechazan bases ajenas/futuras. Envases se cuentan
por ID jerárquico distinto, separados de piezas; números con ceros iniciales se
conservan como texto. No contar un total de bolsitas repetido en varias filas.

UI: Nuevo/Cargar inventario, revisar/importar tabla, ingreso fragmentario por
contexto/caja/bolsa/bolsita, búsqueda, filtro de excluidos, paginación de 100 filas,
detalle completo, export CSV/XLSX. Los pendientes importados se inspeccionan y
exportan; un registro importado se corrige en su fuente. Los registros ingresados en el
Hub se corrigen con historial. No hay borrado: los traslados y descartes se registran
en Laboratorio.

Cada fila empieza por el número o la descripción del material; si no tiene, por su contexto
(sólo las unidades registradas). El identificador de una tabla importada se muestra; el que
genera el programa queda en el detalle. Con un inventario abierto, Nuevo, Cargar, Importar y
Exportar están en el botón «Inventario». En las fichas, Guardar está junto a Cerrar y no cierra.

Excel: Resumen, Análisis por operación/pozo/nivel, Inventario completo, Pendientes,
Procedencia, Proyecto, formularios MNCR y, si hay datos, Laboratorio y Capturas. CSV conserva todos los campos; valores
complejos se serializan como JSON. Texto con prefijos de fórmula se neutraliza;
números permanecen numéricos. No sustituye archivos existentes. Cancelación antes
de commit/publicación conserva datos; no se certifica recuperación ante cortes de
energía o desconexión física. Un cierre forzado puede dejar una reserva de export
vacía: no se identifica como exportación terminada.

## Bitácora de Rescate Arqueológico (BRA)

En la rama de desarrollo posterior a 0.7.1 un registro ingresado en el Hub puede citar
su hoja foliada de la bitácora: folio (entero desde 1) y, opcionalmente, línea o líneas
(`12`, `12-14` o `12, 15`). Una línea sin folio se rechaza. Ambos datos son opcionales,
no forman parte del contexto arqueológico y se corrigen con historial.

El explorador muestra la cita en la procedencia. Buscar `BRA 3/12` encuentra el folio 3,
línea 12; `BRA 3` encuentra todo el folio 3. Si algún registro cita la BRA, el Excel
agrega la hoja `Bitácora BRA`, ordenada por folio y línea, y tras ellos sigue el orden de cada
renglón (procedimiento de fiscalización 7.3.4): número de bien o muestra, tipo de material,
descripción breve, procedencia y fecha de recolección. El tipo de material de la
fragmentaria son las categorías contadas y en las demás, la colección. Muestra los datos
actuales: tras un reajuste, el número difiere del escrito a mano. Los formularios oficiales del
MNCR no cambian (no tienen esa casilla) y las etiquetas tampoco. El Hub no genera
códigos de lote ni comprueba la cita contra la bitácora física. Los valores que lleguen
en una tabla importada con esas columnas (`bra_folio`, `bra_linea`) se conservan sin validar.

## Número de artefacto del sitio

En la rama de desarrollo posterior a 0.7.1, **N.º de artefacto…** guarda el número inicial
que entrega el MNCR (manual 2016, p.33, norma 5) y cómo se recibió. Cada inventario es de un
sitio. Aplica sólo a la colección Artefactos; las demás conservan su numeración propia. Sin
serie guardada todo funciona como antes.

Con la serie activa, un número nuevo o cambiado debe ser un entero desde el inicial que no
tenga otro artefacto. Un artefacto hallado dentro de otro lleva además una letra (50a, 50b;
manual 2016, Anexo 2); no adelanta el siguiente si su número base ya está contado, y al
reajustar cambia junto con él (si alguno del grupo no puede cambiar, no cambia ninguno).
La casilla `Dentro Art. #` sigue sin llenarse. Se comprueba en las fichas, las correcciones y los pasos de laboratorio;
no se propone de nuevo un número ya usado, aunque se pueden usar a mano los saltos libres.
El siguiente propuesto no retrocede salvo al reajustar la serie: un número mal tecleado muy
alto lo adelanta, y en ese caso se escribe a mano el que corresponde. Lo ya guardado y lo importado no se rechaza ni se cambia; la pantalla informa los
repetidos, los que no son enteros y los anteriores al inicio. El número no se llena solo.

**Reajuste antes de una entrega:** corre toda la serie lo mismo para que empiece en otro
número y conserva los saltos. Muestra la lista antes de aplicar y se detiene si algún número
chocaría. No cambian lo entregado, apartado o descartado, lo importado ni lo que no tiene
un número de artefacto válido. Queda en la bitácora de laboratorio (se puede deshacer) y en la hoja
`Numeración - Reajustes` del Excel. Las respuestas de ficha conservan lo ingresado. Los QR no
cambian; las marcas en las piezas, las etiquetas impresas y los nombres de fotos o carpetas
fuera del programa hay que revisarlos a mano.

La app no fusiona inventarios de dos equipos: cada uno reajusta el suyo.

## MNCR

Manual: *Manual de normas y procedimientos para el tratamiento y el manejo de las
colecciones arqueológicas con contexto* (MNCR, marzo 2016, ISBN 978-9977-972-37-4),
pp.55–58 y Anexos 2–8. Seis formularios separados (Etapa III.A, p.56): fragmentarias,
artefactuales, restos óseos humanos, fauna vertebrada e invertebrada, muestras
botánicas y muestras de carbón vegetal. El manual (p.55, norma 2) prohíbe agregar o
quitar casillas de estos formularios porque alimentan las bases de datos del MNCR.

`export()` (`modules/inventory/inventory_worker.py`, `MNCR_FORMS`) genera una hoja
por colección con las columnas de su Anexo correspondiente, transcritas del manual
en el mismo orden: `Anexo 3→fragmentaria, 4→artefactos, 5→humanos, 6→fauna,
7→botanica, 8→carbon`. Cada registro se clasifica por su campo `collection_type`
(ya existente); un registro `pendiente` no aparece en ninguna hoja MNCR. Sólo se
autocompletan los campos que el Hub registra sin ambigüedad: operación, pozo o
trinchera, nivel, profundidad (como rango si desde y hasta difieren), caja, código
de sitio (Clave), nombre del proyecto, observaciones de laboratorio y, desde las
cinco plantillas de ingreso especializado (`resources/form-templates/*-intake.json`,
ver [SPECIALIZED_INTAKE_TEMPLATES.md](SPECIALIZED_INTAKE_TEMPLATES.md)), número de
espécimen, descripción, clasificación, nombre científico/común, sexo, edad
estimada, peso y radiometría (Sí/No) cuando se capturaron por esa vía. Las
casillas de material, naturaleza, partes anatómicas y clase se marcan con `X` por
presencia (manual 2016, pp.56-57; `inventory_marks.py`), nunca con cantidades. En
fragmentaria, `Cer.`, `Lít.` y `Vd.` salen de lo contado mayor que cero; adobe, metal,
loza y «Otros» sólo si se anotaron en la ficha («Arcilla» no se asume adobe). Las demás
salen de las casillas de la ficha de su colección. Sin marca no significa «ausente».
`Año` y `Excavación` (dd/mm/aaaa) salen de la fecha de recolección e `Investigador`, del
arqueólogo a cargo guardado en el inventario. La hoja `MNCR - Por revisar` lista caja,
fecha, número o marcas faltantes; es una ayuda del Hub, no un requisito oficial, y no
bloquea nada. Al separar una parte en laboratorio, sus marcas se vuelven a anotar. Las
fichas ya guardadas dentro de un inventario no ganan las casillas solas: ver «Actualizar
una ficha guardada».
Una hoja `MNCR -
Correspondencia` conecta cada fila exportada con su registro del Hub, fuera de las
hojas oficiales para no agregarles una columna.

Las abreviaturas de la sección "Información contextual" (Coord., Sc., Pc., C.,
Op., Subop., Sd., Pt., Pz., Cd., Tr., Est., M., B., Bas., Con., Fg., Hn., Cem.,
RF., RC.) están definidas en el Anexo 2 del manual (Coordenadas, Sector, Parcela,
Canal, Operación, Suboperación, Sondeo, Punteo, Pozo, Cuadro, Trinchera,
Estructura, Montículo, Basamento, Basurero, Conchero, Fogón, Hornilla-horno,
Cementerio, Rasgo Funerario, Rasgo Cultural). En la rama de desarrollo posterior a
0.7.1 cada uno, salvo Coordenadas, tiene su propio campo de texto, opcional y
combinable con los demás (`UNIT_FIELDS` en `inventory_worker.py`), y llena su casilla
oficial sin agregar ni quitar columnas. Coord. y "Dentro Art. #" siguen vacías. Las
categorías del Anexo 2 sin casilla propia (Estrato, Piso, Perfil, Relleno, etc.) no
tienen campo. Los campos nuevos sólo distinguen contextos cuando tienen valor, así que
los ya guardados sin ellos no cambian. Excepción: un registro importado cuya tabla ya
traía columnas con esos nombres recibe su contexto propio la próxima vez que laboratorio
lo modifica. El resumen por operación, pozo y nivel todavía no separa por
cuadro, y el explorador no filtra por cuadro (sí lo busca como texto).

Esto prepara datos con el formato de columnas verificado contra el manual; no
genera una imitación visual de las hojas de cálculo originales del MNCR (bordes,
combinación de celdas, tipo de letra) ni certifica conformidad de recepción: el
MNCR revisa y valida cada entrega. Pendiente: Coordenadas, "Dentro Art. #", la casilla
"Otro" de la información contextual, las fechas de inventario y análisis, Registrador,
Analista, Nombre del monumento y la revisión por el MNCR.

## Actualizar una ficha guardada

Cuando una ficha incluida cambia, la copia guardada en un inventario muestra un aviso con el
botón «Ver cambios de la ficha…». La vista previa lista lo que se agrega, lo que se pone al día y lo
que no cabe; sólo «Actualizar ficha» escribe, y sube la versión de la plantilla
(`inventory_upgrade.py`, operación `forms.upgrade`).

- Se agregan campos; no se quita ni reordena ninguno. Un campo incluido que se había
  borrado a mano vuelve a proponerse.
- Textos, opciones o vínculos cambian sólo si siguen idénticos a una versión anterior
  publicada; lo editado a mano se respeta.
- Si el resultado pasaría de 64 campos no se cambia nada.
- Las respuestas ya guardadas conservan su versión: al corregirlas no aparecen los campos
  nuevos.
