#pragma once

#include <QObject>
#include <QFutureWatcher>
#include <QTimer>
#include <QVariantMap>
#include <QUrl>
#include <memory>
#include <functional>

namespace workbench::archaeology {
class ProjectStore;
class TaskService;

class ArchaeologyController final : public QObject {
    Q_OBJECT
    // Señales separadas: el avance de una tarea no reconstruye la lista de registros en QML.
    Q_PROPERTY(QVariantMap project READ project NOTIFY projectChanged)
    // records es la página visible; los filtros y la paginación se resuelven en SQL.
    Q_PROPERTY(QVariantList records READ records NOTIFY recordsChanged)
    Q_PROPERTY(QVariantMap recordPage READ recordPage NOTIFY recordsChanged)
    Q_PROPERTY(QVariantMap recordCounts READ recordCounts NOTIFY recordsChanged)
    Q_PROPERTY(QVariantList media READ media NOTIFY recordsChanged)
    Q_PROPERTY(QVariantList mapPoints READ mapPoints NOTIFY recordsChanged)
    Q_PROPERTY(QVariantList tasks READ tasks NOTIFY tasksChanged)
    Q_PROPERTY(QVariantList layer READ layer NOTIFY changed)
    Q_PROPERTY(QVariantMap result READ result NOTIFY changed)
    Q_PROPERTY(QString status READ status NOTIFY changed)
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
public:
    explicit ArchaeologyController(QObject *parent = nullptr);
    ~ArchaeologyController() override;
    QVariantMap project() const { return m_project; }
    QVariantList records() const { return m_records; }
    QVariantMap recordPage() const;
    QVariantMap recordCounts() const { return m_counts; }
    QVariantList media() const { return m_media; }
    QVariantList mapPoints() const { return m_points; }
    static constexpr int PageSize = 200;
    QVariantList tasks() const { return m_tasks; }
    QVariantList layer() const { return m_layer; }
    QVariantMap result() const { return m_result; }
    QString status() const { return m_status; }
    bool busy() const { return m_busy; }
    Q_INVOKABLE bool open(const QUrl &folder, const QString &name, const QString &actor);
    Q_INVOKABLE bool close();
    Q_INVOKABLE bool execute(const QString &operation, const QVariantMap &options);
    // Cambia el filtro (kind, workState, reviewState, search) y vuelve a la primera página.
    Q_INVOKABLE void setRecordFilter(const QVariantMap &filter);
    Q_INVOKABLE void loadRecordPage(int offset);
    // Ficha completa de un registro, aunque no esté en la página visible.
    Q_INVOKABLE QVariantMap recordById(const QString &id) const;
    // Hasta 200 pozos o contextos que coinciden con el texto, para elegir un padre.
    Q_INVOKABLE QVariantList parentOptions(const QString &search, const QString &excludeId, bool contexts = true) const;
signals:
    void changed();
    void projectChanged();
    void recordsChanged();
    void tasksChanged();
private:
    void refresh();
    void refreshRecords();
    void refreshTasks();
    bool tasksRunning();
    void releaseProject();
    void startJob(const QString &operation, const std::function<QVariantMap()> &job);
    ProjectStore &store();
    std::unique_ptr<ProjectStore> m_store;
    std::unique_ptr<TaskService> m_queue;
    QFutureWatcher<QVariantMap> m_worker;
    QTimer m_taskRefresh;
    QVariantMap m_project, m_result, m_preview;
    QVariantList m_records, m_tasks, m_layer, m_media, m_points;
    QVariantMap m_filter, m_counts;
    int m_offset = 0, m_total = 0;
    QString m_status, m_operation, m_reopen;
    bool m_busy = false;
};
}
