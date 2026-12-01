# Centro de tareas arqueológicas

El espacio Qt Widgets utiliza `TaskService` (C++20, Qt Core/Sql) y una base
`tasks.sqlite` dentro de cada proyecto. El centro del Hub anterior continúa
disponible. Esta entrega no fusiona sus historiales ni los de motores externos.

## Operaciones y estados

- `hash`: SHA-256 de archivos locales; resultado y número de bytes por elemento.
- `copy`: copia local mediante archivo temporal en el destino y publicación sin
  reemplazar un archivo existente. Si el destino ya contiene exactamente el mismo
  SHA-256, se registra como reutilizado. Un contenido distinto queda como fallo.
- `manual`: tarea asignada a una persona, con inicio y finalización explícitos y
  nota humana obligatoria. No se ejecuta un procesador científico al completarla.

Estados persistidos: queued, running, completed, partial, failed, cancelled.
`partial` indica al menos un elemento completado junto con elementos fallidos.
Una cancelación conserva el estado cancelled y sus resultados completados.
La interfaz debe presentar estas etiquetas en español. La prioridad es un entero
de 0 a 9 (9 aparece primero), y la fecha límite es ISO. Dependencias apuntan a tareas
del mismo proyecto; para iniciar, todas deben estar completed.

El avance `progress` es un cociente de 0 a 1: elementos realmente intentados
(completados o fallidos) entre el total. Los cancelados sin procesar no aumentan
el avance. `settledProgress` indica por separado la fracción de estados terminales,
incluidos los cancelados. `completed`, `failed` y `cancelled` se muestran
por separado: 100 % de elementos intentados no equivale a éxito científico.
La lista de elementos conserva el error y resultado de cada entrada.

## Segundo plano y recuperación

Los archivos se procesan en un único QThread con prioridad baja. El hilo tiene su
propia conexión SQLite; la interfaz utiliza otra. No se comparten conexiones entre
hilos. Las tareas manuales no consumen el trabajador. El procesador lee fragmentos
de 256 KiB y atiende la cancelación entre lecturas. Hay un pequeño descanso por cada
4 MiB para moderar el uso sostenido de CPU. La copia en curso no se publica cuando
la cancelación se observa antes del cambio de nombre final.

Cada resultado completado se guarda en una transacción independiente y tiene un
evento. WAL y synchronous FULL se usan para las escrituras. Un bloqueo de proyecto
impide dos centros de tareas sobre el mismo directorio. Al cerrar el servicio se
solicita cancelación y se espera al trabajador, conservando los resultados previos.
Después de una interrupción abrupta, las tareas que estaban running quedan como
partial o failed con `recoveryRequired=true`. Los elementos incompletos quedan
disponibles para recuperación explícita. No se reinicia un procesamiento al abrir
la aplicación sin esa acción del usuario.

`recover(id)` retoma queued/cancelled/running y conserva completed y failed.
`retryFailed(id)` retoma sólo failed. Un error anterior no se oculta ni obliga a
repetir los archivos completados. `requestKey` permite proporcionar una clave
externa de idempotencia y rechaza reutilizarla con un contenido diferente.
Sin esa clave, enqueue crea una tarea nueva, para permitir repetir operaciones
sobre archivos que hayan cambiado desde una ejecución anterior.

Las copias de seguridad deben obtener una instantánea SQLite de tasks.sqlite
(VACUUM INTO o API de backup), ya que copiar únicamente el archivo principal con
WAL activo no incluye necesariamente los últimos checkpoints.

## Pruebas y límites

`tests/task_service_tests.cpp` cubre SHA-256 conocido, solicitud idempotente,
resultados parciales, reintento selectivo, conflicto de copia, reutilización de
destino idéntico, cancelación con resultados parciales, recuperación sin repetir
completados, checkpoint interrumpido sintético, bloqueo de proyecto, tareas
manuales y dependencias. Se ejecuta como prueba Qt sin ventanas. La matriz de
compilación y los resultados reales corresponden al informe del coordinador.

Este servicio no ejecuta reconstrucciones fotogramétricas, RTI, OCR ni STT. Esas
integraciones conservan sus motores existentes y necesitan un adaptador futuro
para aportar resultados por elemento a esta cola. Las fechas límite organizan
el trabajo; no crean alarmas del sistema. Las prioridades ordenan la lista, pero
el inicio de cada tarea es una decisión explícita. La aplicación no interpreta
un hash correcto como validación arqueológica. La copia temporal y el checkpoint
no equivalen a un respaldo de energía o de hardware; una interrupción posterior a
publicar una copia y anterior a guardar su resultado se resuelve al recuperar
comparando su contenido, sin reemplazarlo.
