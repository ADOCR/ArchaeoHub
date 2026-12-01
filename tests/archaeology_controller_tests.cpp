#include "ui/archaeology/ArchaeologyController.h"
#include "core/archaeology/ProjectStore.h"
#include <QtTest>
#include <QFile>
#include <QTemporaryDir>
#include <stdexcept>

using namespace workbench::archaeology;

namespace {
void writeSynthetic(const QString &path, const QByteArray &bytes) {
    QFile file(path);
    if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size())
        throw std::runtime_error("No se pudo preparar el archivo sintético.");
}
QVariantMap pit(const QString &originalId = "0007") {
    return {{"kind", "pit"}, {"originalId", originalId}, {"title", "Pozo sintético"}, {"data", QVariantMap{}}};
}
QVariantMap request(const QVariantMap &record) {
    return {{"record", record}, {"actor", "Persona de prueba"}, {"reason", "Registro sintético"}};
}
}

class ArchaeologyControllerTests final : public QObject {
    Q_OBJECT
private slots:
    void recordsRemainEditableAfterReopenAndFailedSwitch() {
        QTemporaryDir temporary;
        QVERIFY(temporary.isValid());
        ArchaeologyController controller;
        QVERIFY(controller.open(QUrl::fromLocalFile(temporary.path()), "Proyecto", "Persona de prueba"));
        const auto directory = temporary.filePath("Proyecto");
        const auto projectId = controller.project().value("id");
        QVERIFY(!controller.open(QUrl::fromLocalFile(temporary.path()), "Proyecto", "Persona de prueba"));
        QCOMPARE(controller.project().value("id"), projectId);
        QCOMPARE(controller.project().value("directory").toString(), directory);
        QVERIFY(controller.execute("save", request(pit())));
        const auto savedId = controller.result().value("savedId").toString();
        QVERIFY(!savedId.isEmpty());
        QCOMPARE(controller.records().size(), 1);
        QVERIFY(!controller.open(QUrl("https://example.invalid/proyecto"), {}, {}));
        QCOMPARE(controller.project().value("id"), projectId);
        QVERIFY(!controller.open(QUrl::fromLocalFile(temporary.filePath("inexistente")), {}, {}));
        QCOMPARE(controller.project().value("id"), projectId);
        QVERIFY(controller.close());
        QVERIFY(controller.project().isEmpty());
        QVERIFY(controller.open(QUrl::fromLocalFile(directory), {}, {}));
        QCOMPARE(controller.records().first().toMap().value("originalId").toString(), QString("0007"));
        auto record = controller.records().first().toMap();
        record.insert("title", "Título corregido");
        QVERIFY(controller.execute("save", request(record)));
        QVERIFY(controller.execute("history", {{"id", savedId}}));
        QCOMPARE(controller.result().value("history").toList().size(), 2);
    }

    void failedPreviewCannotImportPreviousFile() {
        QTemporaryDir temporary;
        ArchaeologyController controller;
        QVERIFY(controller.open(QUrl::fromLocalFile(temporary.path()), "Proyecto", "Persona de prueba"));
        const auto csv = temporary.filePath("entrada.csv");
        writeSynthetic(csv, "pozo,nombre\n0007,Pozo sintético\n");
        const QVariantMap importOptions{{"kind", "pit"}, {"mapping", QVariantMap{{"originalId", "pozo"}, {"title", "nombre"}}},
                                       {"policy", "reject"}, {"actor", "Persona de prueba"}};
        QVERIFY(controller.execute("preview", {{"url", QUrl::fromLocalFile(csv)}}));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QVERIFY(!controller.result().contains("error"));
        QCOMPARE(controller.result().value("rows").toList().size(), 1);
        QVERIFY(controller.execute("preview", {{"url", QUrl::fromLocalFile(temporary.filePath("ausente.csv"))}}));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QVERIFY(controller.result().contains("error"));
        QVERIFY(!controller.execute("import", importOptions));
        QVERIFY(controller.records().isEmpty());
        QVERIFY(controller.execute("preview", {{"url", QUrl::fromLocalFile(csv)}}));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QVERIFY(controller.execute("import", importOptions));
        QVERIFY(controller.busy());
        QVERIFY(!controller.close());
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QVERIFY2(!controller.result().contains("error"), qPrintable(controller.status()));
        QCOMPARE(controller.result().value("acceptedCount").toInt(), 1);
        QCOMPARE(controller.records().first().toMap().value("originalId").toString(), QString("0007"));
        QVERIFY(controller.execute("save", request(pit("0008"))));
        QCOMPARE(controller.records().size(), 2);
    }

