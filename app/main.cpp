#include "services/Store.h"
#include "services/Settings.h"
#include "services/Logger.h"
#include "services/Volumes.h"
#include "services/TaskManager.h"
#include "services/Registry.h"
#include "ui/Hub.h"
#include "ui/archaeology/ArchaeologyController.h"
#include "core/archaeology/ProjectStore.h"
#include "ui/ToolFilter.h"
#include "ui/SymbolProvider.h"
#include "modules/catalog/CatalogController.h"
#include "modules/coordinates/CoordinateController.h"
#include "modules/transcription/TranscriptionController.h"
#include "modules/documents/DocumentController.h"
#include "modules/documents/DocumentLibraryController.h"
#include "modules/documents/PdfController.h"
#include "modules/inventory/InventoryController.h"
#include "modules/inventory/InventoryExplorer.h"
#include "UiChaos.h"
#include "shared/UiNetworkPolicy.h"
#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QJSValue>
#include <QQuickWindow>
#include <QQuickItem>
#include <QWheelEvent>
#include <QMouseEvent>
#include <QKeyEvent>
#include <QPointer>
#include <QLineF>
#include <QQuickStyle>
#include <QCommandLineParser>
#include <QStandardPaths>
#include <QJsonDocument>
#include <QJsonArray>
#include <QFile>
#include <QSaveFile>
#include <QDir>
#include <QTimer>
#include <QEventLoop>
#include <QElapsedTimer>
#include <QTranslator>
#include <QLibraryInfo>
#include <QFontDatabase>
#include <QIcon>
#include <QMutex>
#include <QMutexLocker>
#include <QLockFile>
#include <QLocalServer>
#include <QLocalSocket>
#include <QCryptographicHash>
#include <cstdio>

using namespace workbench;
namespace {
Logger *activeLogger=nullptr;
QStringList warnings;
QString warningRoute;
QMutex warningMutex;
QMutex sinkMutex;
void messages(QtMsgType type,const QMessageLogContext &,const QString &message){
    QString route;{QMutexLocker lock(&warningMutex);route=warningRoute;}
    {QMutexLocker lock(&sinkMutex);if(activeLogger)activeLogger->write(type==QtWarningMsg?"WARNING":type==QtDebugMsg?"DEBUG":type==QtInfoMsg?"INFO":"ERROR","qt.message",{{"message",message},{"route",route}});}
    if(type==QtWarningMsg||type==QtCriticalMsg){QMutexLocker lock(&warningMutex);if(warnings.size()<1000)warnings<<message;}
}
QStringList warningSnapshot(){QMutexLocker lock(&warningMutex);return warnings;}
QQuickItem *findVisualItem(QQuickItem *parent,const QString &name){
    if(parent->objectName()==name)return parent;
    for(auto child:parent->childItems())if(auto found=findVisualItem(child,name))return found;
    return nullptr;
}
class MessageCapture {
public:
    explicit MessageCapture(Logger &logger){QMutexLocker lock(&sinkMutex);activeLogger=&logger;m_previous=qInstallMessageHandler(messages);}
    ~MessageCapture(){qInstallMessageHandler(m_previous);QMutexLocker lock(&sinkMutex);activeLogger=nullptr;}
    MessageCapture(const MessageCapture &)=delete;
    MessageCapture &operator=(const MessageCapture &)=delete;
private:
    QtMessageHandler m_previous=nullptr;
};
void writeReport(const QString &path,const QJsonObject &data){
    if(path.isEmpty())return;QDir().mkpath(QFileInfo(path).absolutePath());QSaveFile file(path);
    if(file.open(QIODevice::WriteOnly)){file.write(QJsonDocument(data).toJson());file.commit();}
}
QJsonObject checkCatalogZoom(QQuickWindow *window){
    auto page=window->findChild<QObject*>("catalogWorkspace");auto view=window->findChild<QQuickItem*>("catalogPreview");auto photo=window->findChild<QQuickItem*>("catalogPreviewImage");
    if(!page||!view||!photo)return {{"ok",false},{"error","preview missing"}};
    QJsonArray checks;bool ok=true;
    auto settle=[](){QEventLoop events;QTimer::singleShot(35,&events,&QEventLoop::quit);events.exec();};
    for(int angle:{0,90,180,270}){
        page->setProperty("turn",angle);page->setProperty("zoom",3.0);settle();
        view->setProperty("contentX",(view->property("contentWidth").toDouble()-view->width())/2);view->setProperty("contentY",(view->property("contentHeight").toDouble()-view->height())/2);
        const QPointF scene=view->mapToScene({view->width()*.57,view->height()*.54}).toPoint();const auto before=photo->mapFromScene(scene);const QPointF normalized(before.x()/photo->width(),before.y()/photo->height());
        QWheelEvent wheel(scene,window->mapToGlobal(scene.toPoint()),QPoint(),QPoint(0,120),Qt::NoButton,Qt::NoModifier,Qt::NoScrollPhase,false);QCoreApplication::sendEvent(window,&wheel);settle();
        const auto after=photo->mapFromScene(scene);const double drift=QLineF(normalized,{after.x()/photo->width(),after.y()/photo->height()}).length();
        const double pixelDrift=QLineF(scene,photo->mapToScene({normalized.x()*photo->width(),normalized.y()*photo->height()})).length();
        const bool anchored=pixelDrift<=1.0&&qAbs(page->property("zoom").toDouble()-3.6)<1e-6;
        QWheelEvent backwards(scene,window->mapToGlobal(scene.toPoint()),QPoint(),QPoint(0,-120),Qt::NoButton,Qt::ControlModifier,Qt::NoScrollPhase,false);QCoreApplication::sendEvent(window,&backwards);QCoreApplication::processEvents();
        const bool reverse=qAbs(page->property("zoom").toDouble()-3.0)<1e-6;
        const bool horizontal=view->property("contentWidth").toDouble()>view->width()+5;
        const QString panProperty=horizontal?"contentX":"contentY";const double panBefore=view->property(panProperty.toLatin1()).toDouble();const QPointF movement=horizontal?QPointF(48,0):QPointF(0,48);
        auto mouse=[&](QEvent::Type type,const QPointF &pos,Qt::MouseButton button,Qt::MouseButtons buttons){QMouseEvent event(type,pos,window->mapToGlobal(pos.toPoint()),button,buttons,Qt::NoModifier);static quint64 timestamp=1000;event.setTimestamp(timestamp+=40);QCoreApplication::sendEvent(window,&event);settle();};
        mouse(QEvent::MouseButtonPress,scene,Qt::LeftButton,Qt::LeftButton);mouse(QEvent::MouseMove,scene+movement/3,Qt::NoButton,Qt::LeftButton);mouse(QEvent::MouseMove,scene+movement,Qt::NoButton,Qt::LeftButton);mouse(QEvent::MouseButtonRelease,scene+movement,Qt::LeftButton,Qt::NoButton);
        const bool dragged=qAbs(view->property(panProperty.toLatin1()).toDouble()-panBefore)>5;
        QMetaObject::invokeMethod(page,"fitView");QCoreApplication::processEvents();const bool fitted=page->property("turn").toInt()==angle&&qAbs(page->property("zoom").toDouble()-1)<1e-6&&qAbs(view->property("contentX").toDouble())<1e-6&&qAbs(view->property("contentY").toDouble())<1e-6;
        checks<<QJsonObject{{"rotation",angle},{"normalizedDrift",drift},{"screenPixelDrift",pixelDrift},{"toleranceScreenPixels",1.0},{"wheelAnchored",anchored},{"ctrlWheelReverse",reverse},{"dragPans",dragged},{"panBefore",panBefore},{"fitRetainsRotationAndResetsPan",fitted}};ok&=anchored&&reverse&&dragged&&fitted;
    }
    page->setProperty("turn",0);QMetaObject::invokeMethod(page,"fitView");return {{"ok",ok},{"checks",checks}};
}
}
int main(int argc,char **argv){
    QElapsedTimer startup;startup.start();QGuiApplication app(argc,argv);
    app.setOrganizationName("ADOCR");app.setApplicationName("archaeology-workbench");app.setApplicationVersion(WORKBENCH_VERSION);
    auto systemFont=QFontDatabase::systemFont(QFontDatabase::GeneralFont);
#ifdef Q_OS_WIN
    systemFont.setFamily(QFontDatabase::families().contains("Segoe UI Variable")?"Segoe UI Variable":"Segoe UI");
#endif
    app.setFont(systemFont);
    QQuickStyle::setStyle("ArchaeoHubStyle");QQuickWindow::setTextRenderType(QQuickWindow::QtTextRendering);
    QCommandLineParser parser;parser.setApplicationDescription("Modular archaeology workbench");parser.addHelpOption();parser.addVersionOption();
    for(const auto &name:{"data-dir","report","screenshot","route","theme","configure-tool","launch-tool","program","interpreter","export-icon","width","height","create-project","parent-folder","catalog-source","catalog-output","catalog-site","catalog-operation","catalog-project","coordinate-request","coordinate-export","coordinate-ui-options","ui-network-probe","document-request","document-export","library-request","library-ui-request","inventory-request","inventory-open","pdf-request","pdf-tab","pdf-preview-id","inventory-appearance","archaeology-project","archaeology-tab"})
        parser.addOption(QCommandLineOption(QStringList{name},QString("Value for %1").arg(name),"value"));
    parser.addOption({"self-check","Check installation without opening a window"});parser.addOption({"smoke-test","Render UI and exit"});
    parser.addOption({"palette","Open command palette during UI verification"});
    parser.addOption({"catalog-first","Select the first photo during isolated UI verification"});
    parser.addOption({"catalog-grid","Show the photo browser during isolated UI verification"});
    parser.addOption({"catalog-zoom-check","Check real pointer wheel events on synthetic catalog preview"});
    parser.addOption({"coordinate-demo","Convert explicit synthetic example points during UI verification"});
    parser.addOption({"chaos-test","Exercise rapid UI actions with isolated synthetic data"});
    parser.addOption({"chaos-iterations","Number of rapid UI actions","number","1500"});
    parser.addOption({"document-library","Open the document library workspace during UI verification"});
    parser.addOption({"inventory-entry","Show the material entry form during isolated UI verification"});
    parser.addOption({"inventory-correct","Correct an existing record during isolated UI verification","record"});parser.addOption({"inventory-correct-save","Save the opened correction during isolated UI verification"});
    parser.addOption({"inventory-explore","Locate this text during isolated UI verification","text"});parser.addOption({"inventory-explore-flow","Navigate, filter, correct and return during isolated UI verification"});parser.addOption({"inventory-lab","Open laboratory on the located item during isolated UI verification","action"});parser.addOption({"inventory-capture","Open the capture editor of the located material during isolated UI verification","method"});parser.addOption({"inventory-explore-photo","Open the first photo of the located material during isolated UI verification"});
    parser.addOption({"inventory-label-dialog","Show the MNCR label dialog during isolated UI verification","style"});
    parser.addOption({"inventory-chooser","Show the collection chooser during isolated UI verification"});parser.addOption({"inventory-collection","Open a built-in intake form during isolated UI verification","slug"});
    parser.addOption({"inventory-numbers","Show the artifact numbering dialog during isolated UI verification","preview-first"});
    parser.addOption({"inventory-forms","Show inventory form templates during isolated UI verification"});
    parser.addOption({"inventory-labels","Show inventory labels during isolated UI verification"});
    parser.addOption({"inventory-form-editor","Show the inventory field editor during isolated UI verification"});
    parser.addOption({"archaeology-demo","Crear un proyecto sintético para comprobar el espacio integrado"});
    parser.addOption({"archaeology-editor","Abrir el editor durante una comprobación de interfaz"});
    parser.addOption({"new-project-dialog","Open project creation preview during UI verification"});parser.process(app);
    QFile branding(":/resources/branding.json");branding.open(QIODevice::ReadOnly);const auto brand=QJsonDocument::fromJson(branding.readAll()).object();
    app.setApplicationDisplayName(brand.value("displayName").toString("ArchaeoHub"));
    SymbolProvider symbols;const QImage mark=symbols.requestImage("coordinates/0B7F6F",nullptr,QSize(128,128));app.setWindowIcon(QIcon(":/resources/app.ico"));
    if(parser.isSet("export-icon"))return mark.save(parser.value("export-icon"),"ICO")?0:1;
    const auto dataDirectory=parser.isSet("data-dir")?QFileInfo(parser.value("data-dir")).absoluteFilePath():QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation);
    // Un perfil alternativo explícito del Hub debe mantener sus preferencias e historial de transcripción fuera del perfil anterior.
    if(parser.isSet("data-dir")&&!qEnvironmentVariableIsSet("GAMBOA_CONFIG_DIR"))
        qputenv("GAMBOA_CONFIG_DIR",QDir(dataDirectory).filePath("transcription/configuration").toUtf8());
    if(!QDir().mkpath(dataDirectory)){writeReport(parser.value("report"),{{"ok",false},{"code","profile.unavailable"}});return 12;}
    QLockFile profileLock(QDir(dataDirectory).filePath(".archaeohub.lock"));profileLock.setStaleLockTime(0);
    auto identity=QFileInfo(dataDirectory).canonicalFilePath();
