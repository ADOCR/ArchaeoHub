#include <QtTest>
#include <QTemporaryDir>
#include <QFile>
#include <QDir>
#include <QLockFile>
#include "core/archaeology/ProjectStore.h"
using namespace workbench::archaeology;

namespace {
QVariantMap pit(const QString &original = "0007") {
    return {{"kind", "pit"}, {"originalId", original}, {"title", "Pozo sintético"}, {"data", QVariantMap{}}};
}
void writeFile(const QString &path, const QByteArray &bytes) {
    QFile file(path); if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size()) throw std::runtime_error("No se pudo preparar el archivo sintético.");
}
}
class ProjectStoreTests : public QObject {
    Q_OBJECT
private slots:
    void persistenceAndRelationships() {
        QTemporaryDir temporary; const auto directory = temporary.filePath("project"); QString pitId, contextId;
        {
            ProjectStore store(directory, true, "Proyecto sintético", "Pruebas");
            QCOMPARE(store.project().value("timeZone").toString(), DefaultTimeZone);
            pitId = store.saveRecord(pit(), "Pruebas", "Alta sintética");
            contextId = store.saveRecord({{"kind", "context"}, {"originalId", "00"}, {"parentId", pitId}, {"data", QVariantMap{{"depthTop", 0.0}, {"depthBottom", 20.0}, {"depthUnit", "cm"}, {"height", QVariant{}}}}}, "Pruebas", "Alta de nivel");
            store.saveRecord({{"kind", "material"}, {"originalId", "000"}, {"parentId", contextId}, {"data", QVariantMap{{"quantity", 0}}}}, "Pruebas", "Alta material");
            QCOMPARE(store.history().size(), 4);
        }
        ProjectStore reopened(directory);
        QCOMPARE(reopened.record(pitId).value("originalId").toString(), QString("0007"));
        QCOMPARE(reopened.records("material", contextId).size(), 1);
        const auto data = reopened.record(contextId).value("data").toMap();
        QVERIFY(data.value("height").isNull()); QCOMPARE(data.value("depthTop").toDouble(), 0.0);
    }
    void optimisticConcurrencyAndAudit() {
        QTemporaryDir temporary; ProjectStore store(temporary.filePath("project"), true, "Prueba", "Pruebas");
        const auto id = store.saveRecord(pit(), "Pruebas", "Registro inicial"); auto original = store.record(id), changed = original;
        changed["title"] = "Corregido"; store.saveRecord(changed, "Persona", "Corrección documentada");
        QVERIFY_EXCEPTION_THROWN(store.saveRecord(original, "Persona", "Cambio obsoleto"), std::exception);
        QCOMPARE(store.record(id).value("title").toString(), QString("Corregido"));
        const auto history = store.history(id); QCOMPARE(history.size(), 2);
        QCOMPARE(history.last().toMap().value("actor").toString(), QString("Persona"));
        QCOMPARE(history.last().toMap().value("before").toMap().value("title").toString(), QString("Pozo sintético"));
    }
    void validationIsAtomic() {
        QTemporaryDir temporary; ProjectStore store(temporary.filePath("project"), true, "Prueba", "Pruebas");
        const auto id = store.saveRecord(pit(), "Pruebas", "Alta"); const auto historyCount = store.history().size();
        QVERIFY_EXCEPTION_THROWN(store.saveRecord({{"kind", "context"}, {"originalId", "01"}, {"parentId", id}, {"data", QVariantMap{{"depthTop", 10}, {"depthBottom", 5}, {"depthUnit", "cm"}}}}, "Pruebas", "Nivel inválido"), std::exception);
        QVERIFY_EXCEPTION_THROWN(store.saveRecord({{"kind", "context"}, {"originalId", "02"}, {"parentId", "no-existe"}}, "Pruebas", "Relación inválida"), std::exception);
        auto invalid = pit("08"); invalid["workState"] = "completed";
        QVERIFY_EXCEPTION_THROWN(store.saveRecord(invalid, "Pruebas", "Estado de otro dominio"), std::exception);
        invalid = pit("09"); invalid["originalId"] = 9;
        QVERIFY_EXCEPTION_THROWN(store.saveRecord(invalid, "Pruebas", "Identificador numérico"), std::exception);
        QCOMPARE(store.records().size(), 1); QCOMPARE(store.history().size(), historyCount);
    }
    void explicitImportConflictsAndRetry() {
        QTemporaryDir temporary; ProjectStore store(temporary.filePath("project"), true, "Prueba", "Pruebas");
        auto malformed = pit("0009"); malformed["importError"] = "Latitud no numérica"; malformed["_row"] = 12;
        auto verified = pit(); verified["workState"] = "verified"; verified["reviewState"] = "validated";
        auto first = store.importRows("pit", {verified, pit(), malformed}, "reject", "Pruebas");
        QCOMPARE(first.value("acceptedCount").toInt(), 1); QCOMPARE(first.value("rejectedCount").toInt(), 2);
        QCOMPARE(first.value("rejected").toList().last().toMap().value("row").toInt(), 12);
        QCOMPARE(store.records().size(), 1);
        const auto id = store.records().first().toMap().value("id").toString();
        const auto retry = store.importRows("pit", {pit()}, "skip", "Pruebas");
        QCOMPARE(retry.value("pendingCount").toInt(), 1);
        QCOMPARE(retry.value("pending").toList().first().toMap().value("record").toMap().value("id").toString(), id);
        QCOMPARE(store.records().size(), 1);
        auto badUpdate = pit(); badUpdate["data"] = "dato mal formado";
        QCOMPARE(store.importRows("pit", {badUpdate}, "update", "Persona").value("rejectedCount").toInt(), 1);
        auto newSource = pit(); newSource["data"] = QVariantMap{{"source", "Lote sintético"}};
        QCOMPARE(store.importRows("pit", {newSource}, "update", "Persona").value("acceptedCount").toInt(), 1);
        QCOMPARE(store.record(id).value("reviewState").toString(), QString("validated"));
        QCOMPARE(store.record(id).value("validatedBy").toString(), QString("Pruebas"));
        auto updated = pit(); updated["title"] = "Título importado";
        QCOMPARE(store.importRows("pit", {updated}, "update", "Persona").value("acceptedCount").toInt(), 1);
        QCOMPARE(store.record(id).value("title").toString(), QString("Título importado"));
        QCOMPARE(store.record(id).value("workState").toString(), QString("verified"));
        QCOMPARE(store.record(id).value("reviewState").toString(), QString("pending"));
        QVERIFY(!store.record(id).contains("validatedBy"));
        QVERIFY(!store.record(id).contains("validatedAt"));
        QCOMPARE(store.record(id).value("updatedBy").toString(), QString("Persona"));
        const auto history = store.history(id);
        QCOMPARE(history.size(), 3);
        QCOMPARE(history.last().toMap().value("before").toMap().value("validatedBy").toString(), QString("Pruebas"));
    }
    void coordinateCorrectionInvalidatesPriorTransformation() {
        QTemporaryDir temporary;
        ProjectStore store(temporary.filePath("project"), true, "Prueba", "Pruebas");
        auto input = pit();
        QVariantMap position{{"longitude", -84.0}, {"latitude", 10.0}, {"sourceCrs", "EPSG:4326"}};
        input["data"] = position;
        const auto id = store.saveRecord(input, "Pruebas", "Alta");
        auto current = store.record(id);
        auto transformation = position;
        transformation["targetCrs"] = "EPSG:5367";
        position["coordinateTransformation"] = transformation;
        current["data"] = position;
        store.saveRecord(current, "Pruebas", "Asociar derivación sintética a sus coordenadas");
        current = store.record(id);
        QVERIFY(current.value("data").toMap().contains("coordinateTransformation"));
        position["longitude"] = -84.1;
        current["data"] = position;
        store.saveRecord(current, "Pruebas", "Corregir longitud");
        QVERIFY(!store.record(id).value("data").toMap().contains("coordinateTransformation"));
        const auto before = store.history(id).last().toMap().value("before").toMap();
        QVERIFY(before.value("data").toMap().contains("coordinateTransformation"));
    }
    void automaticProposalsRequireHumanReviewAtStorageBoundary() {
        QTemporaryDir temporary; ProjectStore store(temporary.filePath("project"), true, "Prueba", "Pruebas");
        auto automatic = pit(); automatic["reviewState"] = "validated";
        automatic["data"] = QVariantMap{{"origin", "automatic"}, {"proposal", "Clasificación propuesta"}, {"source", "Motor sintético"}};
        QVERIFY_EXCEPTION_THROWN(store.saveRecord(automatic, "Motor", "Propuesta"), std::exception);
        const auto report = store.importRows("pit", {automatic}, "reject", "Motor"); QCOMPARE(report.value("rejectedCount").toInt(), 1);
        auto data = automatic.value("data").toMap(); data["humanReviewed"] = "false"; automatic["data"] = data;
        QVERIFY_EXCEPTION_THROWN(store.saveRecord(automatic, "Persona", "Marca inválida"), std::exception);
        data["humanReviewed"] = true; automatic["data"] = data;
        const auto id = store.saveRecord(automatic, "Persona", "Revisión humana explícita");
        QCOMPARE(store.record(id).value("validatedBy").toString(), QString("Persona"));
        QVERIFY(store.record(id).value("data").toMap().contains("proposal"));
        auto invalid = pit("08"); invalid["data"] = "dato mal formado";
        QVERIFY_EXCEPTION_THROWN(store.saveRecord(invalid, "Pruebas", "Dato inválido"), std::exception);
    }
    void attachmentsBackupRestoreAndHashValidation() {
        QTemporaryDir temporary; const auto source = temporary.filePath("source.txt"); writeFile(source, "SINTETICO\n");
        const auto projectPath = temporary.filePath("project"), backup = temporary.filePath("backup"), restored = temporary.filePath("restored"); QString mediumId;
        {
            ProjectStore store(projectPath, true, "Prueba", "Pruebas"); const auto id = store.saveRecord(pit(), "Pruebas", "Alta");
            mediumId = store.attachFile(id, source, true, "Pruebas"); QCOMPARE(store.mediaLinks().size(), 1);
            QVERIFY(store.mediaLinks().first().toMap().value("exists").toBool()); store.backup(backup);
            QVERIFY_EXCEPTION_THROWN(store.backup(backup), std::exception);
            QVERIFY_EXCEPTION_THROWN(store.backup(QDir(projectPath).filePath("backup")), std::exception);
        }
        QFile::remove(source); ProjectStore::restore(backup, restored);
        ProjectStore opened(restored); const auto link = opened.mediaLinks().first().toMap(); QVERIFY(link.value("exists").toBool()); QCOMPARE(link.value("id").toString(), mediumId);
        QFile file(link.value("resolvedPath").toString()); QVERIFY(file.open(QIODevice::ReadOnly)); QCOMPARE(file.readAll(), QByteArray("SINTETICO\n"));
        QVERIFY_EXCEPTION_THROWN(ProjectStore::restore(backup, restored), std::exception);
        writeFile(QDir(backup).filePath("project.sqlite"), "alterado");
        QVERIFY_EXCEPTION_THROWN(ProjectStore::restore(backup, temporary.filePath("invalid")), std::exception);
        QVERIFY(!QFileInfo::exists(temporary.filePath("invalid")));
    }
    void externalLinksRelocationAndSummaryEvidence() {
        QTemporaryDir temporary; const auto source = temporary.filePath("external.txt"), moved = temporary.filePath("moved.txt"); writeFile(source, "ORIGINAL");
        ProjectStore store(temporary.filePath("project"), true, "Prueba", "Pruebas"); auto p = pit(); p["workState"] = "executed";
        const auto id = store.saveRecord(p, "Pruebas", "Alta"); const auto medium = store.attachFile(id, source, false, "Pruebas");
        QVERIFY(QFile::rename(source, moved)); QVERIFY(!store.mediaLinks().first().toMap().value("exists").toBool());
        store.relocateMedia(medium, moved, "Persona"); QVERIFY(store.mediaLinks().first().toMap().value("exists").toBool());
        const auto summary = store.summary(); QCOMPARE(summary.value("executed").toInt(), 1);
        QCOMPARE(summary.value("records").toMap().value("executed").toList().first().toMap().value("id").toString(), id);
    }
    void backupRefusesLiveTaskServiceLock() {
        QTemporaryDir temporary; const auto path = temporary.filePath("project"); ProjectStore store(path, true, "Prueba", "Pruebas");
        QLockFile taskLock(QDir(path).filePath("tasks.lock")); QVERIFY(taskLock.tryLock());
        QVERIFY_EXCEPTION_THROWN(store.backup(temporary.filePath("backup")), std::exception);
        QVERIFY(!QFileInfo::exists(temporary.filePath("backup")));
        taskLock.unlock(); store.backup(temporary.filePath("backup"));
        QVERIFY(QFileInfo::exists(QDir(temporary.filePath("backup")).filePath("backup-manifest.json")));
    }
    void exclusiveOpenAndProjectMetadataRevision() {
        QTemporaryDir temporary; const auto path = temporary.filePath("project"); ProjectStore store(path, true, "Prueba", "Pruebas");
        QVERIFY_EXCEPTION_THROWN(ProjectStore second(path), std::exception);
        auto project = store.project(); project["timeZone"] = "Etc/UTC"; project["demo"] = true;
        store.updateProject(project, "Persona", "Preferencias sintéticas"); QVERIFY(store.project().value("demo").toBool());
        QCOMPARE(store.project().value("timeZone").toString(), QString("Etc/UTC"));
        QVERIFY_EXCEPTION_THROWN(store.updateProject(project, "Persona", "Versión obsoleta"), std::exception);
    }
};
QTEST_GUILESS_MAIN(ProjectStoreTests)
#include "project_store_tests.moc"
