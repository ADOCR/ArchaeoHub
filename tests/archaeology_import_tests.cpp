#include "modules/archaeology/ImportService.h"
#include "core/archaeology/ProjectStore.h"
#include <QtTest>
#include <QFile>
#include <QTemporaryDir>

using namespace workbench::archaeology;
class ArchaeologyImportTests : public QObject {
    Q_OBJECT
private slots:
    void quotedCsvPreservesIdentityAndMissingValues(){
        QTemporaryDir temporary;QVERIFY(temporary.isValid());
        const auto path=temporary.filePath("input.csv");QFile file(path);QVERIFY(file.open(QIODevice::WriteOnly));
        file.write("\xef\xbb\xbfpozo;nombre;superior;inferior\r\n0007;\"Texto; con \"\"comillas\"\"\nsegunda línea\";0;\r\n");file.close();
        const auto preview=ImportService::preview(path);QCOMPARE(preview["rows"].toList().size(),1);
        const auto rows=ImportService::mapRows(preview["rows"].toList(),{{"originalId","pozo"},{"title","nombre"},{"depthTop","superior"},{"depthBottom","inferior"}},"pit");
        const auto row=rows.first().toMap();QCOMPARE(row["originalId"].toString(),QString("0007"));
        QVERIFY(row["title"].toString().contains("\"comillas\"\nsegunda"));
        QCOMPARE(row["data"].toMap()["depthTop"].toDouble(),0.0);QVERIFY(row["data"].toMap()["depthBottom"].isNull());
        QCOMPARE(row["data"].toMap()["source"].toMap()["row"].toInt(),2);
    }
    void invalidRowsAndIdempotentRetry(){
        QTemporaryDir temporary;QVERIFY(temporary.isValid());
        QFile file(temporary.filePath("input.csv"));QVERIFY(file.open(QIODevice::WriteOnly));file.write("pozo,longitud,latitud,crs\n0007,-84.1,9.9,EPSG:4326\n0008,-84.1,no-numero,EPSG:4326\n0007,-84.1,9.9,EPSG:4326\n");file.close();
        const auto preview=ImportService::preview(file.fileName());
        const auto rows=ImportService::mapRows(preview["rows"].toList(),{{"originalId","pozo"},{"longitude","longitud"},{"latitude","latitud"},{"sourceCrs","crs"}},"pit");
        QVERIFY(!rows[1].toMap()["importError"].toString().isEmpty());
        ProjectStore store(temporary.filePath("project"),true,"QA sintético","Pruebas");
        const auto first=store.importRows("pit",rows,"reject","Pruebas");
        QCOMPARE(store.records("pit").size(),1);QCOMPARE(first["acceptedCount"].toInt(),1);
        QVERIFY(first["rejectedCount"].toInt()>=1);
        store.importRows("pit",rows,"skip","Pruebas");QCOMPARE(store.records("pit").size(),1);
    }
    void malformedCsvCannotBecomeValidRecord(){
        QTemporaryDir temporary;
        QFile file(temporary.filePath("broken.csv"));QVERIFY(file.open(QIODevice::WriteOnly));file.write("id,nombre\n007,\"sin cierre");file.close();
        QVERIFY_EXCEPTION_THROWN(ImportService::preview(file.fileName()),std::exception);
        QFile wrong(temporary.filePath("columns.csv"));QVERIFY(wrong.open(QIODevice::WriteOnly));wrong.write("id,id\n1,2\n");wrong.close();
        QVERIFY_EXCEPTION_THROWN(ImportService::preview(wrong.fileName()),std::exception);
    }
};
QTEST_GUILESS_MAIN(ArchaeologyImportTests)
#include "archaeology_import_tests.moc"
