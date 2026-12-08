# Plantilla de ingreso de material fragmentario

Plantilla importable: `resources/form-templates/material-intake.json`.
Compatible con Formularios y QR de ArchaeoHub 0.6.1 y posteriores que conserven
el esquema 1. Un ingreso corresponde a **un conjunto de material, una procedencia
y un envase final identificable**, dentro del inventario abierto.

## Importar

1. Abre o crea el inventario del proyecto y sitio correctos.
2. Entra en **Formularios y QR → Formularios → Importar plantilla…**.
3. Selecciona el JSON. Aparecerá **Ingreso de material fragmentario · campo y laboratorio**.
4. Completa la ficha y guarda la respuesta. El material queda vinculado al inventario.
5. En **Envases y QR**, registra depósito/estante/posición y exporta las etiquetas.

Proyecto y código del sitio pertenecen al inventario: la ficha no los vuelve a
pedir. La fecha/hora del ingreso se registra automáticamente. La fecha opcional
que completas es la de recolección, en formato AAAA-MM-DD.

## Contenido de la ficha

| Bloque | Información |
|---|---|
| Ingreso | Responsable, referencia de campo, fecha de recolección, procedencia inmediata y traslado. |
| Procedencia arqueológica | Operación, tipo de unidad, pozo/cuadro/trinchera/unidad, sector, suboperación, estructura, rasgos, contexto, nivel y profundidad desde/hasta en centímetros. |
| Verificación documental | Cotejo con el registro de campo y detalle obligatorio de información pendiente. |
| Envases | Caja, bolsa grande y bolsita; embalaje y coincidencia de etiquetas. |
| Cantidades | Total declarado y conteo explícito de arcilla, arcilla cocida, cerámica, indeterminado, lítica, constructivo, muestras y vidrio. |
| Descripción | Características observables y peso medido opcional en gramos. |
| Laboratorio y conservación | Intervenciones documentadas, alteraciones observadas, precauciones y comentarios. |
| Trazabilidad y respaldo | Persona que entrega, responsable del conteo, tres adjuntos opcionales y revisión final. |

Los campos de pozo, cuadro, trinchera o unidad aparecen según el tipo elegido. Si el
embalaje, las etiquetas, la procedencia o la conservación requieren revisión,
aparece una descripción obligatoria de la incidencia. Registrar observaciones
no equivale a una evaluación especializada ni prescribe tratamientos.

La ficha también pide, de forma opcional, el folio y la línea o líneas de la Bitácora de
Rescate Arqueológico (BRA); ver [INVENTORY.md](INVENTORY.md).

## Regla para cantidades

- **Completo y verificado:** introduce los conteos finales por material y confirma
  su revisión. Cada cantidad debe ser un entero no negativo.
- **Pendiente de completar:** documenta el motivo y los avances en el campo de
  observaciones. Los conteos parciales no se transfieren a los campos analíticos.
- Deja el **total declarado** vacío si la etiqueta no lo indica. No copies en ese
  campo un total calculado como si fuera el dato original.
- `0` significa ausencia contada; vacío significa no determinado. Si está completo,
  introduce al menos una categoría contada. El Hub no inventa cantidades faltantes.
- Si el total declarado difiere del desglose, el registro se conserva pero su
  cantidad queda excluida del análisis hasta que se revise.
- Cantidad cuenta material, no envases. Las bolsas se identifican por sus códigos;
  el inventario cuenta envases distintos. Una muestra cuenta como unidad de muestra,
  nunca como gramos ni automáticamente como una bolsita.

Ejemplo: 10 fragmentos cerámicos y 2 líticos, etiqueta con total 12 → cantidad
analizable 12. Si sólo se revisaron 5 fragmentos de un conjunto aún sin terminar,
selecciona **Pendiente de completar** y describe ese avance; no lo presentes como
el conteo final.

## Envases, datos complementarios y alcance

La caja es obligatoria. Usa el identificador real del envase, incluido uno de
recepción temporal si ya existe. Bolsa grande y bolsita son opcionales: déjalas
vacías cuando no existan. No uses `0` para simular un envase ausente. Una fila no
debe representar varias bolsitas con procedencias diferentes.

Los campos vinculados alimentan el registro y las estadísticas del inventario.
Responsables, incidencias, peso, descripciones y adjuntos permanecen en la respuesta
vinculada y su exportación CSV/Excel. Peso y controles documentales no modifican
automáticamente los cálculos del inventario. Para exportar la ficha completa,
usa **Respuestas → Exportar**, además de la tabla general del inventario cuando
la necesites.

Los adjuntos admiten hasta 10 MiB cada uno y 20 MiB entre todos. No son obligatorios;
puedes adjuntar ficha de campo, foto del conjunto y foto de etiqueta. Los archivos
originales se conservan. Para respaldar todo, usa **Respaldar inventario**.

Esta ficha está diseñada para material fragmentario. No sustituye fichas
especializadas de artefactos, restos humanos o colecciones biológicas, ni una
plantilla oficial de recepción del MNCR. No reclasifica materiales automáticamente.

## Marcas del Anexo 3 (desarrollo posterior a 0.7.1)

La ficha permite anotar la presencia de adobe, metal, loza y «Otros», que el Excel del
MNCR escribe en su casilla. Cerámica, lítica y vidrio se marcan solos cuando lo contado
es mayor que cero. Ver [INVENTORY.md](INVENTORY.md).
