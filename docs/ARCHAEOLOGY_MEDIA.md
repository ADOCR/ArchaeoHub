# Diarios, medios, fotogrametría y RTI

El módulo `workbench::archaeology::MediaService` utiliza el almacén SQLite del
proyecto; no inicia motores de reconocimiento al construirse. Las transcripciones
manuales, los vínculos con originales y la gestión de capturas funcionan con
archivos locales. No se requiere una cuenta. Las capturas de un material del inventario
son independientes: véase [INVENTORY_CAPTURES.md](INVENTORY_CAPTURES.md).

## Originales y fragmentos

Adjunta el documento, imagen, audio o video con `ProjectStore::attachFile`.
Un adjunto administrado se copia a `attachments/`; una referencia externa conserva
su ruta. El registro `medium` contiene `data.path`, `managed`, `sha256`, `source`,
`size` y `origin=original`. `mediaLinks()` informa `resolvedPath` y `exists`.
`relocateMedia()` permite indicar una ubicación nueva mediante el almacén.

`saveTranscript(record, actor, reason)` crea o modifica un registro `transcript`.
El registro conserva `originalId` textual, `parentId`, estados y vínculos comunes.
Los fragmentos requieren un `data.mediumId` perteneciente al proyecto. Se añade
un vínculo con ese original; si no se indica otro padre, su padre es el medio.
En `data` se registran:

| Campo | Significado y validación |
|---|---|
| `text` | Texto manual o texto revisado por una persona. |
| `page` | Página opcional, entero positivo; no interpreta un cero como ausencia. |
| `startSeconds`, `endSeconds` | Intervalo opcional en segundos. Deben aparecer juntos, inicio ≥0 y fin > inicio. |
| `illegible` | Valor lógico explícito para un pasaje ilegible. Permite texto vacío si se explica en `uncertainty`. |
| `uncertainty` | Descripción textual de dudas o partes ilegibles. Un registro pendiente con incertidumbre pasa a observado (`flagged`). |
| `origin` | `manual` o `automatic`; el valor inicial es `manual`. |
| `source` | Motor y procedencia, obligatorio si el origen es automático. |
| `proposal` | Texto sugerido original, separado del texto humano. Si falta en una propuesta nueva, se conserva el texto recibido como propuesta. |
| `humanReviewed` | Confirmación lógica explícita requerida para validar una propuesta automática. |
| `reviewedBy`, `reviewedAt` | Responsable y fecha UTC que se registran al validar una propuesta automática. |

Una imagen individual queda anclada por su `mediumId`; puede añadirse una página
cuando corresponde. Los vínculos comunes permiten relacionar un fragmento con
uno o más pozos o contextos. La aplicación debe presentar `resolvedPath` y el
texto lado a lado usando los controles apropiados para el formato original.
Este servicio valida y guarda el fragmento; no es un visor multimedia ni un
reproductor.

No se modifica el archivo original al corregir una transcripción. La propuesta
automática original tampoco puede sustituirse mediante una edición: para otra
propuesta se crea un fragmento nuevo. Las correcciones del texto humano incluyen
la revisión leída, actor y motivo y conservan el historial del almacén. Se rechaza
una validación automática sin `humanReviewed=true`, actor y texto revisado.

## Conjuntos de captura

`saveCapture(record, actor, reason)` gestiona registros `capture`. Guardar un
conjunto **no ejecuta** una reconstrucción fotogramétrica ni un procesamiento RTI.

| Campo de `data` | Uso |
|---|---|
| `method` | Código `photogrammetry` o `rti`. |
| `inputs` | Lista de UUID de medios del mismo proyecto. Se añaden a los vínculos del conjunto. |
| `scaleValue`, `scaleUnit` | Escala opcional, valor positivo y unidad `mm`, `cm` o `m`; se registran juntos. |
| `software` | Programa y versión utilizados o previstos. |
| `parameters` | Mapa de parámetros. |
| `stages` | Lista de mapas con `name` y `state` de procesamiento; admite más metadatos por etapa. |
| `qualityChecks` | Mapa de controles, resultados, criterios y responsable de revisión. |
| `executions` | Campo disponible para incorporar resultados de ejecuciones explícitas con sus entradas y parámetros. No se completa automáticamente. |

