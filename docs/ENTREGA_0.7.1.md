# ArchaeoHub 0.7.1 — fuentes

Espacio arqueológico se integra en la barra lateral de ArchaeoHub, con registros,
mapa, tareas e intercambio de datos en la interfaz Qt Quick del Hub. Se conservan
catálogo, coordenadas, gestión documental/PDF, inventario y transcripción.
El ejecutable independiente `ArchaeoWorkspace.exe` sigue disponible al compilar.

Esta publicación contiene únicamente código, recursos de la aplicación,
documentación y pruebas. No incluye ejecutables, instaladores, proyectos del
usuario, bases arqueológicas ni pesos grandes de IA. Consulta [BUILDING.md](../BUILDING.md)
para preparar los SDK y compilar.

## Verificación local para esta publicación

El 1 de diciembre de 2026, el ejecutable Windows x64 de referencia pasó los seis
escenarios de `tools/verify_integrated_archaeology.py`: inicio, registros, mapa,
tareas, editor y ventana compacta. Se usaron perfiles nuevos y datos sintéticos.

La primera ejecución de las 130 pruebas Python con el intérprete del sistema
registró tres fallos por diferencias de mayúsculas en rutas temporales de Windows,
cuatro errores (un enlace duro denegado y dependencias qrcode/PDFium ausentes) y
cinco omisiones por motores opcionales no preparados. Ese resultado no se presenta
como una suite completa aprobada. Los requisitos están en `requirements*.txt`.

La publicación de fuentes no certifica el instalador ni una instalación completa
en otro equipo o sistema operativo. Los límites funcionales anteriores se describen
en [ENTREGA_0.7.0.md](ENTREGA_0.7.0.md).
