# ArchaeoHub 0.7.1

Rama `release/0.7.1`. La versión no cambió de número al incorporar el inventario ampliado:
una compilación anterior al 2 de diciembre de 2026 por la tarde no contiene Laboratorio
ni las capturas.

## Inventario: novedades

- Fichas de ingreso de las seis colecciones, corrección de lo ingresado, ubicación física y
  etiquetas según el MNCR ([formularios](INVENTORY_FORMS.md),
  [fichas](SPECIALIZED_INTAKE_TEMPLATES.md)).
- Localizar y explorar por QR o búsqueda, con fotografías, también HEIC
  ([guía](INVENTORY_EXPLORER.md)).
- Laboratorio: movimientos, descartes, situaciones, separación, conteos, reclasificación,
  asociaciones, reversión, bitácora y balance ([guía](INVENTORY_LAB.md)).
- Fotogrametría y RTI en la ficha del material ([guía](INVENTORY_CAPTURES.md)).

Los `.ahinv` anteriores se abren sin migración: sólo se agregan tablas. **Respaldar
inventario** copia también las capturas a `<respaldo> - capturas`; conserva juntos el
archivo y esa carpeta.

### Verificación local, 2 de diciembre de 2026 (Windows x64)

193 pruebas Python aprobadas y 1 omitida; 16 de 16 pruebas de la aplicación; aceptación
del motor empaquetado con 28 operaciones, 2 QR decodificados y 9 pantallas; capturas
guardadas, releídas y comprobadas con el motor empaquetado. Todo con datos sintéticos.
Sin comprobar: inventarios reales, modelos de varios GB, lector USB físico, impresión en
papel y uso completo en Linux. El flujo de descarte sigue un borrador (AI-2018-As-02)
cuya vigencia no se confirmó.

## Espacio arqueológico

Espacio arqueológico se integra en la barra lateral de ArchaeoHub, con registros,
mapa, tareas e intercambio de datos en la interfaz Qt Quick del Hub. Se conservan
catálogo, coordenadas, gestión documental/PDF, inventario y transcripción.
El ejecutable independiente `ArchaeoWorkspace.exe` sigue disponible al compilar.

Esta publicación contiene únicamente código, recursos de la aplicación,
documentación y pruebas. No incluye ejecutables, instaladores, proyectos del
usuario, bases arqueológicas ni pesos grandes de IA. Consulta [BUILDING.md](../BUILDING.md)
para preparar los SDK y compilar.

### Verificación local de la integración

El 1 de diciembre de 2026, el ejecutable Windows x64 de referencia pasó los seis
escenarios de `tools/verify_integrated_archaeology.py`: inicio, registros, mapa,
tareas, editor y ventana compacta. Se usaron perfiles nuevos y datos sintéticos.

La primera ejecución de las entonces 130 pruebas Python con el intérprete del sistema
registró tres fallos por diferencias de mayúsculas en rutas temporales de Windows,
cuatro errores (un enlace duro denegado y dependencias qrcode/PDFium ausentes) y
cinco omisiones por motores opcionales no preparados. Ese resultado no se presenta
como una suite completa aprobada. Los requisitos están en `requirements*.txt`.

La publicación de fuentes no certifica el instalador ni una instalación completa
en otro equipo o sistema operativo. Los límites funcionales anteriores se describen
en [ENTREGA_0.7.0.md](ENTREGA_0.7.0.md).