#ifdef Q_OS_WIN
    identity=identity.toCaseFolded();
#endif
    const auto serverName="archaeohub-"+QString::fromLatin1(QCryptographicHash::hash(identity.toUtf8(),QCryptographicHash::Sha256).toHex().left(32));
    if(!profileLock.tryLock(0)){
        if(profileLock.error()!=QLockFile::LockFailedError){writeReport(parser.value("report"),{{"ok",false},{"code","profile.lock_unavailable"}});std::fputs("No se pudo proteger el perfil de ArchaeoHub. Revisa los permisos.\n",stderr);return 12;}
        const bool command=parser.isSet("self-check")||parser.isSet("smoke-test")||parser.isSet("chaos-test")||parser.isSet("coordinate-request")||parser.isSet("pdf-request")||parser.isSet("document-request")||parser.isSet("library-request")||parser.isSet("inventory-request")||parser.isSet("configure-tool")||parser.isSet("launch-tool")||parser.isSet("create-project");
        bool activated=false;
        if(!command){QLocalSocket socket;socket.connectToServer(serverName);if(socket.waitForConnected(1000)){socket.write("activate\n");activated=socket.waitForBytesWritten(1000);}}
        writeReport(parser.value("report"),{{"ok",!command&&activated},{"alreadyRunning",true},{"code","profile.in_use"}});
        std::fputs("ArchaeoHub ya esta abierto con este perfil.\n",stderr);return !command&&activated?0:12;
    }
    QLocalServer instanceServer;instanceServer.setSocketOptions(QLocalServer::UserAccessOption);
    QLocalServer::removeServer(serverName);instanceServer.listen(serverName);
    try{
        Logger logger(dataDirectory);MessageCapture capture(logger);
        Store store(dataDirectory);Settings settings(dataDirectory);Volumes volumes(store);TaskManager tasks(store);
        Registry registry(store,volumes,dataDirectory);Hub hub(store,registry,volumes,tasks,logger,app.applicationDisplayName(),app.applicationVersion());
        QObject::connect(&hub,&Hub::changed,&app,[&hub]{QMutexLocker lock(&warningMutex);warningRoute=hub.route();});
        if(parser.isSet("theme"))settings.setTheme(parser.value("theme"));
        QTranslator translator;if(QLocale().language()==QLocale::English&&translator.load(":/translations/workbench_en.qm"))app.installTranslator(&translator);
        // Los botones estándar de Qt (Cerrar, Cancelar…) salían en inglés: el archivo se distribuía sin cargarse.
        QTranslator qtSpanish;if(QLocale().language()!=QLocale::English&&(qtSpanish.load("qtbase_es",QCoreApplication::applicationDirPath()+"/translations")||qtSpanish.load("qtbase_es",QLibraryInfo::path(QLibraryInfo::TranslationsPath))))app.installTranslator(&qtSpanish);
        if(parser.isSet("configure-tool")||parser.isSet("self-check")||parser.isSet("launch-tool")||parser.isSet("create-project")){
            volumes.refresh();QEventLoop wait;QTimer timeout;timeout.setSingleShot(true);
            QObject::connect(&volumes,&Volumes::changed,&wait,[&]{if(!volumes.refreshing())wait.quit();});
            QObject::connect(&timeout,&QTimer::timeout,&wait,&QEventLoop::quit);timeout.start(12000);wait.exec();
            if(!volumes.hasSnapshot()){
                writeReport(parser.value("report"),{{"ok",false},{"error","volume.probe_timeout"},{"volumeProbeComplete",false}});return 8;
            }
            if(parser.isSet("configure-tool")){
                const auto error=registry.configure(parser.value("configure-tool"),parser.value("program"),parser.value("interpreter"));
                if(!error.isEmpty()){writeReport(parser.value("report"),{{"ok",false},{"error",error}});return 3;}
            }
            if(parser.isSet("self-check")){
                writeReport(parser.value("report"),{{"ok",registry.rowCount()>=1},{"qtVersion",qVersion()},{"schemaVersion",1},
                    {"registeredTools",registry.rowCount()},{"volumeProbeComplete",true},{"volumes",volumes.snapshot().size()},{"startupMs",startup.elapsed()}});
                return registry.rowCount()>=1?0:4;
            }
            if(parser.isSet("launch-tool")){
                const auto result=hub.openTool(parser.value("launch-tool"));writeReport(parser.value("report"),QJsonObject::fromVariantMap(result));
                return result["ok"].toBool()?0:6;
            }
            if(parser.isSet("create-project")){
                const bool started=hub.createProject(QUrl::fromLocalFile(parser.value("parent-folder")),parser.value("create-project"));
                if(started){
                    QEventLoop creation;QTimer deadline;deadline.setSingleShot(true);
                    QObject::connect(&hub,&Hub::changed,&creation,[&]{if(!hub.creatingProject())creation.quit();});
                    QObject::connect(&deadline,&QTimer::timeout,&creation,&QEventLoop::quit);deadline.start(30000);creation.exec();
                }
                const bool ok=started&&!hub.creatingProject()&&!hub.noticeError();
                writeReport(parser.value("report"),{{"ok",ok},{"message",hub.notice()},{"folders",hub.projectFolders().size()},{"projects",hub.projects().size()}});
                return ok?0:7;
            }
            return 0;
        }
        ToolFilter filter;filter.setSourceModel(&registry);
        catalog::CatalogController catalog(tasks,dataDirectory);
        documents::PdfController pdfWorkspace(tasks,dataDirectory);
        documents::DocumentController documents(tasks,dataDirectory);
        documents::DocumentLibraryController documentLibrary(tasks,dataDirectory);
        documents::DocumentLibraryController documentConversion(tasks,dataDirectory,nullptr,11434,true);
        inventory::InventoryController inventory(tasks,dataDirectory);
        transcription::TranscriptionController transcription(tasks,dataDirectory,store.installation("workbench.transcription").value("program").toMap().value("absoluteHint").toString());
        coordinates::CoordinateController coordinates(tasks,dataDirectory);
        auto readLibraryRequest=[&](const QString &path){QFile file(path);if(!file.open(QIODevice::ReadOnly)||file.size()>1024*1024)return QJsonObject();return QJsonDocument::fromJson(file.readAll()).object();};
        auto addLibraryInputs=[&](const QJsonObject &request){QVariantList urls;for(const auto &path:request["paths"].toArray())urls<<QUrl::fromLocalFile(path.toString());(request["conversionOnly"].toBool()?documentConversion:documentLibrary).addInputs(urls);};
        const auto libraryUiRequest=parser.isSet("library-ui-request")?readLibraryRequest(parser.value("library-ui-request")):QJsonObject();
        const bool conversionUi=libraryUiRequest["conversionOnly"].toBool();
        if(parser.isSet("inventory-request")){
            QFile input(parser.value("inventory-request"));if(!input.open(QIODevice::ReadOnly)||input.size()>2*1024*1024)return 14;
            const auto request=QJsonDocument::fromJson(input.readAll()).object();QEventLoop operation;QTimer deadline;deadline.setSingleShot(true);bool ok=false;
            QObject::connect(&inventory,&inventory::InventoryController::completed,&operation,[&](bool succeeded){ok=succeeded;operation.quit();});QObject::connect(&deadline,&QTimer::timeout,&operation,&QEventLoop::quit);
            inventory.request(request);if(inventory.busy()){deadline.start(190000);operation.exec();}if(inventory.busy()){inventory.cancel();ok=false;}
            auto result=inventory.lastResult();result["ok"]=ok;result["message"]=inventory.message();writeReport(parser.value("report"),result);return ok?0:14;
        }
        if(parser.isSet("library-request")){
            const auto request=readLibraryRequest(parser.value("library-request"));addLibraryInputs(request);QEventLoop operation;QTimer deadline;deadline.setSingleShot(true);bool ok=false;
            auto &controller=request["conversionOnly"].toBool()?documentConversion:documentLibrary;
            QObject::connect(&controller,&documents::DocumentLibraryController::completed,&operation,[&](bool succeeded){ok=succeeded;operation.quit();});QObject::connect(&deadline,&QTimer::timeout,&operation,&QEventLoop::quit);
            controller.analyze();if(controller.busy()){deadline.start(250000);operation.exec();}if(controller.busy()){controller.cancel();ok=false;}
            if(ok&&request["research"].toBool()){
                ok=false;controller.enrich(request["model"].toString());if(controller.busy()){deadline.start(3600000);operation.exec();}if(controller.busy()){controller.cancel();ok=false;}
            }
            if(ok&&!request["destination"].toString().isEmpty()){
                ok=false;controller.exportLibrary(QUrl::fromLocalFile(request["destination"].toString()),request["automaticLinks"].toBool(true));if(controller.busy()){deadline.start(250000);operation.exec();}if(controller.busy()){controller.cancel();ok=false;}
            }
            writeReport(parser.value("report"),{{"ok",ok},{"ready",controller.readyCount()},{"failed",controller.failedCount()},{"research",controller.hasAnalysis()},{"connections",QJsonArray::fromVariantList(controller.connections())},{"topics",QJsonArray::fromVariantList(controller.topics())},{"rows",QJsonArray::fromVariantList(controller.rows())},{"folder",controller.resultFolder()},{"message",controller.message()}});return ok?0:13;
        }
        if(parser.isSet("pdf-request")){
            QFile input(parser.value("pdf-request"));if(!input.open(QIODevice::ReadOnly)||input.size()>1024*1024)return 12;
            const auto request=QJsonDocument::fromJson(input.readAll()).object();QEventLoop operation;QTimer deadline;deadline.setSingleShot(true);bool ok=false;
            QObject::connect(&pdfWorkspace,&documents::PdfController::completed,&operation,[&](bool succeeded){ok=succeeded;operation.quit();});
            QObject::connect(&deadline,&QTimer::timeout,&operation,&QEventLoop::quit);
            pdfWorkspace.execute(request["action"].toString(),request["values"].toObject().toVariantMap());
            if(pdfWorkspace.busy()){deadline.start(600000);operation.exec();}if(pdfWorkspace.busy())pdfWorkspace.cancel();
            auto report=QJsonObject::fromVariantMap(pdfWorkspace.result());report["ok"]=ok;report["message"]=pdfWorkspace.message();writeReport(parser.value("report"),report);return ok?0:12;
        }
        if(parser.isSet("document-request")){
            QFile input(parser.value("document-request"));if(!input.open(QIODevice::ReadOnly)||input.size()>65536)return 12;
            const auto request=QJsonDocument::fromJson(input.readAll()).object();QEventLoop models;QTimer deadline;deadline.setSingleShot(true);
            QObject::connect(&documents,&documents::DocumentController::changed,&models,&QEventLoop::quit);
            QObject::connect(&deadline,&QTimer::timeout,&models,&QEventLoop::quit);documents.initialize();deadline.start(15000);models.exec();
            if(!request["model"].toString().isEmpty())documents.setModel(request["model"].toString());
            QVariantList files;for(const auto &file:request["paths"].toArray())files<<QUrl::fromLocalFile(file.toString());documents.addFiles(files);
            bool succeeded=false;QEventLoop operation;
            QObject::connect(&documents,&documents::DocumentController::completed,&operation,[&](bool ok){succeeded=ok;operation.quit();});
            QObject::connect(&deadline,&QTimer::timeout,&operation,&QEventLoop::quit);documents.generate(request["detailed"].toBool());
            if(documents.busy()){deadline.start(3600000);operation.exec();}if(documents.busy())documents.cancel();
            if(succeeded&&parser.isSet("document-export"))documents.exportSummary(QUrl::fromLocalFile(parser.value("document-export")));
            writeReport(parser.value("report"),{{"ok",succeeded},{"model",documents.model()},{"summary",documents.summary()},{"message",documents.message()},{"warnings",QJsonArray::fromStringList(documents.warnings())},{"files",documents.files().size()}});return succeeded?0:12;
        }
        if(parser.isSet("coordinate-request")){
            QFile input(parser.value("coordinate-request"));if(!input.open(QIODevice::ReadOnly)||input.size()>8*1024*1024)return 11;
            const auto request=QJsonDocument::fromJson(input.readAll()).object();QEventLoop operation;QTimer deadline;deadline.setSingleShot(true);
            QObject::connect(&coordinates,&coordinates::CoordinateController::changed,&operation,[&]{if(!coordinates.busy())operation.quit();});
            QObject::connect(&deadline,&QTimer::timeout,&operation,&QEventLoop::quit);
            const bool started=coordinates.request(request);if(started&&coordinates.busy()){deadline.start(190000);operation.exec();}
            if(parser.isSet("coordinate-export"))coordinates.exportFile(QUrl::fromLocalFile(parser.value("coordinate-export")),"csv");
            const bool ok=started&&!coordinates.busy()&&!coordinates.error();auto report=coordinates.lastResult();report["ok"]=ok;report["message"]=coordinates.message();report["code"]=coordinates.technicalCode();writeReport(parser.value("report"),report);return ok?0:11;
        }
        workbench::archaeology::ArchaeologyController archaeologyWorkspace;
        if(parser.isSet("archaeology-demo")){
            if(!parser.isSet("smoke-test")||!parser.isSet("data-dir"))return 11;
            const auto folder=QUrl::fromLocalFile(dataDirectory);
            if(!archaeologyWorkspace.open(folder,"QA-SYNTHETIC","Prueba de integración"))return 11;
            const QVariantMap pit{{"kind","pit"},{"originalId","0007"},{"title","Pozo de prueba"},{"workState","executed"},{"reviewState","pending"},
                {"data",QVariantMap{{"longitude",-84.1},{"latitude",9.95},{"sourceCrs","EPSG:4326"}}}};
            if(!archaeologyWorkspace.execute("save",{{"record",pit},{"actor","QA"},{"reason","Datos sintéticos para verificar la integración"}}))return 11;
            const auto pitId=archaeologyWorkspace.records().first().toMap().value("id");
            const QVariantMap level{{"kind","context"},{"originalId","01"},{"title","Nivel de prueba"},{"parentId",pitId},
                {"data",QVariantMap{{"depthTop",0},{"depthBottom",20},{"depthUnit","cm"}}}};
            if(!archaeologyWorkspace.execute("save",{{"record",level},{"actor","QA"},{"reason","Contexto sintético"}}))return 11;
            if(!archaeologyWorkspace.execute("transform",{{"id",pitId},{"actor","QA"}}))return 11;
            if(!archaeologyWorkspace.execute("task",{{"action","enqueue"},{"name","Verificar ficha del pozo 0007"},{"type","manual"},
                {"items",QVariantList{QVariantMap{{"title","Comprobar profundidad y registro fotográfico"},{"path","Revisión"}}}},
                {"metadata",QVariantMap{{"responsible","QA"}}}}))return 11;
            const auto projectDirectory=QDir(dataDirectory).filePath("QA-SYNTHETIC");
            if(!archaeologyWorkspace.close())return 11;
            {
                workbench::archaeology::ProjectStore synthetic(projectDirectory);
                synthetic.updateProject({{"revision",synthetic.project().value("revision")},{"demo",true}},"QA","Identificar datos de demostración");
            }
            if(!archaeologyWorkspace.open(QUrl::fromLocalFile(projectDirectory),{},{}))return 11;
            hub.navigate("archaeology");
        }
        if(parser.isSet("archaeology-project")){
            if(!archaeologyWorkspace.open(QUrl::fromLocalFile(parser.value("archaeology-project")),{},{}))return 11;
            hub.navigate("archaeology");
        }
        LocalUiNetworkFactory uiNetworkPolicy;QQmlApplicationEngine engine;engine.setNetworkAccessManagerFactory(&uiNetworkPolicy);engine.addImageProvider("symbols",new SymbolProvider);
        // Estilo propio sobre Basic: sólo redefine Dialog y Popup (ui/style/ArchaeoHubStyle),
        // para la entrada/salida de DESIGN.md §22. Todo lo demás cae solo al estilo Basic.
        engine.addImportPath(QStringLiteral("qrc:/ui/style"));
        if(parser.isSet("ui-network-probe")){
            const QUrl probe(parser.value("ui-network-probe"));if(!parser.isSet("smoke-test")||probe.scheme()!="http"||probe.host()!="127.0.0.1")return 11;
            auto reply=engine.networkAccessManager()->get(QNetworkRequest(probe));QObject::connect(reply,&QNetworkReply::finished,reply,&QObject::deleteLater);
        }
        engine.rootContext()->setContextProperty("hub",&hub);engine.rootContext()->setContextProperty("preferences",&settings);
        engine.rootContext()->setContextProperty("toolModel",&registry);engine.rootContext()->setContextProperty("toolFilter",&filter);
        engine.rootContext()->setContextProperty("volumes",&volumes);engine.rootContext()->setContextProperty("tasks",&tasks);
        engine.rootContext()->setContextProperty("catalog",&catalog);engine.rootContext()->setContextProperty("coordinates",&coordinates);
        engine.rootContext()->setContextProperty("transcription",&transcription);
        engine.rootContext()->setContextProperty("pdfWorkspace",&pdfWorkspace);
        engine.rootContext()->setContextProperty("documents",&documents);
        engine.rootContext()->setContextProperty("documentLibrary",&documentLibrary);
        engine.rootContext()->setContextProperty("documentConversion",&documentConversion);
        inventory::InventoryExplorer explorer(dataDirectory);QObject::connect(&inventory,&inventory::InventoryController::changed,&explorer,[&]{explorer.setDatabase(inventory.databasePath());});
        engine.rootContext()->setContextProperty("inventory",&inventory);engine.rootContext()->setContextProperty("explorer",&explorer);
        engine.rootContext()->setContextProperty("archaeologyWorkspace",&archaeologyWorkspace);
        if(parser.isSet("route"))hub.navigate(parser.value("route"));
        engine.load(QUrl("qrc:/ui/Main.qml"));
        if(engine.rootObjects().isEmpty()){writeReport(parser.value("report"),{{"ok",false},{"qmlWarnings",QJsonArray::fromStringList(warningSnapshot())}});return 2;}
        auto window=qobject_cast<QQuickWindow*>(engine.rootObjects().first());
        if(parser.isSet("archaeology-tab")||parser.isSet("archaeology-editor")){
            if(!parser.isSet("smoke-test"))return 11;
            QTimer::singleShot(150,&app,[&]{
                auto page=window->findChild<QObject*>("archaeologyPage");
                if(!page)return;
                if(parser.isSet("archaeology-tab"))QMetaObject::invokeMethod(page,"showTab",Q_ARG(QVariant,QVariant(parser.value("archaeology-tab").toInt())));
                if(parser.isSet("archaeology-editor")&&!archaeologyWorkspace.records().isEmpty())
                    QMetaObject::invokeMethod(page,"edit",Q_ARG(QVariant,archaeologyWorkspace.records().first()));
            });
        }
        window->setIcon(app.windowIcon());
        QObject::connect(&instanceServer,&QLocalServer::newConnection,window,[&]{while(instanceServer.hasPendingConnections()){
            auto socket=instanceServer.nextPendingConnection();socket->setReadBufferSize(64);
            auto receive=[socket,window]{if(!socket->canReadLine())return;const auto message=socket->readLine(64);if(message=="activate\n"){if(window->visibility()==QWindow::Minimized)window->showNormal();window->raise();window->requestActivate();}socket->disconnectFromServer();};
            QObject::connect(socket,&QLocalSocket::readyRead,window,receive);QObject::connect(socket,&QLocalSocket::disconnected,socket,&QObject::deleteLater);QTimer::singleShot(1500,socket,&QLocalSocket::disconnectFromServer);receive();
        }});
        if(parser.isSet("width"))window->setWidth(parser.value("width").toInt());if(parser.isSet("height"))window->setHeight(parser.value("height").toInt());
        const auto readyMs=startup.elapsed();logger.write("INFO","app.ready",{{"version",app.applicationVersion()},{"startupMs",readyMs}});
        if(parser.isSet("chaos-test")){
            if(!parser.isSet("data-dir")||!parser.isSet("report"))return 11;
            QTimer::singleShot(200,&app,[&]{startUiChaos(window,QDir(dataDirectory).filePath("chaos-fixtures"),qBound(100,parser.value("chaos-iterations").toInt(),5000),1374,
                {hub,settings,tasks,catalog,coordinates,transcription,documents,documentLibrary,documentConversion,inventory},[&](QJsonObject report){report["qmlWarnings"]=QJsonArray::fromStringList(warningSnapshot());report["ok"]=report["ok"].toBool()&&warningSnapshot().isEmpty();writeReport(parser.value("report"),report);app.exit(report["ok"].toBool()?0:5);});});
        }
        if(parser.isSet("palette"))QTimer::singleShot(200,&app,[window]{QMetaObject::invokeMethod(window,"openCommandPalette");});
        if(parser.isSet("new-project-dialog"))QTimer::singleShot(200,&app,[window]{QMetaObject::invokeMethod(window,"openNewProject");});
        if(parser.isSet("coordinate-ui-options")){
            if(!parser.isSet("smoke-test")||hub.route()!="tool/workbench.coordinates")return 11;
            QFile input(parser.value("coordinate-ui-options"));if(!input.open(QIODevice::ReadOnly)||input.size()>4096)return 11;
            const auto options=QJsonDocument::fromJson(input.readAll()).object();
            QTimer::singleShot(150,&app,[window,options]{
                if(auto page=window->findChild<QObject*>("coordinateWorkspace")){
                    page->setProperty("batch",options["batch"].toBool());
                    for(const auto &name:{"coordinateInputFormat","coordinateOutputFormat"})
                        if(auto field=page->findChild<QObject*>(name))field->setProperty("currentIndex",qBound(0,options[QString::fromLatin1(name)].toInt(),2));
                }
            });
            if(options["crsPicker"].toBool()){
                auto timer=new QTimer(window);timer->setInterval(100);
                QObject::connect(timer,&QTimer::timeout,window,[window,options,timer,&coordinates]{
                    if(coordinates.busy())return;
                    timer->stop();timer->deleteLater();
                    if(auto page=window->findChild<QObject*>("coordinateWorkspace")){
                        if(auto field=page->findChild<QObject*>("coordinateCrsGroup"))field->setProperty("currentIndex",qBound(0,options["crsGroup"].toInt(),8));
                        if(auto field=page->findChild<QObject*>("coordinateCrsQuery"))field->setProperty("text",options["crsQuery"].toString());
                        QMetaObject::invokeMethod(page,"pick",Q_ARG(QVariant,QVariant("source")));
                    }
                });timer->start();
            }
        }
        auto pdfPreviewStarted=std::make_shared<bool>(false);
        if(parser.isSet("pdf-tab"))QTimer::singleShot(50,&app,[&]{if(auto page=window->findChild<QObject*>("documentWorkspace"))page->setProperty("currentTab",3);});
        if(parser.isSet("pdf-preview-id")){
            auto timer=new QTimer(window);timer->setInterval(100);
            QObject::connect(timer,&QTimer::timeout,window,[&,timer,pdfPreviewStarted]{if(pdfWorkspace.busy())return;if(auto page=window->findChild<QObject*>("pdfWorkspace")){timer->stop();timer->deleteLater();*pdfPreviewStarted=true;page->setProperty("selectedId",parser.value("pdf-preview-id"));pdfWorkspace.execute("preview",{{"document",parser.value("pdf-preview-id")},{"page",1}});}});timer->start();
        }
        if(parser.isSet("document-library")||parser.isSet("library-ui-request"))QTimer::singleShot(50,&app,[&]{if(auto page=window->findChild<QObject*>("documentWorkspace"))page->setProperty("currentTab",conversionUi?2:1);});
        if(parser.isSet("library-ui-request"))QTimer::singleShot(150,&app,[&]{
            addLibraryInputs(libraryUiRequest);
            if(libraryUiRequest["research"].toBool()){
                auto started=std::make_shared<bool>(false);
                QObject::connect(&documentLibrary,&documents::DocumentLibraryController::completed,&app,[&,started](bool ok){
                    if(!ok)return;if(!*started){*started=true;documentLibrary.enrich(libraryUiRequest["model"].toString());}
                    else if(auto page=window->findChild<QObject*>("documentLibraryWorkspace"))QMetaObject::invokeMethod(page,"showPreview",Q_ARG(QVariant,QVariant("documents")),Q_ARG(QVariant,QVariant(0)));
                });
            }
            (conversionUi?documentConversion:documentLibrary).analyze();
        });
        if(parser.isSet("inventory-open"))QTimer::singleShot(100,&app,[&]{inventory.open(QUrl::fromLocalFile(parser.value("inventory-open")));});
        if(parser.isSet("inventory-entry"))QTimer::singleShot(300,&app,[&]{if(auto page=window->findChild<QObject*>("inventoryWorkspace"))QMetaObject::invokeMethod(page,"openEntry");});
        if(parser.isSet("inventory-numbers")){
            auto step=std::make_shared<int>(0);
            QObject::connect(&inventory,&inventory::InventoryController::completed,&app,[&,step](bool ok){
                if(!ok||!inventory.opened())return;
                if(*step==0){*step=1;if(auto page=window->findChild<QObject*>("inventoryWorkspace"))QMetaObject::invokeMethod(page,"openNumbers");}
                else if(*step==1&&inventory.operation()=="numbers.open"){*step=2;if(auto field=window->findChild<QObject*>("numbersNewFirst"))field->setProperty("text",parser.value("inventory-numbers"));
                    inventory.executeForm("numbers.preview",{{"first",parser.value("inventory-numbers")}});}
            });
        }
        if(parser.isSet("inventory-chooser"))QTimer::singleShot(300,&app,[&]{if(auto page=window->findChild<QObject*>("inventoryWorkspace"))QMetaObject::invokeMethod(page,"openChooser");});
        if(parser.isSet("inventory-collection")){
            auto started=std::make_shared<bool>(false);
            QObject::connect(&inventory,&inventory::InventoryController::completed,&app,[&,started](bool ok){
                if(!ok||*started||!inventory.opened())return;
                *started=true;if(auto page=window->findChild<QObject*>("inventoryWorkspace"))QMetaObject::invokeMethod(page,"openCollection",Q_ARG(QVariant,QVariant(parser.value("inventory-collection"))));
            });
        }
        if(parser.isSet("inventory-correct")){
            auto step=std::make_shared<int>(0);
            QObject::connect(&inventory,&inventory::InventoryController::completed,&app,[&,step](bool ok){
                if(!ok||!inventory.opened())return;
                if(*step==0){*step=1;inventory.executeForm("forms.record",{{"record",parser.value("inventory-correct")}});}
                else if(*step==1&&inventory.operation()=="forms.record"){*step=2;if(auto page=window->findChild<QObject*>("inventoryWorkspace"))QMetaObject::invokeMethod(page,"correct",Q_ARG(QVariant,QVariant(inventory.formResult()["recordInfo"])));
                    if(parser.isSet("inventory-correct-save"))QTimer::singleShot(300,&app,[&]{if(auto forms=window->findChild<QObject*>("inventoryFormsWorkspace"))QMetaObject::invokeMethod(forms,"saveAnswers");});}
            });
        }
        if(parser.isSet("inventory-explore")){
            auto started=std::make_shared<bool>(false);
            QObject::connect(&inventory,&inventory::InventoryController::completed,&app,[&,started](bool ok){
                if(!ok||*started||!inventory.opened())return;
                *started=true;if(auto page=window->findChild<QObject*>("inventoryWorkspace"))QMetaObject::invokeMethod(page,"openExplorer",Q_ARG(QVariant,QVariant(QString())));
                // Simula un lector USB: teclas en el campo con foco y Enter final.
                QTimer::singleShot(2500,&app,[&]{
                    QPointer<QQuickItem> field=findVisualItem(window->contentItem(),"inventoryScanField");
                    window->setProperty("inventoryScanFocus",field&&field->hasActiveFocus());
                    for(const auto c:parser.value("inventory-explore"))if(field){QKeyEvent key(QEvent::KeyPress,0,Qt::NoModifier,QString(c));QCoreApplication::sendEvent(field,&key);}
                    if(field){QKeyEvent enter(QEvent::KeyPress,Qt::Key_Return,Qt::NoModifier,"\r");QCoreApplication::sendEvent(field,&enter);}
                });
                if(parser.isSet("inventory-explore-flow")){
                    // Recorrido sintético: cada paso espera la respuesta del anterior.
                    auto trace=std::make_shared<QStringList>();int at=6000;
                    const auto note=[&,trace]{
                        auto view=window->findChild<QObject*>("inventoryExplorer");if(!view)return;
                        const auto plain=[view](const char *name){const auto value=view->property(name);return value.canConvert<QJSValue>()?value.value<QJSValue>().toVariant():value;};
                        const auto shown=plain("view").toMap(),records=shown["records"].toMap();
                        trace->append(shown["view"].toString()+"|"+shown["title"].toString()+"|"+plain("record").toMap()["title"].toString()+"|"+records["total"].toString()+"|"+QString::number(plain("history").toList().size())+"|"+view->property("notice").toString());
                        window->setProperty("inventoryExplorerTrace",*trace);
                    };
                    const auto act=[&,note](int when,const char *method,QVariantList values=QVariantList()){QTimer::singleShot(when,&app,[&,note,method,values]{note();if(auto view=window->findChild<QObject*>("inventoryExplorer")){
                        if(values.isEmpty())QMetaObject::invokeMethod(view,method);else if(values.size()==1)QMetaObject::invokeMethod(view,method,Q_ARG(QVariant,values[0]));else QMetaObject::invokeMethod(view,method,Q_ARG(QVariant,values[0]),Q_ARG(QVariant,values[1]));}});};
                    act(at,"step",{1});act(at+=1800,"openContainer",{1});act(at+=1800,"filter",{QString("collection"),QString("carbon")});act(at+=1800,"goBack");
                    QTimer::singleShot(at+=1800,&app,[&,note]{note();auto view=window->findChild<QObject*>("inventoryExplorer");if(!view)return;
                        const auto shown=view->property("view");const auto box=(shown.canConvert<QJSValue>()?shown.value<QJSValue>().toVariant():shown).toMap();
                        inventory.executeForm("labels.location",{{"label",box["label"]},{"location","Estante nuevo"}});});
                    act(at+=3500,"goBack");QTimer::singleShot(at+=1800,&app,note);
                }
                if(parser.isSet("inventory-lab")){
                    const auto wanted=parser.value("inventory-lab");
                    const auto onLab=[&](auto work){if(auto lab=window->findChild<QObject*>("inventoryLab"))work(lab);};
                    QTimer::singleShot(5500,&app,[&,wanted]{auto view=window->findChild<QObject*>("inventoryExplorer");if(!view)return;
                        const auto plain=[view](const char *name){const auto value=view->property(name);return (value.canConvert<QJSValue>()?value.value<QJSValue>().toVariant():value).toMap();};
                        const auto record=plain("record");QVariantMap target;
                        if(!record.isEmpty())target={{"records",QVariantList{record["id"]}}};else target={{"container",plain("view")["id"]}};
                        QMetaObject::invokeMethod(view,"labRequested",Q_ARG(QVariant,target),Q_ARG(QString,wanted.section(':',0,0)));});
                    QTimer::singleShot(8000,&app,[&,onLab,wanted]{onLab([&](QObject *lab){
                        if(auto field=window->findChild<QObject*>("labResponsible"))field->setProperty("text","Persona de prueba");
                        if(auto field=window->findChild<QObject*>("labDestination"))field->setProperty("text","099");
                        if(auto field=window->findChild<QObject*>("labReason"))field->setProperty("text","Motivo de prueba");
                        if(wanted.contains(":review"))QMetaObject::invokeMethod(lab,"review");
                        if(wanted.contains(":save"))QMetaObject::invokeMethod(lab,"apply");});});
                    QTimer::singleShot(11000,&app,[&,wanted]{const auto index=wanted.endsWith(":log")?1:wanted.endsWith(":balance")?2:0;if(auto tabs=window->findChild<QObject*>("labViews"))tabs->setProperty("currentIndex",index);});
                }
                if(parser.isSet("inventory-capture"))QTimer::singleShot(6500,&app,[&]{if(auto view=window->findChild<QObject*>("inventoryCaptures")){const auto wanted=parser.value("inventory-capture");if(wanted!="view"){QMetaObject::invokeMethod(view,"create",Q_ARG(QVariant,QVariant(wanted.section('=',0,0))));
                        if(wanted.contains('='))if(auto editor=window->findChild<QObject*>("captureEditor")){editor->setProperty("folder",wanted.section('=',1));QMetaObject::invokeMethod(editor,"save");}}
                    else if(auto panel=window->findChild<QObject*>("inventoryInspector"))if(auto flick=panel->property("contentItem").value<QObject*>())flick->setProperty("contentY",view->property("y"));}});
                if(parser.isSet("inventory-explore-photo"))QTimer::singleShot(5500,&app,[&]{if(auto view=window->findChild<QObject*>("inventoryExplorer"))QMetaObject::invokeMethod(view,"showPhoto",Q_ARG(QVariant,QVariant(0)));});
            });
        }
        if(parser.isSet("inventory-label-dialog")){
            auto step=std::make_shared<int>(0);
            QObject::connect(&inventory,&inventory::InventoryController::completed,&app,[&,step](bool ok){
                if(!ok||!inventory.opened()||*step>1)return;
                auto page=window->findChild<QObject*>("inventoryWorkspace");auto forms=window->findChild<QObject*>("inventoryFormsWorkspace");
                if(*step==0){*step=1;QMetaObject::invokeMethod(page,"openForms");}
                else{*step=2;QMetaObject::invokeMethod(forms,"showTab",Q_ARG(QVariant,QVariant(2)));QMetaObject::invokeMethod(forms,"printLabels",Q_ARG(QVariant,QVariant(parser.value("inventory-label-dialog"))),Q_ARG(QVariant,QVariant(QVariantList{})));}
            });
        }
        if(parser.isSet("inventory-appearance")){
            auto started=std::make_shared<bool>(false);
            QObject::connect(&inventory,&inventory::InventoryController::completed,&app,[&,started](bool ok){
                if(!ok||*started||inventory.operation()!="labels.preview")return;
                *started=true;
                QTimer::singleShot(100,window,[&,window]{
                    auto appearance=window->findChild<QObject*>("qrAppearance");if(!appearance)return;
                    const auto mode=parser.value("inventory-appearance");
                    if(mode=="contrast"){
                        appearance->setProperty("foregroundColor",QColor("#ffffff"));appearance->setProperty("backgroundColor",QColor("#000000"));
                        auto forms=window->findChild<QObject*>("inventoryFormsWorkspace");const auto label=inventory.workspace()["labels"].toList().last();
                        forms->setProperty("selection",QVariantMap{});QMetaObject::invokeMethod(forms,"selectLabel",Q_ARG(QVariant,label));
                        QTimer::singleShot(500,window,[window,appearance,forms,label]{
                            window->setProperty("invalidColorSelectionOK",forms->property("selection").toMap()["id"]==label.toMap()["id"]&&!appearance->property("contrastValid").toBool());
                            appearance->setProperty("foregroundColor",QColor("#17365d"));appearance->setProperty("backgroundColor",QColor("#ffffff"));
                        });
                    }else{
                        QMetaObject::invokeMethod(appearance,"openPalette",Q_ARG(QVariant,QVariant(false)));
                        if(mode=="palette")return;
                        QTimer::singleShot(100,window,[window,appearance,mode]{
                            if(auto swatch=findVisualItem(window->contentItem(),"qrPaletteSwatch3"))QMetaObject::invokeMethod(swatch,"clicked");
                            if(mode=="custom"||mode=="custom-apply"){
                                QMetaObject::invokeMethod(appearance,"openCustomPicker");
                                if(mode=="custom-apply")QTimer::singleShot(100,window,[window]{if(auto picker=window->findChild<QObject*>("qrCustomColorDialog")){
                                    picker->setProperty("selectedColor",QColor("#49305f"));QMetaObject::invokeMethod(picker,"accepted");QMetaObject::invokeMethod(picker,"close");
                                }});
                            }
                        });
                    }
                });
            });
        }
        if(parser.isSet("inventory-forms")||parser.isSet("inventory-labels")||parser.isSet("inventory-form-editor")){
            auto started=std::make_shared<bool>(false);
            QObject::connect(&inventory,&inventory::InventoryController::completed,&app,[&,started](bool ok){
                if(!ok)return;
                if(!*started&&inventory.opened()){
                    *started=true;
                    if(auto page=window->findChild<QObject*>("inventoryWorkspace"))QMetaObject::invokeMethod(page,"openForms");
                }else if(parser.isSet("inventory-form-editor")&&inventory.operation()=="forms.open"){
                    if(auto page=window->findChild<QObject*>("inventoryFormsWorkspace")){
                        QMetaObject::invokeMethod(page,"openEditor");
                        QTimer::singleShot(150,&app,[window]{
                            QPointer<QQuickItem> field=findVisualItem(window->contentItem(),"inventoryFieldLabel0");
                            bool ok=false;
                            if(field){
                                field->forceActiveFocus();QKeyEvent end(QEvent::KeyPress,Qt::Key_End,Qt::NoModifier);QCoreApplication::sendEvent(field,&end);
                                for(const auto &value:{QString("X"),QString("Y")})if(field){QKeyEvent key(QEvent::KeyPress,0,Qt::NoModifier,value);QCoreApplication::sendEvent(field,&key);}
                                ok=field&&field->hasActiveFocus()&&field->property("text").toString().endsWith("XY");
                            }
                            window->setProperty("inventoryEditorTypingOK",ok);
                        });
                    }
                }else if(parser.isSet("inventory-labels")&&!inventory.workspace().isEmpty()){
                    if(auto page=window->findChild<QObject*>("inventoryFormsWorkspace")){
                        QMetaObject::invokeMethod(page,"showTab",Q_ARG(QVariant,QVariant(2)));
                        if(inventory.operation()=="forms.open"){
                            const auto labels=inventory.workspace().value("labels").toList();
                            if(!labels.isEmpty())inventory.executeForm("labels.preview",{{"label",labels.first().toMap().value("id")}});
                        }
                    }
                }
            });
        }
        if(parser.isSet("catalog-project"))QTimer::singleShot(100,&app,[&]{
            auto page=window->findChild<QObject*>("catalogWorkspace");
            if(page){if(auto field=page->findChild<QObject*>("catalogSourceField"))field->setProperty("text",parser.value("catalog-source"));QMetaObject::invokeMethod(page,"loadCatalog",Q_ARG(QVariant,QVariant(QUrl::fromLocalFile(parser.value("catalog-project")))));}
        });
        if(parser.isSet("catalog-source")&&!parser.isSet("catalog-project")){
            auto firstSelected=std::make_shared<bool>(false);QObject::connect(&catalog,&catalog::CatalogController::completed,&app,[&,firstSelected]{
                if(parser.isSet("catalog-first")&&!*firstSelected&&catalog.opened()&&!catalog.items().isEmpty()&&!catalog.busy()){*firstSelected=true;catalog.select(catalog.items().first().toMap()["id"].toString());}
            });
            QTimer::singleShot(100,&app,[&]{catalog.openCatalog(parser.value("catalog-source"),parser.value("catalog-output"),parser.value("catalog-site"),parser.value("catalog-operation"));});
        }
        if(parser.isSet("catalog-grid"))QTimer::singleShot(200,&app,[window]{if(auto page=window->findChild<QObject*>("catalogWorkspace"))page->setProperty("browseOnly",true);});
        if(parser.isSet("coordinate-demo")){
            auto seeded=std::make_shared<bool>(false);QObject::connect(&coordinates,&coordinates::CoordinateController::changed,&app,[&,seeded]{
                if(!*seeded&&!coordinates.busy()&&!coordinates.sourceInfo().isEmpty()){*seeded=true;coordinates.example();coordinates.convertBatch({{"header",true},{"delimiter","\t"},{"xColumn",1},{"yColumn",2},{"idColumn",0},{"precision",3}});}
            });
        }
        auto smokeAttempts=std::make_shared<int>(0);auto smokeSettled=std::make_shared<bool>(false);auto smokeTimer=new QTimer(&app);smokeTimer->setInterval(1700);
        if(parser.isSet("smoke-test")){QObject::connect(smokeTimer,&QTimer::timeout,&app,[&,smokeAttempts,smokeSettled,smokeTimer]{
            const auto previewItem=window->findChild<QObject*>("pdfPagePreview");
            const bool pdfPreviewReady=!parser.isSet("pdf-preview-id")||(*pdfPreviewStarted&&previewItem&&previewItem->property("status").toInt()==1);
            if(((!pdfPreviewReady&&!pdfWorkspace.error())||catalog.busy()||coordinates.busy()||pdfWorkspace.busy()||documentLibrary.busy()||documentConversion.busy()||inventory.busy()||(parser.isSet("inventory-explore")&&*smokeAttempts<(parser.isSet("inventory-explore-flow")||parser.isSet("inventory-lab")?13:5))||(hub.route()=="tool/workbench.transcription"&&!transcription.ready()))&&++*smokeAttempts<(libraryUiRequest["research"].toBool()?2000:120))return;smokeTimer->stop();
            if(!*smokeSettled){*smokeSettled=true;smokeTimer->start(400);return;}
            QJsonArray buttonStyles;
            for(auto button:window->findChildren<QObject*>("actionButton")){
                auto caption=button->findChild<QObject*>("actionCaption");
                buttonStyles.append(QJsonObject{{"text",button->property("text").toString()},{"variant",button->property("variant").toString()},
                    {"foreground",button->property("foreground").value<QColor>().name()},{"enabled",button->property("enabled").toBool()},
                    {"caption",caption?caption->property("color").value<QColor>().name():QString()}});
            }
            QJsonArray glassSurfaces;
            for(auto item:window->findChildren<QQuickItem*>())if(item->isVisible()&&item->property("isGlassSurface").toBool())
                glassSurfaces.append(QJsonObject{{"frosted",item->property("frosted").toBool()},{"effectReady",item->property("effectReady").toBool()},
                    {"opaqueFallback",item->property("opaqueFallback").toBool()},{"popup",item->property("popupSurface").toBool()},
                    {"bounds",QJsonArray{item->mapToScene(QPointF()).x(),item->mapToScene(QPointF()).y(),item->width(),item->height()}}});
            const auto zoomCheck=parser.isSet("catalog-zoom-check")?checkCatalogZoom(window):QJsonObject{{"ok",true}};
            QJsonObject coordinateUi;
            if(auto page=window->findChild<QObject*>("coordinateWorkspace")){
                QVariant options;QMetaObject::invokeMethod(page,"options",Q_RETURN_ARG(QVariant,options));
                coordinateUi={{"source",QJsonObject::fromVariantMap(coordinates.sourceInfo())},{"target",QJsonObject::fromVariantMap(coordinates.targetInfo())},{"options",QJsonObject::fromVariantMap(options.toMap())}};
                if(auto action=page->findChild<QQuickItem*>("coordinateConvert")){
                    const auto rectangle=action->mapRectToScene(QRectF(0,0,action->width(),action->height()));
                    coordinateUi["convertButtonWithinWindow"]=action->isVisible()&&QRectF(0,0,window->width(),window->height()).contains(rectangle);
                    coordinateUi["convertButtonBottom"]=rectangle.bottom();
                }
                coordinateUi["pageHeight"]=page->property("height").toDouble();
                if(auto picker=page->findChild<QObject*>("coordinateCrsPicker"))coordinateUi["picker"]=QJsonObject{{"visible",picker->property("visible").toBool()},
                    {"total",coordinates.searchTotal()},{"offset",coordinates.searchOffset()},{"results",QJsonArray::fromVariantList(coordinates.searchResults())}};
                for(const auto &name:{"coordinateInputFormat","coordinateOutputFormat","coordinateInputUnit","coordinateOutputUnit","coordinateInputHint"})
                    if(auto item=page->findChild<QQuickItem*>(name))coordinateUi[name]=QJsonObject{{"visible",item->isVisible()},{"text",item->property("text").toString()},{"currentText",item->property("currentText").toString()},{"width",item->width()}};
            }
            QJsonObject pdfAccess;
            for(const auto &name:{"pdfOpenDocument","pdfShowFolder","pdfOpenExport","pdfDocumentPath","pdfExportPath"})if(auto item=window->findChild<QQuickItem*>(name))
                pdfAccess[name]=QJsonObject{{"visible",item->isVisible()},{"enabled",item->isEnabled()},{"text",item->property("text").toString()}};
            bool saved=zoomCheck["ok"].toBool();if(parser.isSet("screenshot")){const auto path=parser.value("screenshot");QDir().mkpath(QFileInfo(path).absolutePath());saved=window->grabWindow().save(path)&&saved;}
            const auto formItem=window->findChild<QQuickItem*>("inventoryFormsWorkspace");
            const bool formsReady=!(parser.isSet("inventory-forms")||parser.isSet("inventory-labels")||parser.isSet("inventory-form-editor"))||(formItem&&formItem->isVisible());
            const auto qrItem=window->findChild<QQuickItem*>("inventoryQrPreview");
            const bool qrReady=!parser.isSet("inventory-labels")||(qrItem&&qrItem->isVisible()&&qrItem->property("status").toInt()==1);
            const bool editorReady=!parser.isSet("inventory-form-editor")||window->property("inventoryEditorTypingOK").toBool();
            QJsonObject appearanceCheck;
            bool appearanceReady=!parser.isSet("inventory-appearance");
            if(auto appearance=window->findChild<QObject*>("qrAppearance")){
                const auto mode=parser.value("inventory-appearance");
                auto palette=window->findChild<QObject*>("qrPaletteDialog");auto picker=window->findChild<QObject*>("qrCustomColorDialog");
                const auto ink=appearance->property("foregroundColor").value<QColor>().name();
                appearanceCheck={{"foreground",ink},{"contrastValid",appearance->property("contrastValid").toBool()},
                    {"paletteVisible",palette&&palette->property("visible").toBool()},{"customVisible",picker&&picker->property("visible").toBool()},
                    {"selectionPreserved",window->property("invalidColorSelectionOK").toBool()}};
                if(parser.isSet("inventory-appearance"))appearanceReady=appearanceCheck["contrastValid"].toBool()&&
                    (mode=="palette"?appearanceCheck["paletteVisible"].toBool():mode=="custom"?appearanceCheck["customVisible"].toBool():
                     mode=="contrast"?appearanceCheck["selectionPreserved"].toBool()&&ink=="#17365d":mode=="custom-apply"?ink=="#49305f":ink=="#183f7a");
            }
            QJsonObject explorerReport;bool explorerReady=!parser.isSet("inventory-explore");
            if(auto view=window->findChild<QQuickItem*>("inventoryExplorer");view&&parser.isSet("inventory-explore")){
                const auto plain=[view](const char *name){const auto value=view->property(name);return value.canConvert<QJSValue>()?value.value<QJSValue>().toVariant():value;};
                const auto shown=plain("view").toMap();const auto record=plain("record").toMap();
                auto image=window->findChild<QObject*>("inventoryPhotoImage");
                explorerReport={{"visible",view->isVisible()},{"scanFocus",window->property("inventoryScanFocus").toBool()},{"view",shown["view"].toString()},{"title",shown["title"].toString()},{"record",record["title"].toString()},
                    {"notice",view->property("notice").toString()},{"trace",QJsonArray::fromStringList(window->property("inventoryExplorerTrace").toStringList())},{"photoStatus",image?image->property("status").toInt():-1},{"history",plain("history").toList().size()}};
                if(auto lab=window->findChild<QObject*>("inventoryLab");lab&&parser.isSet("inventory-lab")){
                    const auto plain=[lab](const char *name){const auto value=lab->property(name);return (value.canConvert<QJSValue>()?value.value<QJSValue>().toVariant():value).toMap();};
                    auto error=window->findChild<QObject*>("labError");explorerReport["lab"]=QJsonObject{{"items",plain("target")["items"].toList().size()},{"events",plain("lab")["history"].toMap()["total"].toInt()},{"error",error?error->property("text").toString():QString()}};
                }
                explorerReady=(view->isVisible()||parser.isSet("inventory-lab"))&&!shown.isEmpty()&&explorerReport["scanFocus"].toBool()&&(!parser.isSet("inventory-explore-photo")||explorerReport["photoStatus"].toInt()==1);
            }
            const bool moduleReady=explorerReady&&appearanceReady&&formsReady&&qrReady&&editorReady&&pdfPreviewReady&&!pdfWorkspace.busy()&&!catalog.busy()&&!coordinates.busy()&&!documentLibrary.busy()&&!documentConversion.busy()&&!inventory.busy()&&(!parser.isSet("inventory-open")||inventory.opened())&&(!parser.isSet("library-ui-request")||(conversionUi?documentConversion.hasPlan():documentLibrary.hasPlan()))&&(!libraryUiRequest["research"].toBool()||documentLibrary.hasAnalysis())&&(!parser.isSet("catalog-source")||catalog.opened())&&(!parser.isSet("catalog-project")||catalog.opened())&&(hub.route()!="tool/workbench.transcription"||transcription.ready());
            const bool archaeologyReady=hub.route()!="archaeology"||window->findChild<QObject*>("archaeologyPage");
            writeReport(parser.value("report"),{{"ok",saved&&moduleReady&&archaeologyReady&&warningSnapshot().isEmpty()},{"startupMs",readyMs},{"route",hub.route()},
                {"archaeology",QJsonObject{{"pageReady",archaeologyReady},{"records",archaeologyWorkspace.records().size()},{"tasks",archaeologyWorkspace.tasks().size()},{"projectOpen",!archaeologyWorkspace.project().isEmpty()}}},
                {"qmlWarnings",QJsonArray::fromStringList(warningSnapshot())},{"qrAppearance",appearanceCheck},{"inventoryExplorer",explorerReport},{"inventoryFormsReady",formsReady},{"inventoryForm",formItem?QJsonObject{{"slug",formItem->property("selectedForm").toMap().value("slug").toString()},{"answers",QJsonObject::fromVariantMap(formItem->property("answers").value<QJSValue>().toVariant().toMap())}}:QJsonObject{}},{"inventoryQrReady",qrReady},{"inventoryQrStatus",qrItem?qrItem->property("status").toInt():-1},{"inventoryEditorReady",editorReady},{"pdfPreviewReady",pdfPreviewReady},{"pdfAccess",pdfAccess},{"glassSurfaces",glassSurfaces},{"graphicsApi",int(window->rendererInterface()->graphicsApi())},{"uiNetworkRequestsBlocked",uiNetworkPolicy.blocked->load()},{"buttonStyles",buttonStyles},{"coordinateUi",coordinateUi},{"catalogZoom",zoomCheck},{"screenshotSaved",saved},{"windowIconSet",!window->icon().isNull()},{"transcriptionReady",transcription.ready()},{"inventoryOpened",inventory.opened()},{"inventoryRecords",inventory.state().value("stats").toMap().value("records").toInt()},{"libraryReady",documentLibrary.readyCount()},{"libraryTopics",documentLibrary.topics().size()},{"catalogOpened",catalog.opened()},{"catalogSite",catalog.state().value("site").toString()}});app.exit(saved&&moduleReady&&archaeologyReady&&warningSnapshot().isEmpty()?0:5);
        });smokeTimer->start();}
        return app.exec();
    }catch(const std::exception &error){

        writeReport(parser.value("report"),{{"ok",false},{"error",QString::fromUtf8(error.what())}});
        if(parser.isSet("self-check")||parser.isSet("smoke-test")||parser.isSet("configure-tool")||parser.isSet("launch-tool")||parser.isSet("create-project"))return 10;
        QQmlApplicationEngine errorUi;errorUi.rootContext()->setContextProperty("startupError",QString::fromUtf8(error.what()));
        errorUi.loadData("import QtQuick\nimport QtQuick.Controls\nApplicationWindow { visible: true; width: 680; height: 320; title: qsTr(\"ArchaeoHub · Inicio\"); Column { anchors.fill: parent; anchors.margins: 32; spacing: 20; Label { text: qsTr(\"No se pudo abrir el espacio de trabajo\"); font.pixelSize: 22 } Text { width: parent.width; wrapMode: Text.Wrap; text: startupError } Label { text: qsTr(\"Se conservaron los datos existentes. Revisa permisos y espacio disponible.\"); wrapMode: Text.Wrap; width: parent.width } } }");
        return errorUi.rootObjects().isEmpty()?10:app.exec();
    }
}