    void geographicImportRequiresAnExplicitCrs() {
        QTemporaryDir temporary;
        ArchaeologyController controller;
        QVERIFY(controller.open(QUrl::fromLocalFile(temporary.path()), "Proyecto", "Persona de prueba"));
        const auto csv = temporary.filePath("coordenadas.csv");
        writeSynthetic(csv, "pozo,longitud,latitud\n0007,-84.1,9.95\n");
        QVariantMap options{{"kind", "pit"}, {"mapping", QVariantMap{{"originalId", "pozo"}, {"longitude", "longitud"}, {"latitude", "latitud"}}},
                            {"policy", "reject"}, {"actor", "Persona de prueba"}};
        QVERIFY(controller.execute("preview", {{"url", QUrl::fromLocalFile(csv)}}));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QVERIFY(controller.execute("import", options));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QCOMPARE(controller.result().value("acceptedCount").toInt(), 0);
        QCOMPARE(controller.result().value("rejectedCount").toInt(), 1);
        QVERIFY(controller.records().isEmpty());
        QVERIFY(controller.execute("preview", {{"url", QUrl::fromLocalFile(csv)}}));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        options.insert("coordinateCrs", "EPSG:5367");
        QVERIFY(!controller.execute("import", options));
        options.insert("coordinateCrs", "EPSG:4326");
        QVERIFY(controller.execute("import", options));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QCOMPARE(controller.result().value("acceptedCount").toInt(), 1);
        QCOMPARE(controller.records().size(), 1);
        const auto data = controller.records().first().toMap().value("data").toMap();
        QCOMPARE(data.value("sourceCrs").toString(), QString("EPSG:4326"));
        QCOMPARE(data.value("longitude").toDouble(), -84.1);
        QCOMPARE(data.value("latitude").toDouble(), 9.95);
        // Un CRS declarado en la tabla se conserva aunque se confirme el valor por defecto.
        writeSynthetic(csv, "pozo,longitud,latitud,crs\n0008,-84.2,9.96,EPSG:5367\n");
        QVERIFY(controller.execute("preview", {{"url", QUrl::fromLocalFile(csv)}}));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        auto mapping = options.value("mapping").toMap();
        mapping.insert("sourceCrs", "crs");
        options.insert("mapping", mapping);
        QVERIFY(controller.execute("import", options));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QCOMPARE(controller.result().value("acceptedCount").toInt(), 0);
        QCOMPARE(controller.result().value("rejectedCount").toInt(), 1);
        QCOMPARE(controller.records().size(), 1);
    }

