#pragma once
#include <QJsonObject>
#include <QObject>
#include <QProcess>
#include <QTemporaryDir>
#include <QTimer>
#include <QVariantMap>
#include <memory>
namespace workbench::inventory {
// Consultas del explorador. Dos canales independientes del ingreso: los datos no
// esperan a las fotografías y una solicitud nueva sustituye a la anterior.
class InventoryExplorer final:public QObject {
    Q_OBJECT
    Q_PROPERTY(bool busy READ busy NOTIFY changed)
    Q_PROPERTY(bool mediaBusy READ mediaBusy NOTIFY changed)
    Q_PROPERTY(QString databasePath READ databasePath NOTIFY databaseChanged)
public:
    explicit InventoryExplorer(const QString &profile,QObject *parent=nullptr);
    ~InventoryExplorer() override;
    bool busy() const{return m_query.process;}bool mediaBusy() const{return m_media.process;}
    QString databasePath() const{return m_database;}
    void setDatabase(const QString &path);
    // Devuelven el número de la solicitud; 0 si no hay inventario abierto.
    Q_INVOKABLE int query(const QString &action,const QVariantMap &values=QVariantMap());
    Q_INVOKABLE int media(const QString &action,const QVariantMap &values=QVariantMap());
    Q_INVOKABLE void cancel();
signals:
    void changed();void databaseChanged();
    void answered(int ticket,const QString &action,const QVariantMap &result,const QString &error);
private:
    struct Channel{QProcess *process=nullptr;QByteArray buffer;int ticket=0;QString action;QTimer timer;};
    int start(Channel &channel,const QString &action,const QVariantMap &values);
    void stop(Channel &channel);
    void complete(Channel &channel,const QString &error);
    QVariantMap resolveFiles(QVariantMap result) const;
    QString m_profile,m_database;int m_next=0;Channel m_query,m_media;
    std::unique_ptr<QTemporaryDir> m_files;
};
}
