#pragma once
#include <QObject>
#include <QVariantList>
#include <QVariantMap>
#include <memory>

namespace workbench::archaeology {
// Cada instancia administra una cola local y un único trabajador de archivos.
class TaskService final : public QObject {
    Q_OBJECT
public:
    explicit TaskService(const QString &directory, QObject *parent = nullptr);
    ~TaskService() override;
    TaskService(const TaskService &) = delete;
    TaskService &operator=(const TaskService &) = delete;
    QString enqueue(const QString &name, const QVariantList &items,
                    const QString &operation, const QVariantMap &options = {});
    QVariantList tasks() const;
    QVariantList items(const QString &taskId) const;
    void start(const QString &id);
    void cancel(const QString &id);
    void retryFailed(const QString &id);
    void recover(const QString &id);
    void completeManual(const QString &id, bool success = true, const QString &note = {});
    QString lastError() const;
signals:
    void changed();
    void errorOccurred(const QString &message);
private:
    struct Impl;
    std::unique_ptr<Impl> m_impl;
};
}
