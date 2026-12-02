#include "ui/archaeology/WorkspaceWindow.h"
#include "core/archaeology/ProjectStore.h"
#include "modules/archaeology/GisService.h"
#include "modules/archaeology/ImportService.h"
#include <QApplication>
#include <QCommandLineParser>
#include <QDir>
#include <QDialogButtonBox>
#include <QFile>
#include <QFileInfo>
#include <QFontDatabase>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocale>
#include <QImage>
#include <QMessageBox>
#include <QPushButton>
#include <QLibraryInfo>
#include <QSaveFile>
#include <QSettings>
#include <QTemporaryDir>
#include <QTimer>
#include <QTranslator>

using namespace workbench::archaeology;
int main(int argc,char **argv) {
    // Las pruebas seleccionan offscreen antes de construir la aplicación; no muestran ventanas.
    bool smoke=false;
    for(int i=1;i<argc;++i)if(QString::fromLocal8Bit(argv[i])=="--smoke-test")smoke=true;
    if(smoke){qputenv("QT_QPA_PLATFORM","offscreen");QApplication::setAttribute(Qt::AA_UseSoftwareOpenGL);}
    QApplication app(argc,argv);
    // El estilo nativo casi no distingue los textos largos dentro de una pestaña.
    app.setStyleSheet(QStringLiteral("QPlainTextEdit{border:1px solid #808890}QPlainTextEdit:focus{border:1px solid #0B9F8A}"));
    app.setOrganizationName("ADOCR");app.setApplicationName("ArchaeoWorkspace");
    app.setApplicationDisplayName(QStringLiteral("ArchaeoHub — Espacio arqueológico"));app.setApplicationVersion(WORKBENCH_VERSION);
    QLocale::setDefault(QLocale(QLocale::Spanish,QLocale::CostaRica));
    QTranslator spanish;
    if(spanish.load("qtbase_es",QDir(app.applicationDirPath()).filePath("translations"))
       ||spanish.load("qtbase_es",QLibraryInfo::path(QLibraryInfo::TranslationsPath))
       ||spanish.load(":/translations/workbench_widgets_es.qm"))app.installTranslator(&spanish);
    app.setFont(QFontDatabase::systemFont(QFontDatabase::GeneralFont));
    QCommandLineParser parser;parser.setApplicationDescription(QStringLiteral("Gestión local de proyectos y flujos arqueológicos"));parser.addHelpOption();parser.addVersionOption();
    parser.addOption({"project",QStringLiteral("Abrir una carpeta de proyecto"),"directory"});
    parser.addOption({"smoke-test",QStringLiteral("Comprobar la interfaz con datos sintéticos sin mostrar ventanas")});
    parser.addOption({"check-gis",QStringLiteral("Comprobar PROJ y GeoPackage durante la prueba sin ventanas")});
    parser.addOption({"check-xlsx",QStringLiteral("Probar el lector con un XLSX sintético con identificador 0007"),"path"});
    parser.addOption({"report",QStringLiteral("Guardar informe JSON de la comprobación"),"path"});parser.process(app);
    auto writeReport=[&](const QVariantMap &report){const auto path=parser.value("report");if(path.isEmpty())return;QDir().mkpath(QFileInfo(path).absolutePath());QSaveFile file(path);if(file.open(QIODevice::WriteOnly)){file.write(QJsonDocument(QJsonObject::fromVariantMap(report)).toJson());file.commit();}};
    try {
        QTemporaryDir synthetic;
        if(smoke){
            QSettings::setPath(QSettings::NativeFormat,QSettings::UserScope,synthetic.path());
            QSettings::setDefaultFormat(QSettings::IniFormat);
            QSettings::setPath(QSettings::IniFormat,QSettings::UserScope,synthetic.path());
        }
        WorkspaceWindow window;
        if(smoke){
            const auto directory=QDir(synthetic.path()).filePath("QA-SYNTHETIC");
            {ProjectStore project(directory,true,QStringLiteral("QA-SYNTHETIC"),QStringLiteral("Prueba sintética"));project.updateProject({{"demo",true},{"revision",project.project().value("revision")}},QStringLiteral("QA"),QStringLiteral("Identificar proyecto de prueba"));
            const auto pit=project.saveRecord({{"kind","pit"},{"originalId","0007"},{"title",QStringLiteral("Pozo sintético")},{"workState","planned"},{"reviewState","pending"},{"data",QVariantMap{{"longitude",-84.1},{"latitude",9.95},{"sourceCrs","EPSG:4326"}}}},"QA",QStringLiteral("Prueba de interfaz sin datos reales"));
            project.saveRecord({{"kind","context"},{"originalId","01"},{"parentId",pit},{"title",QStringLiteral("Nivel sintético")},{"workState","executed"},{"reviewState","pending"},{"data",QVariantMap{{"depthTop",0},{"depthBottom",20},{"depthUnit","cm"}}}},"QA",QStringLiteral("Nivel sintético"));}
            QVariantMap checks;
            if(parser.isSet("check-gis")){
                ProjectStore project(directory);
                const auto projection=GisService::transform(-84.1,9.95);
                const auto path=synthetic.filePath("pozos.gpkg");
                GisService::exportRecords(project.records("pit"),path,"gpkg");
                const auto points=GisService::readLayer(path);
                checks["gis"]=projection.value("targetCrs").toString()=="EPSG:5367"&&points.size()==1
                    &&points.first().toMap().value("originalId").toString()=="0007";
            }
            if(parser.isSet("check-xlsx")){
                const auto sheet=ImportService::preview(parser.value("check-xlsx"));
                const auto rows=sheet.value("rows").toList();
                checks["xlsx"]=rows.size()==1&&rows.first().toMap().value("pozo").toString()=="0007";
            }
            window.openProject(directory);
            auto result=window.uiCheck();
            QDialogButtonBox standardButtons(QDialogButtonBox::Save);
            checks["spanishSave"]=standardButtons.button(QDialogButtonBox::Save)->text().contains("Guardar",Qt::CaseInsensitive);
            bool ok=result.value("pages").toInt()==4&&result.value("visibleRecords").toInt()==2&&result.value("projectOpen").toBool();
            for(auto it=checks.cbegin();it!=checks.cend();++it)ok=ok&&it.value().toBool();
            result.insert("runtimeChecks",checks);result.insert("ok",ok);result.insert("offscreen",true);
            result.insert("version",app.applicationVersion());result.insert("qtVersion",qVersion());
            writeReport(result);return ok?0:2;
        }
        if(parser.isSet("project"))window.openProject(parser.value("project"));
        window.show();return app.exec();
    }catch(const std::exception &error){writeReport({{"ok",false},{"error",QString::fromUtf8(error.what())}});if(!smoke)QMessageBox::critical(nullptr,QStringLiteral("No se abrió el espacio arqueológico"),QString::fromUtf8(error.what()));return 1;}
}
