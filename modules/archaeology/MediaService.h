#pragma once
#include <QString>
#include <QStringList>
#include <QVariantMap>

namespace workbench::archaeology {
class ProjectStore;

class MediaService {
public:
    explicit MediaService(ProjectStore &store);
    QString saveTranscript(const QVariantMap &record, const QString &actor, const QString &reason);
    QString saveCapture(const QVariantMap &record, const QString &actor, const QString &reason);
    // La inspección y la ejecución son síncronas: los archivos grandes y procesos se ejecutan fuera del hilo gráfico.
    QVariantMap inspectFile(const QString &path) const;
    static QVariantMap runLocalTool(const QString &program, const QStringList &arguments,
                                    const QString &workingDirectory);
private:
    ProjectStore &m_store;
};
}