    void managedAttachmentBackupAndRestoreReleaseLocks() {
        QTemporaryDir temporary;
        const auto original = temporary.filePath("original.txt");
        writeSynthetic(original, "Evidencia sintética conservada\n");
        ArchaeologyController controller;
        QVERIFY(controller.open(QUrl::fromLocalFile(temporary.path()), "Proyecto", "Persona de prueba"));
        QVERIFY(controller.execute("save", request(pit())));
        const auto pitId = controller.result().value("savedId").toString();
        QVERIFY(controller.execute("attach", {{"url", QUrl::fromLocalFile(original)}, {"id", pitId}, {"managed", true}, {"actor", "Persona de prueba"}}));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QVERIFY2(!controller.result().contains("error"), qPrintable(controller.status()));
        QCOMPARE(controller.records().size(), 2);
        QVERIFY(controller.execute("backup", {{"url", QUrl::fromLocalFile(temporary.path())}, {"name", "Respaldo"}}));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QVERIFY2(!controller.result().contains("error"), qPrintable(controller.status()));
        QCOMPARE(controller.project().value("name").toString(), QString("Proyecto"));
        QVERIFY(QFile::exists(temporary.filePath("Respaldo/project.sqlite")));
        QVERIFY(controller.execute("backup", {{"url", QUrl::fromLocalFile(temporary.path())}, {"name", "Respaldo"}}));
        QTRY_VERIFY_WITH_TIMEOUT(!controller.busy(), 15000);
        QVERIFY(controller.result().contains("error"));
        QCOMPARE(controller.records().size(), 2);
        QVERIFY(controller.close());
        ArchaeologyController restorer;
        QVERIFY(restorer.execute("restore", {{"url", QUrl::fromLocalFile(temporary.filePath("Respaldo"))},
                                               {"destination", QUrl::fromLocalFile(temporary.path())}, {"name", "Restaurado"}}));
        QTRY_VERIFY_WITH_TIMEOUT(!restorer.busy(), 15000);
        QVERIFY2(!restorer.result().contains("error"), qPrintable(restorer.status()));
        QVERIFY(restorer.open(QUrl::fromLocalFile(temporary.filePath("Restaurado")), {}, {}));
        QCOMPARE(restorer.records().size(), 2);
    }

