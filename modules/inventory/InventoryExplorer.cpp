#include "InventoryExplorer.h"
#include <QCoreApplication>
#include <QDir>
#include <QFileInfo>
#include <QJsonDocument>
#include <QProcessEnvironment>
#include <QRegularExpression>
#include <QUrl>
#ifdef Q_OS_WIN
#include <qt_windows.h>
#endif
namespace workbench::inventory {
InventoryExplorer::InventoryExplorer(const QString &profile,QObject *parent):QObject(parent),m_profile(profile){
    for(auto channel:{&m_query,&m_media}){
        channel->timer.setSingleShot(true);
        connect(&channel->timer,&QTimer::timeout,this,[this,channel]{complete(*channel,tr("La unidad tarda en responder. Vuelve a intentarlo."));});
    }
}
InventoryExplorer::~InventoryExplorer(){stop(m_query);stop(m_media);}
void InventoryExplorer::setDatabase(const QString &path){
    if(path==m_database)return;
    stop(m_query);stop(m_media);m_database=path;m_files.reset();
    emit databaseChanged();emit changed();
}
int InventoryExplorer::query(const QString &action,const QVariantMap &values){
    if(!QStringList{"browse","search","locate","record"}.contains(action))return 0;
    return start(m_query,action,values);
}
int InventoryExplorer::media(const QString &action,const QVariantMap &values){
    if(!QStringList{"thumbnails","photo"}.contains(action))return 0;
    return start(m_media,action,values);
}
void InventoryExplorer::cancel(){
    for(auto channel:{&m_query,&m_media})if(channel->process)complete(*channel,tr("Consulta cancelada."));
}
int InventoryExplorer::start(Channel &channel,const QString &action,const QVariantMap &values){
    if(m_database.isEmpty())return 0;
    stop(channel);channel.action=action;channel.ticket=++m_next;const auto ticket=channel.ticket;
    if(&channel==&m_media&&!m_files){
        const auto root=QDir(m_profile).filePath("cache/inventory");QDir().mkpath(root);
        m_files=std::make_unique<QTemporaryDir>(QDir(root).filePath("explore-XXXXXX"));
    }
    auto process=new QProcess(this);channel.process=process;
#ifdef Q_OS_WIN
    process->setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments *args){args->flags|=CREATE_NO_WINDOW;});
#endif
    connect(process,&QProcess::readyReadStandardError,process,[process]{process->readAllStandardError();});
    connect(process,&QProcess::readyReadStandardOutput,this,[this,process,&channel]{
        if(channel.process!=process)return;
        channel.buffer+=process->readAllStandardOutput();
        if(channel.buffer.size()>16*1024*1024)complete(channel,tr("La respuesta supera el límite. Reduce la búsqueda."));
    });
    connect(process,&QProcess::errorOccurred,this,[this,process,&channel](QProcess::ProcessError error){
        if(channel.process==process&&error==QProcess::FailedToStart)complete(channel,tr("No se pudo iniciar el motor de inventario incluido. Revisa la instalación."));
    },Qt::QueuedConnection);
    connect(process,&QProcess::finished,this,[this,process,&channel](int code,QProcess::ExitStatus status){
        if(channel.process!=process)return;
        channel.buffer+=process->readAllStandardOutput();
        if(code!=0||status!=QProcess::NormalExit){complete(channel,tr("El motor de inventario terminó sin completar la consulta."));return;}
        complete(channel,QString());
    });
    auto program=QDir(QCoreApplication::applicationDirPath()).filePath("modules/inventory/engine/InventoryWorker");
#ifdef Q_OS_WIN
    program+=".exe";
#endif
    QJsonObject request{{"op","explore."+action},{"database",m_database},{"values",QJsonObject::fromVariantMap(values)}};
    if(&channel==&m_media&&m_files&&m_files->isValid())request["mediaDir"]=m_files->path();
    auto env=QProcessEnvironment::systemEnvironment();env.remove("PYTHONHOME");env.remove("PYTHONPATH");env.insert("PYTHONNOUSERSITE","1");
    process->setProcessEnvironment(env);process->setProgram(program);channel.timer.start(60000);process->start();
    // Un fallo inmediato ya se comunicó y sustituyó el proceso del canal.
    if(channel.process==process){process->write(QJsonDocument(request).toJson(QJsonDocument::Compact));process->closeWriteChannel();}
    emit changed();return ticket;
}
void InventoryExplorer::stop(Channel &channel){
    channel.timer.stop();channel.buffer.clear();
    if(!channel.process)return;
    auto process=channel.process;channel.process=nullptr;process->disconnect(this);
    // Sólo consulta: cerrarlo no deja cambios a medias en el inventario.
    if(process->state()!=QProcess::NotRunning){process->kill();process->waitForFinished(500);}
    process->deleteLater();
}
void InventoryExplorer::complete(Channel &channel,const QString &error){
    const auto ticket=channel.ticket;const auto action=channel.action;const auto buffer=channel.buffer;
    stop(channel);auto problem=error;QVariantMap result;
    if(problem.isEmpty()){
        QJsonParseError parse;const auto reply=QJsonDocument::fromJson(buffer.trimmed(),&parse).object();
        if(parse.error!=QJsonParseError::NoError)problem=tr("El motor devolvió una respuesta no compatible.");
        else if(!reply["ok"].toBool())problem=reply["error"].toString(tr("No se pudo completar la consulta."));
        else result=resolveFiles(reply["result"].toObject().toVariantMap());
    }
    emit changed();emit answered(ticket,action,result,problem);
}
QVariantMap InventoryExplorer::resolveFiles(QVariantMap result) const{
    // Sólo se muestran archivos con el nombre esperado dentro de nuestra carpeta temporal.
    const auto address=[this](QVariantMap item){
        static const QRegularExpression expected("^[0-9a-f]{64}-[0-9]{2,4}\\.jpg$");
        const auto name=item.value("file").toString();
        if(m_files&&expected.match(name).hasMatch()&&QFileInfo(m_files->filePath(name)).isFile())item["url"]=QUrl::fromLocalFile(m_files->filePath(name)).toString();
        else if(!item.contains("error"))item["error"]=tr("No se pudo preparar la fotografía.");
        return item;
    };
    if(result.contains("photo"))result["photo"]=address(result["photo"].toMap());
    if(result.contains("thumbnails")){
        QVariantMap items;const auto found=result["thumbnails"].toMap();
        for(auto it=found.begin();it!=found.end();++it)items[it.key()]=address(it.value().toMap());
        result["thumbnails"]=items;
    }
    return result;
}
}
