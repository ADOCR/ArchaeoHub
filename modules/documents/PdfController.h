#pragma once
#include "services/TaskManager.h"
#include <QJsonObject>
#include <QProcess>
#include <QSettings>
#include <QTemporaryDir>
#include <QTimer>
#include <QUrl>
#include <memory>
namespace workbench::documents {
class PdfController final : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(bool error READ error NOTIFY changed)
    Q_PROPERTY(double progress READ progress NOTIFY changed)
    Q_PROPERTY(QString message READ message NOTIFY changed)
    Q_PROPERTY(QString storePath READ storePath NOTIFY changed)
    Q_PROPERTY(QVariantList documents READ documents NOTIFY changed)
    Q_PROPERTY(QVariantList sessions READ sessions NOTIFY changed)
    Q_PROPERTY(QVariantMap result READ result NOTIFY changed)
    Q_PROPERTY(QString lastExportPath READ lastExportPath NOTIFY changed)
public:
    PdfController(TaskManager &tasks,const QString &profile,QObject *parent=nullptr);
    ~PdfController() override;
    bool busy() const{return m_busy;} bool error() const{return m_error;}
    double progress() const{return m_progress;} QString message() const{return m_message;}
    QString storePath() const{return m_settings.value("store",m_defaultStore).toString();}
    QVariantList documents() const{return m_documents;} QVariantList sessions() const{return m_sessions;}
    QVariantMap result() const{return m_result.toVariantMap();}
    QString lastExportPath() const{return m_lastExportPath;}
    Q_INVOKABLE void showDocument(const QString &id,bool folder=false);
    Q_INVOKABLE void showExport(bool folder=false);
    Q_INVOKABLE void selectStore(const QUrl &directory);
    Q_INVOKABLE void importFiles(const QVariantList &urls);
    Q_INVOKABLE void execute(const QString &action,const QVariantMap &values=QVariantMap());
    Q_INVOKABLE void cancel();
    Q_INVOKABLE void restoreBackup(const QUrl &archive,const QUrl &parent);
    Q_INVOKABLE void refresh(){execute("status");}
    Q_INVOKABLE void submitJson(const QString &action,const QString &text);
signals:
    void changed();
    void completed(bool ok);
private:
    void receive();void finish(bool ok,const QString &message);
    bool openPath(const QString &path,bool folder);
    TaskManager &m_tasks;QSettings m_settings;QString m_defaultStore;
    QProcess m_process;QTimer m_deadline;std::unique_ptr<QTemporaryDir> m_cache;
    QByteArray m_buffer;qsizetype m_received=0;QJsonObject m_reply,m_result;
    QString m_task,m_message,m_pendingStore,m_action,m_lastExportPath;int m_openAfterLocate=0;bool m_busy=false,m_error=false,m_cancelled=false;double m_progress=0;
    QVariantList m_documents,m_sessions;
};
}