    void manualTaskChecksRecordLinksAndBlocksProjectSwitchWhileRunning() {
        QTemporaryDir temporary;
        ArchaeologyController controller;
        QVERIFY(controller.open(QUrl::fromLocalFile(temporary.path()), "Proyecto", "Persona de prueba"));
        QVERIFY(controller.execute("save", request(pit())));
        const auto pitId = controller.result().value("savedId").toString();
        QVariantMap task{{"action", "enqueue"}, {"name", "Verificar pozo"}, {"type", "manual"},
                         {"items", QVariantList{QVariantMap{{"title", "Comprobar ficha"}}}},
                         {"metadata", QVariantMap{{"responsible", "Persona de prueba"}, {"recordIds", QStringList{"no-existe"}}}}};
        QVERIFY(!controller.execute("task", task));
        QVERIFY(controller.tasks().isEmpty());
        task.insert("metadata", QVariantMap{{"responsible", "Persona de prueba"}, {"recordIds", QStringList{pitId}}});
        QVERIFY(controller.execute("task", task));
        const auto taskId = controller.result().value("taskId").toString();
        QVERIFY(!taskId.isEmpty());
        QVERIFY(controller.execute("task", {{"action", "start"}, {"id", taskId}}));
        QVERIFY(!controller.close());
        QVERIFY(!controller.open(QUrl::fromLocalFile(temporary.path()), "Otro", "Persona de prueba"));
        QVERIFY(controller.execute("task", {{"action", "complete"}, {"id", taskId}, {"reason", "Ficha revisada por la persona responsable"}}));
        QCOMPARE(controller.tasks().first().toMap().value("state").toString(), QString("completed"));
        QVERIFY(controller.close());
    }
    void recordsArePagedAndFilteredInStore() {
        QTemporaryDir temporary;
        const auto directory = temporary.filePath("Proyecto");
        QString pitId, lastContext;
        {
            ProjectStore store(directory, true, "Proyecto", "Persona de prueba");
            pitId = store.saveRecord(pit(), "Persona de prueba", "Alta");
            QVariantList rows;
            for (int i = 0; i < 450; ++i)
                rows << QVariantMap{{"originalId", QString("C-%1").arg(i, 4, 10, QChar('0'))}, {"parentId", pitId}, {"workState", i % 2 ? "executed" : "planned"}};
            QCOMPARE(store.importRows("context", rows, "reject", "Persona de prueba").value("acceptedCount").toInt(), 450);
            lastContext = store.recordPage({{"search", "C-0449"}}, 0, 1).value("rows").toList().first().toMap().value("id").toString();
        }
        ArchaeologyController controller;
        QVERIFY(controller.open(QUrl::fromLocalFile(directory), {}, {}));
        QCOMPARE(controller.records().size(), ArchaeologyController::PageSize);
        QCOMPARE(controller.recordPage().value("total").toInt(), 451);
        QCOMPARE(controller.recordCounts().value("total").toInt(), 451);
        QCOMPARE(controller.recordCounts().value("workState").toMap().value("executed").toInt(), 225);

        QSignalSpy records(&controller, &ArchaeologyController::recordsChanged);
        controller.loadRecordPage(400);
        QCOMPARE(controller.recordPage().value("offset").toInt(), 400);
        QCOMPARE(controller.records().size(), 51);
        QCOMPARE(records.count(), 1);
        controller.loadRecordPage(100000);
        QCOMPARE(controller.recordPage().value("offset").toInt(), 400);
        // Guardar en la última página la conserva.
        QVERIFY(controller.execute("save", request(pit("0008"))));
        QCOMPARE(controller.recordPage().value("offset").toInt(), 400);
        QCOMPARE(controller.recordPage().value("total").toInt(), 452);

        controller.setRecordFilter({{"kind", "pit"}});
        QCOMPARE(controller.recordPage().value("offset").toInt(), 0);
        QCOMPARE(controller.recordPage().value("total").toInt(), 2);
        controller.setRecordFilter({{"search", "C-01"}, {"workState", "executed"}});
        QCOMPARE(controller.recordPage().value("total").toInt(), 50);
        controller.setRecordFilter({});
        QCOMPARE(controller.recordPage().value("total").toInt(), 452);

        // La ficha seleccionada se obtiene aunque no esté en la página visible.
        QCOMPARE(controller.recordById(lastContext).value("originalId").toString(), QString("C-0449"));
        QVERIFY(controller.recordById("no-existe").isEmpty());
        const auto parents = controller.parentOptions("C-04", {}, true);
        QCOMPARE(parents.size(), 50);
        QCOMPARE(controller.parentOptions({}, {}, false).size(), 2);
        QCOMPARE(controller.parentOptions({}, pitId, false).size(), 1);
        QCOMPARE(controller.parentOptions({}, {}, true).size(), ArchaeologyController::PageSize);
        QVERIFY(controller.close());
        QVERIFY(controller.records().isEmpty());
        QCOMPARE(controller.recordPage().value("total").toInt(), 0);
    }
    void batchProgressDoesNotReloadRecords() {
        QTemporaryDir temporary;
        ArchaeologyController controller;
        QVERIFY(controller.open(QUrl::fromLocalFile(temporary.path()), "Proyecto", "Persona de prueba"));
        QVERIFY(controller.execute("save", request(pit())));
        QVariantList items;
        for (int i = 0; i < 120; ++i) {
            const auto path = temporary.filePath(QString("foto-%1.bin").arg(i, 3, 10, QChar('0')));
            writeSynthetic(path, QByteArray(4096, char('a' + i % 26)));
            items << QVariantMap{{"path", path}};
        }
        QVERIFY(controller.execute("task", {{"action", "enqueue"}, {"name", "Huellas"}, {"type", "hash"}, {"items", items}}));
        const auto taskId = controller.result().value("taskId").toString();
        QSignalSpy records(&controller, &ArchaeologyController::recordsChanged);
        QSignalSpy tasks(&controller, &ArchaeologyController::tasksChanged);
        QVERIFY(controller.execute("task", {{"action", "start"}, {"id", taskId}}));
        QTRY_COMPARE_WITH_TIMEOUT(controller.tasks().first().toMap().value("state").toString(), QString("completed"), 15000);
        QCOMPARE(controller.tasks().first().toMap().value("completed").toInt(), 120);
        // El avance del lote se agrupa y no reconstruye la lista de registros.
        QCOMPARE(records.count(), 0);
        QVERIFY2(tasks.count() < 60, qPrintable(QString::number(tasks.count())));
        QVERIFY(controller.close());
    }
};

QTEST_GUILESS_MAIN(ArchaeologyControllerTests)
#include "archaeology_controller_tests.moc"
