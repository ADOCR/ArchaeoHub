#include <QtTest>
#include <QTemporaryDir>
#include <QDir>
#include <QImage>
#include <QCryptographicHash>
#include <QJsonArray>
#include "modules/catalog/CatalogController.h"
#include "modules/coordinates/CoordinateController.h"
#include "modules/transcription/TranscriptionController.h"
#include "modules/documents/DocumentController.h"
#include "modules/documents/DocumentLibraryController.h"
#include "modules/documents/PdfController.h"
#include <QPdfWriter>
#include <QPainter>
#include "shared/LocalModels.h"
#include "modules/inventory/InventoryController.h"
#include "modules/inventory/InventoryExplorer.h"
#include <QTcpServer>
#include <QTcpSocket>
#include <memory>
#include "ui/Hub.h"
#include <QDesktopServices>
#include <QScopeGuard>
using namespace workbench;
class FolderProbe final:public QObject { Q_OBJECT
public: QUrl opened;
public slots: void capture(const QUrl &url){opened=url;}
};
namespace {
QByteArray contents(const QString &path){QFile file(path);if(!file.open(QIODevice::ReadOnly))return {};return file.readAll();}
}
class NativeControllerContracts final:public QObject {
    Q_OBJECT
private slots:
    void inventoryFormsCreateMaterialAndStableQr(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);inventory::InventoryController controller(tasks,root.path());QSignalSpy done(&controller,&inventory::InventoryController::completed);
        const auto database=QDir(root.path()).filePath("Materiales.ahinv");controller.create(QUrl::fromLocalFile(database),{{"project","Prueba"},{"site","QA"}});
        QTRY_COMPARE_WITH_TIMEOUT(done.size(),1,15000);QVERIFY(done.last().first().toBool());
        const QVariantMap schema{{"title","Ficha"},{"slug","ficha"},{"createMaterial",true},{"fields",QVariantList{
            QVariantMap{{"id","operation"},{"label","Operación"},{"type","text"},{"mapping","operacion"},{"required",true}},
            QVariantMap{{"id","box"},{"label","Caja"},{"type","text"},{"mapping","caja"}},
            QVariantMap{{"id","quantity"},{"label","Cerámica"},{"type","number"},{"mapping","q_cer"}}}}};
        controller.executeForm("forms.save",{{"schema",schema}});QTRY_COMPARE_WITH_TIMEOUT(done.size(),2,15000);QVERIFY2(done.last().first().toBool(),qPrintable(controller.message()));
        const auto id=controller.workspace()["forms"].toList().first().toMap()["id"].toString();
        controller.executeForm("forms.submit",{{"form",id},{"revision",1},{"values",QVariantMap{{"operation","2"},{"box","01"},{"quantity",4}}}});
        QTRY_COMPARE_WITH_TIMEOUT(done.size(),3,15000);QVERIFY2(done.last().first().toBool(),qPrintable(controller.message()));QCOMPARE(controller.state()["stats"].toMap()["quantity"].toInt(),4);
        const auto label=controller.workspace()["labels"].toList().first().toMap();controller.executeForm("labels.preview",{{"label",label["id"]}});
        QTRY_COMPARE_WITH_TIMEOUT(done.size(),4,15000);QVERIFY2(done.last().first().toBool(),qPrintable(controller.message()));QVERIFY(controller.formResult()["qrPreview"].toString().startsWith("data:image/png;base64,"));
        controller.executeForm("labels.resolve",{{"payload",label["payload"]}});QTRY_COMPARE_WITH_TIMEOUT(done.size(),5,15000);QVERIFY(done.last().first().toBool());QCOMPARE(controller.formResult()["selection"].toMap()["id"],label["id"]);QCOMPARE(tasks.activeCount(),0);
    }
    void inventoryCapturesOnlyResolveInsideTheirFolder(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);inventory::InventoryController controller(tasks,root.path());QSignalSpy done(&controller,&inventory::InventoryController::completed);
        QDir(root.path()).mkpath("inv/QA - capturas/uno");const QDir base(QDir(root.path()).filePath("inv"));
        controller.create(QUrl::fromLocalFile(base.filePath("QA.ahinv")),{{"project","Sintético"},{"site","QA"}});QTRY_COMPARE_WITH_TIMEOUT(done.size(),1,15000);QVERIFY(done.last()[0].toBool());
        const auto write=[&](const QString &name){QFile file(base.filePath(name));QVERIFY(file.open(QIODevice::WriteOnly));file.write("x");};
        write("QA - capturas/uno/programa.exe");write("QA - capturas/uno/pieza.obj");write("secreto.pdf");
        QVERIFY(controller.captureFile("QA - capturas/uno/pieza.obj").endsWith("/uno/pieza.obj"));
        for(const auto &bad:{"QA - capturas/../secreto.pdf","../inv/secreto.pdf","secreto.pdf","QA - capturas/uno/no.obj",""})QVERIFY2(controller.captureFile(bad).isEmpty(),bad);
        QVERIFY(controller.captureFile(base.filePath("QA - capturas/uno/pieza.obj")).isEmpty());
        QVERIFY(!controller.openCapture("QA - capturas/uno/programa.exe"));
    }
    void inventoryExplorerReadsWithoutBlockingEntry(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);inventory::InventoryController controller(tasks,root.path());QSignalSpy done(&controller,&inventory::InventoryController::completed);
        const auto database=QDir(root.path()).filePath("Coleccion.ahinv");controller.create(QUrl::fromLocalFile(database),{{"project","Prueba"},{"site","QA"}});
        QTRY_COMPARE_WITH_TIMEOUT(done.size(),1,15000);QVERIFY(done.last().first().toBool());
        const auto picture=QDir(root.path()).filePath("foto.png");QImage image(640,480,QImage::Format_RGB32);image.fill(Qt::darkCyan);QVERIFY(image.save(picture));
        const QVariantMap schema{{"title","Artefactos"},{"slug","artefactos"},{"createMaterial",true},{"fields",QVariantList{
            QVariantMap{{"id","collection"},{"label","Colección"},{"type","select"},{"options",QVariantList{"artefactos"}},{"mapping","collection_type"},{"required",true}},
            QVariantMap{{"id","operation"},{"label","Operación"},{"type","text"},{"mapping","operacion"},{"required",true}},
            QVariantMap{{"id","box"},{"label","Caja"},{"type","text"},{"mapping","caja"}},
            QVariantMap{{"id","number"},{"label","Número"},{"type","text"},{"mapping","numero_especimen"}},
            QVariantMap{{"id","photo"},{"label","Foto"},{"type","file"}}}}};
        controller.executeForm("forms.save",{{"schema",schema}});QTRY_COMPARE_WITH_TIMEOUT(done.size(),2,15000);QVERIFY2(done.last().first().toBool(),qPrintable(controller.message()));
        controller.executeForm("forms.submit",{{"form",controller.workspace()["forms"].toList().first().toMap()["id"]},{"revision",1},{"values",QVariantMap{{"collection","artefactos"},{"operation","2"},{"box","14"},{"number","AR-1"},{"photo",picture}}}});
        QTRY_COMPARE_WITH_TIMEOUT(done.size(),3,15000);QVERIFY2(done.last().first().toBool(),qPrintable(controller.message()));
        QString payload;for(const auto &value:controller.workspace()["labels"].toList())if(value.toMap()["kind"]=="container")payload=value.toMap()["payload"].toString();
        inventory::InventoryExplorer explorer(root.path());QSignalSpy answers(&explorer,&inventory::InventoryExplorer::answered);
        QCOMPARE(explorer.query("browse"),0);explorer.setDatabase(database);QCOMPARE(explorer.query("delete"),0);
        // Una lectura nueva sustituye a la anterior: sólo responde la última.
        explorer.query("locate",{{"text","caja"}});const auto ticket=explorer.query("locate",{{"text",payload}});
        QTRY_COMPARE_WITH_TIMEOUT(answers.size(),1,15000);QCOMPARE(answers.last()[0].toInt(),ticket);QVERIFY2(answers.last()[3].toString().isEmpty(),qPrintable(answers.last()[3].toString()));
        const auto box=answers.last()[2].toMap()["explorer"].toMap();QCOMPARE(box["title"].toString(),QString("Caja 14"));QCOMPARE(box["photoCount"].toInt(),1);
        const auto attachment=box["records"].toMap()["rows"].toList().first().toMap()["photo"].toString();
        explorer.media("thumbnails",{{"attachments",QVariantList{attachment}}});QTRY_COMPARE_WITH_TIMEOUT(answers.size(),2,15000);
        const auto thumb=QUrl(answers.last()[2].toMap()["thumbnails"].toMap()[attachment].toMap()["url"].toString()).toLocalFile();QCOMPARE(QImage(thumb).width(),320);
        explorer.query("locate",{{"text","archaeohub:inventory:incompleto"}});QTRY_COMPARE_WITH_TIMEOUT(answers.size(),3,15000);QVERIFY(answers.last()[3].toString().contains("incompleto"));
        explorer.query("browse");explorer.cancel();QCOMPARE(answers.size(),4);QVERIFY(!answers.last()[3].toString().isEmpty());QVERIFY(!explorer.busy());
        explorer.query("browse");QTRY_COMPARE_WITH_TIMEOUT(answers.size(),5,15000);QVERIFY(answers.last()[3].toString().isEmpty());
        explorer.setDatabase(QString());QVERIFY(!QFile::exists(thumb));QCOMPARE(tasks.activeCount(),0);
    }
    void coordinateCatalogGroupsAndPagingPreserveSelection(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);
        coordinates::CoordinateController controller(tasks,root.path());
        const auto source=controller.sourceCode(),target=controller.targetCode();
        controller.search("","utm-south");QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),10000);
        QVERIFY2(!controller.error(),qPrintable(controller.message()));QCOMPARE(controller.searchTotal(),60);QCOMPARE(controller.searchResults().size(),60);
        controller.search("","all");QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),10000);
        QVERIFY(!controller.error());QVERIFY(controller.searchTotal()>100);const auto first=controller.searchResults();
        controller.search("","all",100);QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),10000);
        QVERIFY(!controller.error());QCOMPARE(controller.searchOffset(),100);QCOMPARE(controller.searchResults().size(),100);
        for(const auto &a:first)for(const auto &b:controller.searchResults())QVERIFY(a.toMap()["code"]!=b.toMap()["code"]);
        const auto previous=controller.searchResults();controller.search("","invalid-group");QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),10000);
        QVERIFY(controller.error());QCOMPARE(controller.technicalCode(),QString("input.crs_group"));QCOMPARE(controller.searchResults(),previous);
        QCOMPARE(controller.sourceCode(),source);QCOMPARE(controller.targetCode(),target);QCOMPARE(tasks.activeCount(),0);
    }
    void pdfWorkspaceUsesBundledWorkerAndPreservesOriginal(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);
        const auto input=QDir(root.path()).filePath("Original.pdf");
        {QPdfWriter writer(input);QPainter painter(&writer);painter.drawText(100,100,"PDF DE PRUEBA");}
        const auto original=contents(input);documents::PdfController controller(tasks,root.path());QSignalSpy finished(&controller,&documents::PdfController::completed);
        controller.importFiles({QUrl::fromLocalFile(input)});QTRY_COMPARE_WITH_TIMEOUT(finished.size(),1,20000);QVERIFY2(finished.last().first().toBool(),qPrintable(controller.message()));
        QCOMPARE(controller.documents().size(),1);const auto id=controller.documents().first().toMap()["id"].toString();
        controller.execute("transform",{{"documents",QVariantList{id}},{"warningsAccepted",true},{"options",QVariantMap{{"action","rotate"},{"angle",90}}}});
        QTRY_COMPARE_WITH_TIMEOUT(finished.size(),2,20000);QVERIFY2(finished.last().first().toBool(),qPrintable(controller.message()));QCOMPARE(controller.documents().size(),2);
        controller.execute("preview",{{"document",id},{"page",1}});QTRY_COMPARE_WITH_TIMEOUT(finished.size(),3,20000);QVERIFY2(finished.last().first().toBool(),qPrintable(controller.message()));QVERIFY(QFileInfo::exists(controller.result()["preview"].toString()));
        controller.execute("transform",{{"documents",QVariantList{id}},{"options",QVariantMap{{"action","compress"}}}});
        QTRY_COMPARE_WITH_TIMEOUT(finished.size(),4,20000);QVERIFY(!finished.last().first().toBool());QCOMPARE(contents(input),original);QCOMPARE(tasks.activeCount(),0);
        const auto previous=controller.storePath();const auto count=controller.documents().size();controller.selectStore(QUrl::fromLocalFile(root.path()));QTRY_COMPARE_WITH_TIMEOUT(finished.size(),5,20000);QVERIFY(!finished.last().first().toBool());QCOMPARE(controller.storePath(),previous);QCOMPARE(controller.documents().size(),count);
        FolderProbe probe;QDesktopServices::setUrlHandler("file",&probe,"capture");const auto reset=qScopeGuard([]{QDesktopServices::unsetUrlHandler("file");});
        controller.showDocument(id);QTRY_COMPARE_WITH_TIMEOUT(finished.size(),6,20000);QVERIFY2(finished.last().first().toBool(),qPrintable(controller.message()));
        const auto managed=controller.result()["documentPath"].toString();QCOMPARE(probe.opened,QUrl::fromLocalFile(managed));QVERIFY(QFileInfo(managed).isFile());
        probe.opened={};controller.showDocument(id,true);QTRY_COMPARE_WITH_TIMEOUT(finished.size(),7,20000);QVERIFY(finished.last().first().toBool());QCOMPARE(probe.opened,QUrl::fromLocalFile(QFileInfo(managed).absolutePath()));
        const auto destination=QDir(root.path()).filePath("Entrega");QVERIFY(QDir().mkpath(destination));
        controller.execute("export",{{"document",id},{"destination",destination}});QTRY_COMPARE_WITH_TIMEOUT(finished.size(),8,20000);QVERIFY(finished.last().first().toBool());const auto exported=controller.lastExportPath();QVERIFY(QFileInfo(exported).isFile());
        {documents::PdfController reopened(tasks,root.path());QCOMPARE(reopened.lastExportPath(),exported);}
        controller.refresh();QTRY_COMPARE_WITH_TIMEOUT(finished.size(),9,20000);QVERIFY(finished.last().first().toBool());QCOMPARE(controller.lastExportPath(),exported);
        probe.opened={};controller.showExport();QCOMPARE(probe.opened,QUrl::fromLocalFile(exported));controller.showExport(true);QCOMPARE(probe.opened,QUrl::fromLocalFile(destination));
        QVERIFY(QFile::remove(exported));probe.opened={};controller.showExport();QVERIFY(controller.error());QVERIFY(probe.opened.isEmpty());
        controller.execute("delete",{{"document",id},{"confirmation","DELETE"}});QTRY_COMPARE_WITH_TIMEOUT(finished.size(),10,20000);QVERIFY(finished.last().first().toBool());
        controller.showDocument(id);QTRY_COMPARE_WITH_TIMEOUT(finished.size(),11,20000);QVERIFY(!finished.last().first().toBool());QVERIFY(probe.opened.isEmpty());QCOMPARE(contents(input),original);QCOMPARE(tasks.activeCount(),0);
    }
    void remoteModelMetadataFailsClosed(){
        QVERIFY(isRemoteModel(QJsonObject{{"remote_host","https://example.invalid"}},"local-looking-alias"));
        QVERIFY(isRemoteModel(QJsonObject{{"remote_model","upstream"}},"local-looking-alias"));
        QVERIFY(isRemoteModel(QJsonObject{{"remote_host",true}},"invalid-metadata"));
        QVERIFY(isRemoteModel({},"provider:cloud"));
        QVERIFY(!isRemoteModel(QJsonObject{{"remote_host",""},{"remote_model",QJsonValue()}},"fixture:local"));
    }
    void documentResearchFailureKeepsConvertiblePlan(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);QTcpServer server;QVERIFY(server.listen(QHostAddress::LocalHost,0));
        connect(&server,&QTcpServer::newConnection,this,[&]{while(server.hasPendingConnections()){
            auto socket=server.nextPendingConnection();connect(socket,&QTcpSocket::readyRead,socket,[socket]{
                socket->readAll();const QByteArray body="{\"models\":[]}";socket->write("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\nContent-Length: "+QByteArray::number(body.size())+"\r\n\r\n"+body);socket->disconnectFromHost();
            });connect(socket,&QTcpSocket::disconnected,socket,&QObject::deleteLater);
        }});
        const auto input=QDir(root.path()).filePath("Contexto.md");QFile file(input);QVERIFY(file.open(QIODevice::WriteOnly));file.write("Muestreo y contexto arqueologico.");file.close();
        const auto output=QDir(root.path()).filePath("Destino");QVERIFY(QDir().mkpath(output));
        documents::DocumentLibraryController controller(tasks,root.path(),nullptr,server.serverPort());QSignalSpy completed(&controller,&documents::DocumentLibraryController::completed);
        controller.addInputs({QUrl::fromLocalFile(input)});controller.analyze();QTRY_COMPARE_WITH_TIMEOUT(completed.size(),1,15000);QVERIFY(completed.last().first().toBool());QVERIFY(controller.hasPlan());
        controller.enrich("missing:fixture");QTRY_COMPARE_WITH_TIMEOUT(completed.size(),2,15000);QVERIFY(!completed.last().first().toBool());QVERIFY(controller.hasPlan());QVERIFY(!controller.hasAnalysis());QCOMPARE(tasks.activeCount(),0);
        controller.exportLibrary(QUrl::fromLocalFile(output),false);QTRY_COMPARE_WITH_TIMEOUT(completed.size(),3,15000);QVERIFY2(completed.last().first().toBool(),qPrintable(controller.message()));QVERIFY(QFileInfo::exists(QDir(controller.resultFolder()).filePath("Índice.md")));
        documents::DocumentLibraryController conversion(tasks,root.path(),nullptr,server.serverPort(),true);QSignalSpy converted(&conversion,&documents::DocumentLibraryController::completed);
        conversion.addInputs({QUrl::fromLocalFile(input)});conversion.analyze();QTRY_COMPARE_WITH_TIMEOUT(converted.size(),1,15000);QVERIFY(!converted.last().first().toBool());QVERIFY(!conversion.hasPlan());QVERIFY(controller.hasPlan());QVERIFY(QFileInfo::exists(QDir(controller.resultFolder()).filePath("Índice.md")));
    }
    void documentLibraryExportsWithoutOllamaOrOverwritingNotes(){
        QTemporaryDir root;QVERIFY(root.isValid());const auto source=QDir(root.path()).filePath("Entrada");const auto output=QDir(root.path()).filePath("Bóveda ñ");QVERIFY(QDir().mkpath(source));QVERIFY(QDir().mkpath(output));
        for(const auto &name:{"Ceramica.md","Estratigrafia.md"}){QFile file(QDir(source).filePath(name));QVERIFY(file.open(QIODevice::WriteOnly));file.write("# Campo\nCeramica estratigrafia compartida.\n");}
        const auto original=contents(QDir(source).filePath("Ceramica.md"));QFile keep(QDir(output).filePath("Mi nota.md"));QVERIFY(keep.open(QIODevice::WriteOnly));keep.write("USER NOTE");keep.close();
        const auto profile=QDir(root.path()).filePath("Perfil");Store store(profile);TaskManager tasks(store);documents::DocumentLibraryController controller(tasks,profile);QSignalSpy completed(&controller,&documents::DocumentLibraryController::completed);
        controller.addInputs({QUrl::fromLocalFile(source)});controller.analyze();QTRY_COMPARE_WITH_TIMEOUT(completed.size(),1,15000);QVERIFY2(completed.last().first().toBool(),qPrintable(controller.message()));QCOMPARE(controller.readyCount(),2);QVERIFY(controller.hasPlan());QVERIFY(!controller.topics().isEmpty());
        controller.exportLibrary(QUrl::fromLocalFile(output),true);QTRY_COMPARE_WITH_TIMEOUT(completed.size(),2,15000);QVERIFY2(completed.last().first().toBool(),qPrintable(controller.message()));const auto folder=controller.resultFolder();QVERIFY(QFileInfo::exists(QDir(folder).filePath("Índice.md")));QVERIFY(QFileInfo::exists(QDir(folder).filePath("archaeohub-library.json")));
        QCOMPARE(contents(QDir(output).filePath("Mi nota.md")),QByteArray("USER NOTE"));QCOMPARE(contents(QDir(source).filePath("Ceramica.md")),original);QCOMPARE(tasks.activeCount(),0);
        controller.analyze();controller.cancel();QTRY_COMPARE_WITH_TIMEOUT(completed.size(),3,15000);QVERIFY(!completed.last().first().toBool());QCOMPARE(controller.resultFolder(),folder);QVERIFY(QFileInfo::exists(QDir(folder).filePath("Índice.md")));QCOMPARE(tasks.activeCount(),0);
    }
    void catalogWritesAndErrorsPreserveOriginals(){
        QVERIFY2(QFileInfo::exists(QDir(QCoreApplication::applicationDirPath()).filePath("modules/catalog/engine/CatalogWorker.exe")),"Freeze the catalog engine before native module acceptance tests");
        QTemporaryDir root;QVERIFY(root.isValid());const auto source=QDir(root.path()).filePath("Originales ñ"),output=QDir(root.path()).filePath("Trabajo");
        QVERIFY(QDir().mkpath(source));QVERIFY(QDir().mkpath(output));
        const auto imagePath=QDir(source).filePath("Prueba.png");QImage image(64,48,QImage::Format_RGB32);image.fill(QColor(12,100,82));QVERIFY(image.save(imagePath));
        const auto original=contents(imagePath);Store store(QDir(root.path()).filePath("Hub"));TaskManager tasks(store);catalog::CatalogController controller(tasks,QDir(root.path()).filePath("Hub"));
        controller.openCatalog(source,output,"QA-ONLY","2");QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),15000);QVERIFY2(!controller.error(),qPrintable(controller.message()));QVERIFY(controller.opened());QCOMPARE(controller.items().size(),1);
        const auto id=controller.items().first().toMap()["id"].toString();controller.select(id);QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);
        QVERIFY(!controller.selection()["preview"].toMap()["url"].toString().isEmpty());
        QVariantMap form{{"operation","2"},{"unitType","Pozo"},{"unit","7"},{"level","1"},{"subunitType","Cuadro"},{"subunit","A"},{"view","Prueba"},{"notes","Descripción ñ"}};
        controller.propose(form);QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QVERIFY(!controller.proposedName().isEmpty());
        const auto predicted=controller.proposedName();
        controller.save(form,{});QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QVERIFY2(!controller.error(),qPrintable(controller.message()));QCOMPARE(controller.state()["registered"].toInt(),1);
        const auto copy=QDir(output).filePath("Entrega_Museo/Fotos/"+predicted);QCOMPARE(contents(copy),original);
        controller.closeCatalog();QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);
        controller.loadCatalog(QUrl::fromLocalFile(QDir(output).filePath("Entrega_Museo/Catalogo_fotografico_pozos.xlsx")),source);
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),10000);QVERIFY2(!controller.error(),qPrintable(controller.message()));QVERIFY(controller.opened());QCOMPARE(controller.state()["site"].toString(),QString("QA-ONLY"));QVERIFY(!controller.awaitingInput());QCOMPARE(controller.selection()["id"].toString(),id);
        form["unit"]="8";controller.correct(form);QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QVERIFY(!controller.error());QCOMPARE(controller.selection()["record"].toMap()["Unidad"].toString(),QString("8"));QCOMPARE(controller.selection()["id"].toString(),id);
        const auto report=QDir(output).filePath("GPS.xlsx");controller.exportGps(QUrl::fromLocalFile(report));QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QVERIFY2(!controller.error(),qPrintable(controller.message()));const auto gps=contents(report);QVERIFY(!gps.isEmpty());
        controller.exportGps(QUrl::fromLocalFile(report));QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QVERIFY(controller.error());QCOMPARE(contents(report),gps);
        controller.withdraw(false);QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QVERIFY(controller.error());QCOMPARE(controller.state()["registered"].toInt(),1);
        controller.withdraw(true);QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QVERIFY(!controller.error());QCOMPARE(controller.state()["registered"].toInt(),0);QCOMPARE(controller.state()["skipped"].toInt(),1);
        controller.skip();QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QVERIFY(!controller.error());QCOMPARE(controller.state()["skipped"].toInt(),0);
        catalog::CatalogController other(tasks,QDir(root.path()).filePath("OtherHub"));other.openCatalog(source,output,"QA-ONLY","2");QTRY_VERIFY_WITH_TIMEOUT(!other.busy(),10000);QVERIFY(other.error());QVERIFY(!other.opened());QVERIFY(controller.opened());
        controller.closeCatalog();QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QVERIFY(!controller.opened());QCOMPARE(contents(imagePath),original);QCOMPARE(tasks.activeCount(),0);
    }
    void coordinateResultsExportAndCancellation(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);coordinates::CoordinateController controller(tasks,root.path());
        QJsonObject request{{"op","convert"},{"source","EPSG:5365"},{"target","EPSG:5367"},{"rows",QJsonArray{QJsonObject{{"id","CONTROL"},{"x","-84"},{"y","10"}}}}};
        QVERIFY(controller.request(request));QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),15000);QVERIFY2(!controller.error(),qPrintable(controller.message()));QCOMPARE(controller.rows()->rowCount(),1);
        const auto result=controller.lastResult();const auto row=result["rows"].toArray().first().toObject();QCOMPARE(row["status"].toString(),QString("ok"));QVERIFY(std::abs(row["resultX"].toDouble()-500000)<1e-6);
        const auto path=QDir(root.path()).filePath("Resultado.csv");controller.exportFile(QUrl::fromLocalFile(path),"csv");QVERIFY(!controller.error());const auto bytes=contents(path);QVERIFY(bytes.contains("EPSG:5367"));
        controller.exportFile(QUrl::fromLocalFile(path),"csv");QVERIFY(controller.error());QCOMPARE(contents(path),bytes);
        const auto xlsx=QDir(root.path()).filePath("Resultado ñ.xlsx");controller.exportFile(QUrl::fromLocalFile(xlsx),"xlsx");QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),15000);QVERIFY2(!controller.error(),qPrintable(controller.message()));const auto excel=contents(xlsx);QVERIFY(excel.startsWith("PK"));
        controller.importSpreadsheet(QUrl::fromLocalFile(xlsx));QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),15000);QVERIFY(!controller.error());QVERIFY(controller.sheets().contains("Coordenadas"));
        controller.selectSheet("Coordenadas");QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),15000);QVERIFY(!controller.error());QCOMPARE(controller.inputSheet(),QString("Coordenadas"));QVERIFY(controller.tableText().contains("CONTROL"));QCOMPARE(controller.lastResult(),result);
        controller.exportFile(QUrl::fromLocalFile(xlsx),"xlsx");QVERIFY(controller.error());QCOMPARE(contents(xlsx),excel);
        controller.describe("EPSG:99999999","EPSG:4326");QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),10000);QVERIFY(controller.error());QCOMPARE(controller.lastResult(),result);QCOMPARE(controller.rows()->rowCount(),1);
        QJsonArray many;for(int i=0;i<10000;++i)many.append(QJsonObject{{"id",QString::number(i)},{"x","-84"},{"y","10"}});request["rows"]=many;
        QVERIFY(controller.request(request));controller.cancel();QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),10000);QCOMPARE(controller.technicalCode(),QString("job.cancelled"));QCOMPARE(controller.lastResult(),result);QCOMPARE(tasks.activeCount(),0);
    }
    void transcriptionIsBundledAndReportsErrorsWithoutExternalApp(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);qputenv("GAMBOA_CONFIG_DIR",root.path().toUtf8());
        transcription::TranscriptionController controller(tasks,root.path(),{});QVERIFY(!controller.ready());controller.initialize();
        QTRY_VERIFY_WITH_TIMEOUT(controller.ready(),15000);QCOMPARE(controller.state()["models"].toList().size(),4);QVERIFY(!controller.busy());
        QSignalSpy finished(&controller,&transcription::TranscriptionController::batchFinished);controller.start();
        QTRY_COMPARE_WITH_TIMEOUT(finished.size(),1,10000);QVERIFY(!finished.first().first().toBool());QVERIFY(!controller.message().isEmpty());QCOMPARE(tasks.activeCount(),0);
        qunsetenv("GAMBOA_CONFIG_DIR");
    }
    void folderOpeningUsesDirectoryServiceWithoutTreatingItAsFile(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);Volumes volumes(store);Registry registry(store,volumes,root.path());Logger logger(root.path());
        Hub hub(store,registry,volumes,tasks,logger,"QA","0.4.0");FolderProbe probe;
        QDesktopServices::setUrlHandler("file",&probe,"capture");auto cleanup=qScopeGuard([]{QDesktopServices::unsetUrlHandler("file");});
        const auto url=QUrl::fromLocalFile(root.path());hub.openFolder(url);QCOMPARE(probe.opened,url);QVERIFY(!hub.noticeError());
        probe.opened={};hub.openFolder(QUrl::fromLocalFile(QDir(root.path()).filePath("missing")));QVERIFY(probe.opened.isEmpty());QVERIFY(hub.noticeError());
    }
    void inventoryNativeBridgeUsesUtf8AndOwnDatabase(){
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);inventory::InventoryController controller(tasks,root.path());
        QSignalSpy done(&controller,&inventory::InventoryController::completed);const auto db=QDir(root.path()).filePath("Inventario ñ.ahinv");
        controller.create(QUrl::fromLocalFile(db),{{"project","Proyecto cerámica"},{"site","QA"}});
        QTRY_COMPARE_WITH_TIMEOUT(done.size(),1,15000);QVERIFY2(done.last().first().toBool(),qPrintable(controller.message()));QVERIFY(controller.opened());
        controller.add({{"operacion","2"},{"pozo","007"},{"q_cer",14},{"cantidad_original",14},{"comentarios_laboratorio","Cerámica sintética"}});
        QTRY_COMPARE_WITH_TIMEOUT(done.size(),2,15000);QVERIFY2(done.last().first().toBool(),qPrintable(controller.message()));QCOMPARE(controller.rows().size(),1);
        QCOMPARE(controller.rows().first().toMap().value("comentarios_laboratorio").toString(),QString("Cerámica sintética"));
        const auto output=QDir(root.path()).filePath("Análisis.xlsx");controller.exportFile(QUrl::fromLocalFile(output));
        QTRY_COMPARE_WITH_TIMEOUT(done.size(),3,15000);QVERIFY2(done.last().first().toBool(),qPrintable(controller.message()));QVERIFY(QFileInfo::exists(output));
        const auto before=contents(output);controller.exportFile(QUrl::fromLocalFile(output));QTRY_COMPARE_WITH_TIMEOUT(done.size(),4,15000);QVERIFY(!done.last().first().toBool());QCOMPARE(contents(output),before);QCOMPARE(tasks.activeCount(),0);
    }
    void documentSummaryPreservesSourceResultAndExport(){
        int truncate=0,generated=0;bool remote=false;
        QTemporaryDir root;Store store(root.path());TaskManager tasks(store);QTcpServer server;QVERIFY(server.listen(QHostAddress::LocalHost,0));
        connect(&server,&QTcpServer::newConnection,this,[&]{while(server.hasPendingConnections()){
            auto socket=server.nextPendingConnection();auto input=std::make_shared<QByteArray>();
            connect(socket,&QTcpSocket::readyRead,socket,[socket,input,&truncate,&generated,&remote]{*input+=socket->readAll();const auto end=input->indexOf("\r\n\r\n");if(end<0)return;
                const auto header=input->left(end);qsizetype length=0;for(const auto &line:header.split('\n'))if(line.toLower().startsWith("content-length:"))length=line.mid(15).trimmed().toLongLong();if(input->size()<end+4+length)return;
                const bool get=header.startsWith("GET"),show=header.contains("/api/show ");const bool cut=!get&&!show&&truncate>0;if(cut)--truncate;if(!get&&!show)++generated;
                const auto object=get?QJsonObject{{"models",QJsonArray{QJsonObject{{"name","fixture:local"}},QJsonObject{{"name","fixture:cloud"},{"remote_host","https://example.invalid"}}}}}:show?(remote?QJsonObject{{"remote_model","hidden-remote"},{"remote_host","https://example.invalid"}}:QJsonObject{}):QJsonObject{{"response","Resumen del pozo 7: 14 fragmentos. [D1:texto]"},{"done_reason",cut?"length":"stop"}};
                const auto body=QJsonDocument(object).toJson(QJsonDocument::Compact);socket->write("HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nConnection: close\r\nContent-Length: "+QByteArray::number(body.size())+"\r\n\r\n"+body);socket->disconnectFromHost();
            });connect(socket,&QTcpSocket::disconnected,socket,&QObject::deleteLater);
        }});
        const auto inputPath=QDir(root.path()).filePath("Notas.md");QFile file(inputPath);QVERIFY(file.open(QIODevice::WriteOnly));const QByteArray original="# Campo\nPozo 7: 14 fragmentos.\n";file.write(original);file.close();
        documents::DocumentController controller(tasks,root.path(),nullptr,server.serverPort());controller.initialize();QTRY_VERIFY_WITH_TIMEOUT(!controller.models().isEmpty(),10000);
        controller.addFiles({QUrl::fromLocalFile(inputPath)});QCOMPARE(controller.files().size(),1);QSignalSpy finished(&controller,&documents::DocumentController::completed);controller.generate();
        QTRY_COMPARE_WITH_TIMEOUT(finished.size(),1,15000);QVERIFY2(finished.first().first().toBool(),qPrintable(controller.message()));QVERIFY(controller.summary().contains("14"));QVERIFY(controller.summary().contains("Notas.md"));const auto summary=controller.summary();QCOMPARE(contents(inputPath),original);
        const auto output=QDir(root.path()).filePath("Resumen.md");controller.exportSummary(QUrl::fromLocalFile(output));const auto exported=contents(output);QVERIFY(!exported.isEmpty());controller.exportSummary(QUrl::fromLocalFile(output));QCOMPARE(contents(output),exported);
        truncate=1;controller.generate();QTRY_COMPARE_WITH_TIMEOUT(finished.size(),2,15000);QVERIFY(finished.last().first().toBool());QCOMPARE(controller.summary(),summary);QCOMPARE(truncate,0);
        truncate=2;controller.generate();QTRY_COMPARE_WITH_TIMEOUT(finished.size(),3,15000);QVERIFY(!finished.last().first().toBool());QCOMPARE(controller.summary(),summary);QVERIFY(controller.message().contains("límite"));
        controller.generate();controller.cancel();QVERIFY(!controller.busy());QCOMPARE(controller.summary(),summary);QCOMPARE(contents(inputPath),original);QCOMPARE(tasks.activeCount(),0);
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(),5000);QTest::qWait(100);
        QCOMPARE(controller.models(),QStringList{"fixture:local"});
        remote=true;const auto requests=generated;const auto completedCount=finished.size();controller.generate();
        QTRY_COMPARE_WITH_TIMEOUT(finished.size(),completedCount+1,5000);QVERIFY(!finished.last().first().toBool());
        QCOMPARE(generated,requests);QCOMPARE(controller.summary(),summary);QCOMPARE(contents(inputPath),original);QCOMPARE(tasks.activeCount(),0);
    }
};
QTEST_MAIN(NativeControllerContracts)
#include "native_controller_tests.moc"
