#include "PdfController.h"
#include <QCoreApplication>
#include <QDir>
#include <QDesktopServices>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QProcessEnvironment>
#include <QUuid>
#ifdef Q_OS_WIN
#include <qt_windows.h>
#endif
namespace workbench::documents {
PdfController::PdfController(TaskManager &tasks,const QString &profile,QObject *parent):QObject(parent),m_tasks(tasks),m_settings(QDir(profile).filePath("pdf-workspace.ini"),QSettings::IniFormat),m_defaultStore(QDir(profile).filePath("pdf-store")){
    m_lastExportPath=m_settings.value("lastExportPath").toString();
    connect(&m_process,&QProcess::readyReadStandardOutput,this,&PdfController::receive);
    connect(&m_process,&QProcess::readyReadStandardError,this,[this]{m_process.readAllStandardError();});
    connect(&m_process,&QProcess::errorOccurred,this,[this](QProcess::ProcessError error){if(error==QProcess::FailedToStart)finish(false,tr("No se pudo iniciar el motor PDF incluido. Repara la instalación del Hub."));});
    connect(&m_process,qOverload<int,QProcess::ExitStatus>(&QProcess::finished),this,[this](int code,QProcess::ExitStatus status){
        receive();if(!m_busy)return;
        if(code!=0||status!=QProcess::NormalExit||!m_reply["ok"].toBool()){
            finish(false,m_cancelled?tr("Operación cancelada. Revisa el historial antes de repetirla."):m_reply["error"].toString(tr("El motor PDF se cerró antes de completar la operación. Los originales externos se conservaron.")));return;
        }
        if(!m_pendingStore.isEmpty()){m_settings.setValue("store",m_pendingStore);m_pendingStore.clear();}
        if(m_reply["restored"].toBool())m_settings.setValue("store",m_reply["folder"].toString());
        if(m_action=="export"){m_lastExportPath=m_reply["file"].toString();m_settings.setValue("lastExportPath",m_lastExportPath);m_settings.sync();}
        if(m_action!="preview")for(const auto &key:{"preview","inspection"})if(!m_reply.contains(key)&&m_result.contains(key))m_reply[key]=m_result[key];
        m_result=m_reply;m_documents=m_reply["documents"].toArray().toVariantList();m_sessions=m_reply["sessions"].toArray().toVariantList();
        const auto openAfter=m_openAfterLocate;m_openAfterLocate=0;
        if(openAfter&&!openPath(m_reply[openAfter==1?"viewerPath":"documentPath"].toString(),openAfter==2)){finish(false,tr("No se pudo abrir el archivo o su carpeta. Comprueba la aplicación PDF asociada y los permisos."));return;}
        finish(true,m_reply["message"].toString(tr("Operación completada.")));
    });
    m_deadline.setSingleShot(true);connect(&m_deadline,&QTimer::timeout,this,[this]{m_message=tr("La operación superó su tiempo de espera. Se conservan los originales; revisa el historial y divide el documento.");m_process.kill();});
#ifdef Q_OS_WIN
    m_process.setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments *args){args->flags|=CREATE_NO_WINDOW;});