Un conjunto planificado puede no tener entradas. Un conjunto ejecutado o
verificado requiere entradas vinculadas; uno verificado requiere controles de
calidad registrados. Estas validaciones verifican la presencia y estructura de
metadatos, no certifican la precisión del modelo o el cumplimiento de un método
científico. Los modelos, imágenes e informes se adjuntan como medios o entregables
y se vinculan al conjunto mediante UUID.

## Inspección y herramientas externas

`inspectFile(path)` devuelve tamaño, tipo MIME orientativo por extensión, fecha y
SHA-256. Compara tamaño y fecha antes y después de leer y rechaza cambios
detectados. La extensión no certifica el contenido. La operación es síncrona;
la interfaz debe ejecutarla en segundo plano para archivos grandes.

`runLocalTool(program, arguments, workingDirectory)` es una ejecución explícita
separada del guardado. Requiere un ejecutable y una carpeta existentes, ambos con
ruta absoluta. Pasa argumentos separados, sin construir una orden de shell; no
acepta `.bat`, `.cmd`, `.ps1` ni `.sh`. En Windows configura la creación del proceso
sin consola visible. No se debe configurar una aplicación gráfica durante una
sesión que requiera conservar el foco.

La ejecución síncrona se rechaza desde el hilo de una aplicación gráfica. Usa un
trabajador y entrega su resultado al hilo propietario antes de escribir en
`ProjectStore`. El límite es 60 segundos, con salida estándar y de error limitadas
a 1 MiB cada una. La función informa estado, código de salida, duración, marcas de
tiempo, truncamiento y vencimiento del tiempo. El límite de tiempo hace esta API
apropiada para utilidades breves; las reconstrucciones prolongadas requieren un
adaptador específico con cancelación y recuperación por etapas.

La función no habilita red ni descarga herramientas. Un programa externo
configurado por el usuario puede tener comportamiento de red propio; no existe
un aislamiento de red o de procesos descendientes en esta API. Los argumentos se
identifican en el resultado mediante hash, sin guardarlos en registros globales.
Las salidas se devuelven al llamador y no se registran automáticamente: revisa y
selecciona los campos antes de incorporarlos al proyecto, sin credenciales.

## OCR y reconocimiento de voz

Se conservan los motores existentes de `modules/documents` y
`modules/transcription`, sus configuraciones, licencias y archivos de recursos.
Este módulo no vuelve a ejecutar OCR ni reconocimiento de voz al guardar un
fragmento, ni convierte sus salidas en datos validados. El flujo preparado es
incorporar una salida como `origin=automatic`, identificar su `source`, conservar
el original y revisar el texto manualmente antes de validar.

La invocación automática de esos motores desde el espacio arqueológico y su
conversión completa de páginas/intervalos quedan como integración pendiente.
La presencia de los motores en el Hub no acredita que esa integración se haya
ejecutado en este módulo.

## Pruebas sintéticas

`tests/media_service_tests.cpp` comprueba historial de correcciones y preservación
del original, anclas inválidas, propuesta automática sin validación humana,
pasaje ilegible, captura y controles requeridos, SHA-256 conocido y ejecución de
un proceso de prueba con argumentos literales, errores y salida limitada. El
propio binario de pruebas contiene el proceso auxiliar; no ejecuta motores de IA,
herramientas fotogramétricas, RTI ni aplicaciones gráficas.

El coordinador integra y ejecuta esta suite mediante CMake/CTest. El resultado
efectivamente ejecutado se registra en el informe general de pruebas; este
documento describe los contratos y el alcance de la suite.
