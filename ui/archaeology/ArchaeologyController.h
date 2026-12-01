#pragma once

#include <QObject>
#include <QFutureWatcher>
#include <QVariantMap>
#include <QUrl>
#include <memory>
#include <functional>

namespace workbench::archaeology {
class ProjectStore;
class TaskService;

class ArchaeologyController final : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantMap project READ project NOTIFY changed)
    Q_PROPERTY(QVariantList records READ records NOTIFY changed)
    Q_PROPERTY(QVariantList tasks READ tasks NOTIFY changed)
    Q_PROPERTY(QVariantList layer READ layer NOTIFY changed)
    Q_PROPERTY(QVariantMap result READ result NOTIFY changed)
    Q_PROPERTY(QString status READ status NOTIFY changed)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
public:
    explicit ArchaeologyController(QObject *parent = nullptr);
    ~ArchaeologyController() override;
    QVariantMap project() const { return m_project; }
    QVariantList records() const { return m_records; }
    QVariantList tasks() const { return m_tasks; }
    QVariantList layer() const { return m_layer; }
    QVariantMap result() const { return m_result; }
    QString status() const { return m_status; }
    bool busy() const { return m_busy; }
    Q_INVOKABLE bool open(const QUrl &folder, const QString &name, const QString &actor);
    Q_INVOKABLE bool close();
    Q_INVOKABLE bool execute(const QString &operation, const QVariantMap &options);
signals:
    void changed();
private:
    void refresh();
    void releaseProject();
    void startJob(const QString &operation, const std::function<QVariantMap()> &job);
    ProjectStore &store();
    std::unique_ptr<ProjectStore> m_store;
    std::unique_ptr<TaskService> m_queue;
    QFutureWatcher<QVariantMap> m_worker;
    QVariantMap m_project, m_result, m_preview;
    QVariantList m_records, m_tasks, m_layer;
    QString m_status, m_operation, m_reopen;
    bool m_busy = false;
};
}