#endif
}
PdfController::~PdfController(){m_process.disconnect(this);if(m_busy){cancel();if(!m_process.waitForFinished(1500)){m_process.kill();m_process.waitForFinished(500);}if(!m_task.isEmpty())m_tasks.endExternal(m_task,"interrupted");}}
void PdfController::selectStore(const QUrl &url){if(m_busy)return;if(!url.isLocalFile()||!QFileInfo(url.toLocalFile()).isDir()){m_error=true;m_message=tr("Elige una carpeta local disponible.");emit changed();return;}m_pendingStore=url.toLocalFile();refresh();}
void PdfController::restoreBackup(const QUrl &archive,const QUrl &parent){if(!archive.isLocalFile()||!parent.isLocalFile()||!QFileInfo(parent.toLocalFile()).isDir())return;execute("restore",{{"archive",archive.toLocalFile()},{"destination",QDir(parent.toLocalFile()).filePath("ArchaeoHub-PDF-Restored-"+QUuid::createUuid().toString(QUuid::WithoutBraces))}});}
void PdfController::importFiles(const QVariantList &urls){QJsonArray paths;for(const auto &value:urls){const auto url=value.toUrl();if(url.isLocalFile())paths.append(url.toLocalFile());}execute("import",{{"paths",paths.toVariantList()}});}
void PdfController::submitJson(const QString &action,const QString &text){QJsonParseError error;const auto document=QJsonDocument::fromJson(text.toUtf8(),&error);if(error.error!=QJsonParseError::NoError||!document.isObject()){m_error=true;m_message=tr("Las opciones avanzadas deben ser un objeto JSON válido.");emit changed();return;}execute(action,document.object().toVariantMap());}
bool PdfController::openPath(const QString &path,bool folder){
    const QFileInfo info(path);
    if(!info.isFile()||(!folder&&info.suffix().compare("pdf",Qt::CaseInsensitive)!=0))return false;
    return QDesktopServices::openUrl(QUrl::fromLocalFile(folder?info.absolutePath():info.absoluteFilePath()));
}
void PdfController::showDocument(const QString &id,bool folder){
    if(m_busy||m_process.state()!=QProcess::NotRunning)return;
    m_openAfterLocate=folder?2:1;execute("locate",{{"document",id},{"openPdf",!folder}});
    if(!m_busy)m_openAfterLocate=0;
}
void PdfController::showExport(bool folder){
    if(!openPath(m_lastExportPath,folder)){m_error=true;m_message=tr("La copia exportada ya no está en esa ubicación o no se pudo abrir. Exporta otra copia o revisa su carpeta.");emit changed();}
}
void PdfController::execute(const QString &action,const QVariantMap &values){
    if(m_busy||m_process.state()!=QProcess::NotRunning)return;
    m_cache=std::make_unique<QTemporaryDir>();if(!m_cache->isValid()){m_error=true;m_message=tr("No se pudo preparar la tarea. Revisa permisos y espacio libre.");emit changed();return;}
    auto request=QJsonObject::fromVariantMap(values);request["schemaVersion"]=1;request["op"]="pdf."+action;request["store"]=m_pendingStore.isEmpty()?storePath():m_pendingStore;request["cancelFile"]=QDir(m_cache->path()).filePath("cancel");
    if(QJsonDocument(request).toJson(QJsonDocument::Compact).size()>1024*1024){m_error=true;m_message=tr("La solicitud es demasiado grande. Reduce la selección.");emit changed();return;}
    auto program=QDir(QCoreApplication::applicationDirPath()).filePath("modules/documents/engine/DocumentWorker");
#ifdef Q_OS_WIN
    program+=".exe";
#endif
    auto environment=QProcessEnvironment::systemEnvironment();environment.remove("PYTHONHOME");environment.remove("PYTHONPATH");environment.insert("PYTHONNOUSERSITE","1");
    m_action=action;m_busy=true;m_error=false;m_cancelled=false;m_progress=0;m_received=0;m_buffer.clear();m_reply={};m_message=tr("Procesando en tu equipo…");if(action!="preview")m_result=QJsonObject{{"preview",m_result["preview"]},{"inspection",m_result["inspection"]}};else m_result={};
    m_task=m_tasks.beginExternal(tr("Herramientas PDF"),"pdf."+action,[this]{cancel();});
    m_process.setProcessEnvironment(environment);m_process.setProgram(program);m_process.setArguments({});m_process.start();m_process.write(QJsonDocument(request).toJson(QJsonDocument::Compact));m_process.closeWriteChannel();m_deadline.start(120000);emit changed();
}
void PdfController::receive(){
    const auto data=m_process.readAllStandardOutput();if(!m_busy)return;m_received+=data.size();if(m_received>16*1024*1024){m_process.kill();finish(false,tr("La respuesta excede el límite. Reduce el lote."));return;}m_buffer+=data;
    while(m_buffer.contains('\n')){const auto end=m_buffer.indexOf('\n');const auto line=m_buffer.left(end);m_buffer.remove(0,end+1);QJsonParseError error;const auto value=QJsonDocument::fromJson(line,&error).object();if(error.error!=QJsonParseError::NoError){m_process.kill();finish(false,tr("El motor PDF devolvió una respuesta inválida."));return;}if(value["type"]=="progress"){m_progress=qBound(0.0,value["progress"].toDouble(),1.0);m_message=value["message"].toString();m_deadline.start(120000);m_tasks.externalProgress(m_task,m_progress);emit changed();}else m_reply=value;}
}
void PdfController::finish(bool ok,const QString &text){if(!m_busy)return;m_deadline.stop();m_busy=false;m_error=!ok;m_message=text;if(!ok){m_pendingStore.clear();m_openAfterLocate=0;}if(ok)m_progress=1;const auto task=m_task;m_task.clear();if(!task.isEmpty())m_tasks.endExternal(task,ok?"succeeded":m_cancelled?"cancelled":"failed",QString(),ok?QString():text);emit changed();emit completed(ok);}
void PdfController::cancel(){if(!m_busy)return;m_cancelled=true;if(m_cache){QFile flag(QDir(m_cache->path()).filePath("cancel"));if(flag.open(QIODevice::WriteOnly))flag.write("cancel");}m_message=tr("Cancelando. Los originales externos se conservan.");const auto task=m_task;QTimer::singleShot(5000,this,[this,task]{if(m_busy&&task==m_task)m_process.kill();});emit changed();}
}
