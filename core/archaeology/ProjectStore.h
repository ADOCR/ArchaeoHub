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
};
}
