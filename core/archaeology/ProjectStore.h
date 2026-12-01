#pragma once
#include "Contracts.h"
#include <QSqlDatabase>
#include <memory>

namespace workbench::archaeology {
class ProjectStore {
public:
    explicit ProjectStore(const QString &directory, bool create = false,
                          const QString &name = {}, const QString &responsible = {});
    ~ProjectStore();
    ProjectStore(const ProjectStore &) = delete;
    ProjectStore &operator=(const ProjectStore &) = delete;
    QString directory() const;
    QVariantMap project() const;
    void updateProject(const QVariantMap &changes, const QString &actor, const QString &reason);
    QVariantList records(const QString &kind = {}, const QString &parentId = {}) const;
    // Página de registros filtrada en SQL. filter admite kind, workState,
    // reviewState, parentId, kinds (lista), excludeId y search; devuelve rows,
    // total, offset y limit.
    QVariantMap recordPage(const QVariantMap &filter, int offset, int limit) const;
    // Recuentos por avance, revisión y tipo sin decodificar las fichas.
    QVariantMap recordCounts() const;
    // Referencias ligeras (id, kind, parentId, originalId, title y ruta de medios)
    // para selectores de padre y de medios.
    QVariantList recordReferences(const QStringList &kinds) const;
    // Pozos con longitud y latitud numéricas para el mapa integrado.
    QVariantList mapPoints() const;
    QVariantMap record(const QString &id) const;
    QString saveRecord(const QVariantMap &record, const QString &actor, const QString &reason);
    QVariantList history(const QString &recordId = {}) const;
    QVariantMap importRows(const QString &kind, const QVariantList &rows,
                           const QString &conflictPolicy, const QString &actor);
    QVariantMap summary() const;
    QString attachFile(const QString &parentId, const QString &path, bool managed, const QString &actor);
    QVariantList mediaLinks() const;
    void relocateMedia(const QString &id, const QString &path, const QString &actor);
    void backup(const QString &destination) const;
    static void restore(const QString &backupDirectory, const QString &destination);
private:
    void migrate(int from);
    QString m_directory;
    QSqlDatabase m_db;
    std::unique_ptr<class QLockFileHolder> m_lock;
    // Profundidad de transacción: las operaciones anidadas usan SAVEPOINT.
    int m_transactionDepth = 0;
    // Se activa si SQLite revierte la transacción completa por su cuenta (por
    // ejemplo, disco lleno o un error de E/S) mientras una operación anidada
    // seguía abierta. Una vez activo, la instancia rechaza nuevas escrituras;
    // hay que reabrir el proyecto.
    bool m_transactionLost = false;
};
}
