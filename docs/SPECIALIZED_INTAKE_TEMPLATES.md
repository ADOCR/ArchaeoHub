# Plantillas de ingreso especializado (Anexos 4-8 del MNCR)

Cinco plantillas importables en `resources/form-templates/`:
`artefactos-intake.json`, `humanos-intake.json`, `fauna-intake.json`,
`botanica-intake.json`, `carbon-intake.json`. Cierran, para cada una de las
cinco colecciones que hasta ahora no tenían dónde registrarse en el Hub
(ver [INVENTORY.md](INVENTORY.md)), el mismo vacío que ya resolvía
[MATERIAL_INTAKE_TEMPLATE.md](MATERIAL_INTAKE_TEMPLATE.md) para fragmentaria:
una ficha digital que crea el registro con la colección correcta, en vez de
depender de que cada ingreso se edite a mano en la tabla general.

## Abrir desde «Ingresar material…»

**Inventario → Ingresar material…** muestra las seis colecciones del MNCR y abre
la ficha elegida. Si el inventario aún no la tiene, la agrega desde las
incluidas en el programa; si ya existe, usa esa misma, con los cambios que le
hayas hecho. Una ficha archivada se abre sin permitir guardar hasta reactivarla.

## Importar

Igual que la plantilla de fragmentaria: **Formularios y QR → Formularios →
Importar plantilla…**, elige el JSON de la colección correspondiente y
completa la ficha. El primer campo, **Colección MNCR**, está fijo a esa
colección (una sola opción) para que el registro nunca se cree por error
como fragmentaria ni se mezcle entre colecciones.

## Qué llena cada ficha

Las siete secciones de procedencia, envases y verificación documental son
idénticas a la ficha de fragmentaria (operación, pozo/trinchera/unidad,
contexto, nivel, profundidad, caja/bolsa/bolsita). Lo específico de cada
colección es sólo lo que el manual MNCR 2016 (Anexos 4-8) define sin
ambigüedad como un dato propio del espécimen, no una marca de material o
de parte anatómica:

| Colección | Campos específicos vinculados | Columna oficial que llenan |
|---|---|---|
| Artefactos (Anexo 4) | Número de artefacto, descripción general, clasificación | N° Art., Descripción general, Clasificación |
| Restos óseos humanos (Anexo 5) | Número de registro, número de individuo, sexo, edad estimada | N°. MH., N°. Ind., Sexo, Edad |
| Fauna (Anexo 6) | Número de registro, nombre científico, nombre común | N°. MF, Científico, Común |
| Botánica (Anexo 7) | Número de registro, descripción, peso en gramos, nombre científico/común | N° MFl., Descripción general, Peso (gr.), Científico, Común |
| Carbón vegetal (Anexo 8) | Número de campo, número de laboratorio, descripción, peso, radiometría (Sí/No/Pendiente) y resultados | N°. MC14 (Campo/Laboratorio), Descripción general, Peso (gr.), Radiometría (Sí)/(No), Resultados |

Cada campo específico tiene un textarea de observaciones sin vincular para
las casillas que el manual exige marcar por parte anatómica o por material
presente (cráneo, dentales, extremidades, Cer./Lit./Co./Fa./Au/Cu/Gn/Md./Vi.,
Pez/Anfibio/Reptil/Ave/Mamífero/Concha, etc.): su significado exacto —marca
de presencia o conteo— no se fijó a partir del manual con la certeza que
exige no adivinar datos institucionales, así que siguen en blanco en la
exportación MNCR y se completan a mano, con la observación como referencia.
Esto no cambió respecto a `MNCR_FORMS` en `inventory_worker.py`: sólo se
amplió qué puede llegar sin ambigüedad desde una ficha.

## Radiometría (carbón)

`Radiometría` tiene tres opciones: **Sí**, **No** y **Pendiente**. Sólo con
**Sí** se habilita **Resultados** y la hoja Anexo 8 marca `X` en
"Radiometría (Sí)"; con **No** marca `X` en "Radiometría (No)"; con
**Pendiente** ambas casillas quedan vacías hasta que exista el resultado.
No se infiere un resultado a partir de la ausencia de respuesta.

## Arquitectura

Cada plantilla usa `createMaterial: true` y vincula su primer campo
(`Colección MNCR`) a `collection_type`: una lista de una sola opción,
obligatoria y sin condición (el motor en `inventory_forms.py` lo exige para
esta vinculación, igual que ya exigía una Operación obligatoria y sin
condición). Los campos específicos usan nombres de vinculación nuevos
(`numero_especimen`, `numero_individuo`, `sexo`, `edad_estimada`,
`descripcion_especimen`, `clasificacion_especimen`, `nombre_cientifico`,
`nombre_comun`, `peso_g`, `radiometria`, `resultados_radiometria`),
reutilizables entre colecciones porque cada formulario sólo exporta a su
propia hoja; no hay mezcla posible entre, por ejemplo, el número de
artefacto de una entrada de Artefactos y el número de individuo de una de
Restos óseos humanos. `docs/INVENTORY.md` y `tests/inventory_tests.py`
documentan y prueban el enrutamiento por colección.

## Tipos de unidad (rama de desarrollo posterior a 0.7.1)

«Cuadro» es un tipo de unidad más y pide su identificador (por ejemplo N40E20).
Sector, Suboperación, Estructura, Rasgo cultural y Rasgo funerario son campos
opcionales aparte, porque pueden darse a la vez. Los demás tipos del Anexo 2 se
agregan desde el editor de fichas. Una ficha ya guardada dentro de un inventario no
cambia sola: la versión nueva llega a los inventarios que todavía no la tienen, o al
importar el JSON como ficha propia.

## Bitácora de Rescate (rama de desarrollo posterior a 0.7.1)

Las fichas incluyen dos campos opcionales: folio y línea(s) de la BRA. No llenan ninguna
columna oficial; ver [INVENTORY.md](INVENTORY.md). Como con los tipos de unidad, una
ficha ya guardada dentro de un inventario no cambia sola.

## Pendiente

Las marcas de material y de parte anatómica por casilla (ver tabla arriba),
Coordenadas y "Dentro Art. #" siguen fuera. Ampliarlas requiere volver a verificar
contra el manual qué significa cada casilla,
no inferirlo.
