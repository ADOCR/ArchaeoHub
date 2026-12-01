# Material de vidrio — 0.5.4

La navegación, barras de herramientas y paneles flotantes usan difusión real del
fondo, un tinte translúcido, reflejo vertical, doble borde y sombra suave. Las
tablas, formularios y áreas de lectura mantienen superficies sólidas. El fondo
del material es estático y discreto; no hay animaciones decorativas continuas.

## Movimiento funcional (DESIGN.md §22)

`Theme.qml` expone tres duraciones -micro (120 ms), panel (190 ms) y modal
(210 ms)- en vez de una sola. Todo `Dialog` y `Popup` de la aplicación entra y
sale con opacidad y una escala sutil (0.96→1), nunca con rebote ni resorte.
Esto no se declara página por página: `app/main.cpp` fija
`QQuickStyle::setStyle("ArchaeoHubStyle")`, un estilo propio sobre Basic
(`ui/style/ArchaeoHubStyle/`) que sólo redefine `Dialog.qml` y `Popup.qml`
para añadir esa entrada/salida; cualquier otro control (`Button`, `ComboBox`,
`TextField`…) cae solo al estilo Basic sin cambios. `CommandPalette` y
`NewProjectDialog` ya no declaran su propia transición: la reciben del
estilo, igual que cualquier diálogo nuevo de cualquier página.

Cada superficie de vidrio además muestra, sólo mientras el puntero está
encima, una franja clara que sigue la altura del cursor (`GlassSurface.pointerFraction`).
No es refracción simulada ni un brillo que se anima solo: en reposo no hay
ninguna diferencia visual, y responde únicamente a la entrada real del
usuario, por lo que no es el "glass shimmer" que DESIGN.md pide evitar. Las
tres cosas respetan "reducir movimiento" (duraciones en 0) y se desactivan
junto con el resto del vidrio en "reducir transparencia"/alto contraste.

## Separación de responsabilidades

- `Theme.qml` centraliza colores y preferencias; mantiene referencias a las dos
  fuentes visuales y la disponibilidad del renderizador.
- `MaterialBackdrop.qml` dibuja el campo de color detrás de la navegación. Esta
  fuente no contiene los propios paneles: evita capturas recursivas.
- `GlassSurface.qml` decide entre vidrio y superficie opaca. Calcula la región
  del fondo después del layout y al redimensionar la ventana o mover su padre.
- `FrostedGlass.qml` se carga sólo cuando se necesita. Usa ShaderEffectSource y
  MultiEffect para difusión, máscara redondeada y sombra. La textura del fondo
  se recorta al panel con margen y se captura a media resolución.
- Los paneles de acciones, selección CRS y creación de proyecto toman una
  instantánea de la escena al abrirse o cambiar su región. La escena excluye
  Overlay, por lo que no incluye el panel que se está dibujando. Un cambio de
  tema solicita una nueva captura. La navegación usa el campo de material vivo.

Es vidrio dentro de la aplicación. No captura el escritorio, otras ventanas ni
información externa; no depende de un efecto nativo de Windows/macOS. Tampoco
implementa refracción física ni reproduce una interfaz propietaria.

## Accesibilidad y recursos

Reducir transparencia o activar contraste alto desactiva la carga de efectos,
el realce que sigue al puntero y utiliza superficies opacas. El renderizador
software y los backends sin soporte conocido también usan esa alternativa.
Reducir movimiento deja en 0 las tres duraciones de §22 anterior: las
transiciones de entrada/salida y el seguimiento del puntero quedan
inmediatos, sin interpolación. Los cambios de tema y texto ampliado
conservan la navegación y los controles existentes.

Los efectos consumen texturas y tiempo de GPU, aunque la captura esté recortada.
La comprobación en este equipo usa Direct3D11. No garantiza rendimiento en todos
los equipos ni acredita compilación o renderizado en Linux/macOS. Las pruebas y
capturas concretas se identifican en el informe de entrega de 0.5.4.

## Verificación

`tools/verify_glass.py` comprueba los temas, dos tamaños de ventana, paneles,
texto ampliado, reducir movimiento, transparencia reducida, contraste alto y
software. El diagnóstico registra backend y efectos realmente cargados, además
de errores QML. Las regresiones existentes comprueban módulos y coordenadas;
el estrés de interfaz recorre páginas y abre/cierra/redimensiona paneles.

Referencias de implementación:
[MultiEffect, Qt 6.8](https://doc.qt.io/qt-6.8/qml-qtquick-effects-multieffect.html),
[ShaderEffectSource, Qt](https://doc.qt.io/qt-6/qml-qtquick-shadereffectsource.html).

## Validación real (Qt 6.8.3, MSVC 19.51.36260.0)

Las tres mejoras de esta revisión -duraciones escalonadas, transición de
diálogo vía estilo y realce que sigue al puntero- se verificaron en este
entorno con un motor QML en ejecución, pero sin compilar `ArchaeoHub.exe`
(aquí sólo había Qt 6.4). El usuario lo hizo con una compilación real:

- `tools/verify_glass.py`: 11/11 escenarios, Direct3D11 en los caminos
  acelerados y alternativa software correcta.
- Capturas WGC (Windows Graphics Capture; las capturas GDI daban contenido
  desactualizado y se descartaron) de la aplicación real: entrada y salida
  con opacidad y escala observada en la paleta de comandos, "Nuevo
  proyecto" **y "Nuevo inventario"**. Este último nunca se tocó
  directamente -confirma que el estilo global (`ArchaeoHubStyle`) sí llega
  a los diálogos de página sin tocarlos uno por uno, como se buscaba.
- El realce del sidebar cambia de altura siguiendo al cursor, como se
  esperaba.
- `tools/verify_integrated_archaeology.py` contra el `.exe` real: 6/6
  escenarios, cero avisos QML.
