# Laboratorio: movimientos, descartes, balance y asociaciones

## Guía breve

En **Localizar y explorar** lee una etiqueta o abre una caja o un material y pulsa
**Trabajar en laboratorio…**. Marca los materiales, elige qué harás y revisa antes de
guardar. El arqueólogo a cargo se escribe una sola vez por inventario.

- **Mover:** todo el contenido de una caja o bolsa, una bolsa completa con su mismo QR, o
  sólo lo marcado. El QR de un envase fuera de uso indica adónde pasó su contenido.
- **No es material arqueológico:** decisión del arqueólogo a cargo. Pide motivo; contar
  es opcional.
- **Solicitar descarte:** el material queda apartado. Sólo se anota como realizado después
  de registrar la autorización y su documento.
- **Separar una parte:** crea otro registro con la misma procedencia; sirve para pasar
  parte de un conjunto o convertir un fragmento en artefacto.
- **Registrar algo que pasó:** análisis, préstamo, faltante, entrega, devolución, rotura,
  unión, etiqueta perdida, parte de una estructura y otras observaciones.
- **Nuevo conteo, clasificación y asociación** entre carbón, muestras, artefactos o conjuntos.
- **Bitácora** muestra y deshace pasos. **Balance** indica dónde quedó cada registro.

## Reglas

Nada se borra. `raw_data`, las respuestas y sus fotos conservan lo ingresado. Corregir
una ficha no deshace un movimiento. Los contextos distintos pueden compartir envase sin
aviso. Vacío es «sin contar», nunca cero; una salida parcial sólo se compara con lo
que se contó. El conteo, la división y la reclasificación no se permiten en registros
importados, para no alterar su fuente.

Las salidas parciales no reducen el conteo guardado: el balance las resta. Las cantidades
analíticas de Resumen y Análisis tampoco cambian al descartar. Los formularios MNCR del
Excel dejan fuera lo que salió por completo (no arqueológico, descartado, consumido o
reintegrado) y los registros enteros en análisis, en préstamo o faltantes, hasta que se anote
su regreso o aparición; **Laboratorio - Fuera** los enumera. «Dentro Art. #» sigue en blanco.

Un descarte realizado no se deshace. Los demás pasos se deshacen si nada posterior depende
de ellos. Al deshacer una separación, el registro creado queda vacío como «reintegrado».
Tras una salida parcial, la casilla de peso MNCR queda vacía y **Laboratorio - Peso por
revisar** enumera el registro hasta que se anote el nuevo peso.

El peso de la ficha original no cambia al separar; si el registro tiene `peso_g`, se divide
con lo que escriba la persona.

El flujo de autorización sigue el borrador de auditoría AI-2018-As-02 del Museo Nacional.
No se confirmó su aprobación ni su vigencia. El Hub no sustituye permisos ni actas.

## Arquitectura

`modules/inventory/inventory_lab.py` (operaciones `lab.*`) y `ui/pages/InventoryLab.qml`.
Tablas nuevas: `lab_events`, `lab_lines`, `lab_records`, `lab_containers` y `lab_links`. No se
añaden columnas y `user_version` sigue en 1. **Una compilación anterior a Laboratorio
abre el archivo pero no conoce estas tablas:** corregir allí un registro movido puede devolverlo a su envase de
ingreso y sus hojas MNCR incluirían lo descartado. Usa esta versión o una posterior.

## Pruebas

`python -m unittest discover -s tests -p 'inventory*tests.py'` (datos sintéticos).
