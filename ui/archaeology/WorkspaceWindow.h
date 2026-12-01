#pragma once
#include <QMainWindow>
#include <QVariantMap>
#include <memory>
#include <exception>
#include <functional>

class QComboBox;
class QLabel;
class QLineEdit;
class QListWidget;
class QPlainTextEdit;
class QStackedWidget;
class QTableWidget;
class QGraphicsView;

namespace workbench::archaeology {
class ProjectStore;
class TaskService;
class WorkspaceWindow : public QMainWindow {
public:
    explicit WorkspaceWindow(QWidget *parent = nullptr);
    ~WorkspaceWindow() override;
    void openProject(const QString &directory);
    QVariantMap uiCheck() const;
private:
    void buildMenus();
    QWidget *buildDashboard();
    QWidget *buildRecords();
    QWidget *buildMap();
    QWidget *buildTasks();
    void createProject();
    void restoreProject();
    void refresh();
    void refreshRecords();
    void refreshTasks();
    void refreshMap();
    void editRecord(const QString &id = {}, const QString &kind = {});
    void showHistory();
    void attachFile();
    void reviewMedia();
    void runLocalTool();
    void finishLocalTool(const QString &recordId, const QString &directory, const QString &actor,
                         const QVariantMap &result);
    void importData();
    void exportData();
    void transformSelected();
    void enqueueTask();
    void runStoreJob(const QString &title, const std::function<QVariantMap(ProjectStore &)> &job,
                     const std::function<void(const QVariantMap &)> &finished);
    void runTaskAction(const QString &action);
    void selectRecord(const QString &id);
    QString selectedRecordId() const;
    QString selectedTaskId() const;
    void showError(const QString &context, const std::exception &error);
    bool requireProject();
    std::unique_ptr<ProjectStore> m_store;
    std::unique_ptr<TaskService> m_tasks;
    QListWidget *m_navigation = nullptr;
    QStackedWidget *m_pages = nullptr;
    QLabel *m_projectLabel = nullptr;
    QLabel *m_dashboardSummary = nullptr;
    QListWidget *m_indicators = nullptr;
    QLineEdit *m_search = nullptr;
    QComboBox *m_kindFilter = nullptr;
    QComboBox *m_workFilter = nullptr;
    QComboBox *m_reviewFilter = nullptr;
    QTableWidget *m_records = nullptr;
    QPlainTextEdit *m_recordPreview = nullptr;
    QGraphicsView *m_map = nullptr;
    QLabel *m_mapSummary = nullptr;
    QVariantList m_localLayer;
    QTableWidget *m_taskTable = nullptr;
    QTableWidget *m_taskItems = nullptr;
};
}
