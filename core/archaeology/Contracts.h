#pragma once
#include <QString>
#include <QStringList>
#include <QVariantMap>
#include <QVariantList>

namespace workbench::archaeology {
// Los códigos internos son estables; la interfaz presenta sus etiquetas en español.
inline const QStringList RecordKinds{"pit", "context", "observation", "material", "sample", "medium", "transcript", "capture", "deliverable"};
inline const QStringList WorkStates{"planned", "executed", "verified"};
inline const QStringList ReviewStates{"pending", "flagged", "validated", "rejected"};
inline const QStringList ProcessingStates{"queued", "running", "completed", "partial", "failed", "cancelled"};
inline const QString DefaultTimeZone = "America/Costa_Rica";
// Versión 2: índices de historial y relaciones (migración automática desde 1).
inline constexpr int ProjectSchemaVersion = 2;
}
