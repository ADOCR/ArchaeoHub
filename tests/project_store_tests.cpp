#include <QtTest>
#include <QTemporaryDir>
#include <QFile>
#include <QDir>
#include <QLockFile>
#include <QSqlDatabase>
#include <QSqlError>
#include <QSqlQuery>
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
    void importIsOneTransactionWithPerRowRollback() {
        QTemporaryDir temporary; ProjectStore store(temporary.filePath("project"), true, "Prueba", "Pruebas");
        const auto pitId = store.saveRecord(pit(), "Pruebas", "Alta");
        const QVariantList rows{
            QVariantMap{{"originalId", "001"}, {"parentId", pitId}},
            QVariantMap{{"originalId", "002"}, {"parentId", pitId}, {"data", QVariantMap{{"depthTop", 10}, {"depthBottom", 5}, {"depthUnit", "cm"}}}},
            QVariantMap{{"originalId", "003"}, {"parentId", pitId}}};
        const auto historyBefore = store.history().size();
        const auto result = store.importRows("context", rows, "reject", "Pruebas");
        QCOMPARE(result.value("acceptedCount").toInt(), 2); QCOMPARE(result.value("rejectedCount").toInt(), 1);
        QCOMPARE(result.value("rejected").toList().first().toMap().value("row").toInt(), 2);
        // La fila rechazada no deja registro ni historial; las aceptadas sí.
        QCOMPARE(store.records("context").size(), 2); QCOMPARE(store.history().size(), historyBefore + 2);
        // La base vuelve a modo normal: un guardado posterior se confirma por sí mismo.
        store.saveRecord(pit("0008"), "Pruebas", "Después de importar");
        QCOMPARE(store.records("pit").size(), 2);
    }
    void engineRollbackDuringImportRefusesFurtherWritesUntilReopened() {
        // Simula lo que SQLite hace por su cuenta ante disco lleno, un error de E/S
        // o falta de memoria: revertir toda la transacción, no sólo el SAVEPOINT
        // activo. Un disparador con RAISE(ROLLBACK,...) reproduce ese mecanismo
        // exacto de forma determinista, sin depender del sistema de archivos.
        QTemporaryDir temporary; const auto path = temporary.filePath("project"); QString pitId;
        {
            ProjectStore store(path, true, "Prueba", "Pruebas");
            pitId = store.saveRecord(pit(), "Pruebas", "Alta");
        }
        {
            auto db = QSqlDatabase::addDatabase("QSQLITE", "force-rollback");
            db.setDatabaseName(QDir(path).filePath("project.sqlite")); QVERIFY(db.open());
            QSqlQuery q(db);
            QVERIFY2(q.exec("CREATE TRIGGER force_engine_rollback AFTER INSERT ON records "
                             "WHEN NEW.original_id='FUERZA-ROLLBACK' BEGIN SELECT RAISE(ROLLBACK,'Forzado por prueba sintética'); END"),
                      qPrintable(q.lastError().text()));
            q.finish(); db.close();
        }
        QSqlDatabase::removeDatabase("force-rollback");
        {
            ProjectStore store(path);
            const QVariantList rows{
                QVariantMap{{"originalId", "A01"}, {"parentId", pitId}},
                QVariantMap{{"originalId", "FUERZA-ROLLBACK"}, {"parentId", pitId}},
                QVariantMap{{"originalId", "A02"}, {"parentId", pitId}}};
            QVERIFY_EXCEPTION_THROWN(store.importRows("context", rows, "reject", "Pruebas"), std::exception);
            // Ni la fila guardada antes de la pérdida queda: el motor revirtió todo.
            QCOMPARE(store.records("context").size(), 0);
            // La instancia no vuelve a escribir sola: exige reabrir el proyecto.
            QVERIFY_EXCEPTION_THROWN(store.saveRecord(pit("0008"), "Pruebas", "Tras la pérdida"), std::exception);
            QVERIFY_EXCEPTION_THROWN(store.updateProject(store.project(), "Pruebas", "Tras la pérdida"), std::exception);
        }
        // Una instancia nueva sobre el mismo directorio vuelve a funcionar con normalidad.
        ProjectStore reopened(path);
        reopened.saveRecord(pit("0009"), "Pruebas", "Tras reabrir");
        QCOMPARE(reopened.records("pit").size(), 2);
    }
    void pagedRecordsFilterInSql() {
        QTemporaryDir temporary; ProjectStore store(temporary.filePath("project"), true, "Prueba", "Pruebas");
        auto located = pit("0001"); located["data"] = QVariantMap{{"longitude", -84.1}, {"latitude", 9.9}, {"sourceCrs", "EPSG:4326"}};
        const auto pitId = store.saveRecord(located, "Pruebas", "Alta");
        auto textual = pit("0002"); textual["title"] = "Pozo 100%_sur"; store.saveRecord(textual, "Pruebas", "Alta");
        QVariantList rows;
        for (int i = 0; i < 25; ++i) rows << QVariantMap{{"originalId", QString("C-%1").arg(i, 3, 10, QChar('0'))}, {"parentId", pitId},
                                                        {"title", i % 5 ? "Relleno" : "Piso"}, {"workState", i < 10 ? "executed" : "planned"}};
        QCOMPARE(store.importRows("context", rows, "reject", "Pruebas").value("acceptedCount").toInt(), 25);
        store.saveRecord({{"kind", "medium"}, {"originalId", "M-1"}, {"parentId", pitId}, {"title", "Foto"}, {"data", QVariantMap{{"path", "attachments/x/foto.jpg"}, {"managed", true}}}}, "Pruebas", "Alta");

        auto page = store.recordPage({{"kind", "context"}}, 0, 10);
        QCOMPARE(page.value("total").toInt(), 25); QCOMPARE(page.value("rows").toList().size(), 10);
        QCOMPARE(page.value("rows").toList().first().toMap().value("originalId").toString(), QString("C-000"));
        page = store.recordPage({{"kind", "context"}}, 20, 10);
        QCOMPARE(page.value("rows").toList().size(), 5);
        QCOMPARE(page.value("rows").toList().last().toMap().value("originalId").toString(), QString("C-024"));
        QCOMPARE(store.recordPage({{"kind", "context"}, {"workState", "executed"}}, 0, 100).value("total").toInt(), 10);
        QCOMPARE(store.recordPage({{"search", "piso"}}, 0, 100).value("total").toInt(), 5);
        QCOMPARE(store.recordPage({{"search", "c-01"}}, 0, 100).value("total").toInt(), 10);
        // Los comodines de LIKE se buscan como texto literal.
        QCOMPARE(store.recordPage({{"search", "100%_"}}, 0, 100).value("total").toInt(), 1);
        QCOMPARE(store.recordPage({{"search", "%"}}, 0, 100).value("total").toInt(), 1);
        QCOMPARE(store.recordPage({{"parentId", pitId}, {"kind", "medium"}}, 0, 100).value("total").toInt(), 1);
        QCOMPARE(store.recordPage({{"kinds", QStringList{"pit", "medium"}}}, 0, 100).value("total").toInt(), 3);
        QCOMPARE(store.recordPage({{"kinds", QStringList{"pit"}}, {"excludeId", pitId}}, 0, 100).value("total").toInt(), 1);
        QVERIFY_EXCEPTION_THROWN(store.recordPage({}, -1, 10), std::exception);
        QVERIFY_EXCEPTION_THROWN(store.recordPage({}, 0, 0), std::exception);

        const auto counts = store.recordCounts();
        QCOMPARE(counts.value("total").toInt(), 28);
        QCOMPARE(counts.value("workState").toMap().value("executed").toInt(), 10);
        QCOMPARE(counts.value("workState").toMap().value("planned").toInt(), 18);
        QCOMPARE(counts.value("kind").toMap().value("context").toInt(), 25);
        QCOMPARE(counts.value("reviewState").toMap().value("pending").toInt(), 28);

        const auto references = store.recordReferences({"pit", "medium"});
        QCOMPARE(references.size(), 3);
        QVariantMap medium;
        for (const auto &entry : references) if (entry.toMap().value("kind") == "medium") medium = entry.toMap();
        QCOMPARE(medium.value("originalId").toString(), QString("M-1"));
        QCOMPARE(medium.value("data").toMap().value("path").toString(), QString("attachments/x/foto.jpg"));
        QVERIFY(medium.value("data").toMap().value("managed").toBool());
        QVERIFY(store.recordReferences({}).isEmpty());

        const auto points = store.mapPoints();
        QCOMPARE(points.size(), 1);
        QCOMPARE(points.first().toMap().value("name").toString(), QString("0001"));
        QCOMPARE(points.first().toMap().value("latitude").toDouble(), 9.9);
    }
    void summaryGroupsByWorkAndReview() {
        QTemporaryDir temporary; ProjectStore store(temporary.filePath("project"), true, "Prueba", "Pruebas");
        auto verified = pit("01"); verified["workState"] = "verified"; store.saveRecord(verified, "Pruebas", "Alta");
        store.saveRecord(pit("02"), "Pruebas", "Alta");
        const auto summary = store.summary();
        QCOMPARE(summary.value("total").toInt(), 2); QCOMPARE(summary.value("verified").toInt(), 1);
        QCOMPARE(summary.value("planned").toInt(), 1); QCOMPARE(summary.value("pending").toInt(), 2);
        QCOMPARE(summary.value("validated").toInt(), 0);
        QCOMPARE(summary.value("records").toMap().value("pending").toList().size(), 2);
    }
    void migratesVersionOneWithVerifiedCopy() {
        QTemporaryDir temporary; const auto path = temporary.filePath("project"); QString pitId;
        {
            ProjectStore store(path, true, "Prueba", "Pruebas");
            QCOMPARE(store.project().value("schemaVersion").toInt(), ProjectSchemaVersion);
            pitId = store.saveRecord(pit(), "Pruebas", "Alta");
        }
        {
            // Se reconstruye una base 1 tal como la creaba ArchaeoHub 0.7.1.
            auto db = QSqlDatabase::addDatabase("QSQLITE", "downgrade"); db.setDatabaseName(QDir(path).filePath("project.sqlite")); QVERIFY(db.open());
            QSqlQuery q(db);
            for (const auto &statement : {"DROP INDEX history_record", "DROP INDEX records_parent", "DROP INDEX record_links_target", "PRAGMA user_version=1"}) QVERIFY2(q.exec(statement), qPrintable(q.lastError().text()));
            q.finish(); db.close();
        }
        QSqlDatabase::removeDatabase("downgrade");
        {
            ProjectStore migrated(path);
            QCOMPARE(migrated.record(pitId).value("originalId").toString(), QString("0007"));
            QCOMPARE(migrated.project().value("schemaVersion").toInt(), ProjectSchemaVersion);
            const auto history = migrated.history(migrated.project().value("id").toString());
            QCOMPARE(history.last().toMap().value("actor").toString(), QString("ArchaeoHub"));
            QVERIFY(history.last().toMap().value("reason").toString().contains("Migración del esquema 1 a 2"));
            const auto copies = QDir(QDir(path).filePath("migrations")).entryList({"project-v1-*.sqlite"}, QDir::Files);
            QCOMPARE(copies.size(), 1);
            QVERIFY(migrated.history(pitId).size() == 1);
        }
        {
            // La copia previa conserva el esquema 1 y sus datos.
            const auto copy = QDir(QDir(path).filePath("migrations")).entryInfoList({"*.sqlite"}).first().absoluteFilePath();
            auto db = QSqlDatabase::addDatabase("QSQLITE", "copy"); db.setDatabaseName(copy); QVERIFY(db.open());
            QSqlQuery q(db); QVERIFY(q.exec("PRAGMA user_version")); QVERIFY(q.next()); QCOMPARE(q.value(0).toInt(), 1);
            QVERIFY(q.exec("SELECT COUNT(*) FROM records")); QVERIFY(q.next()); QCOMPARE(q.value(0).toInt(), 1);
            q.finish(); db.close();
        }
        QSqlDatabase::removeDatabase("copy");
        // Reabrir no repite la migración.
        { ProjectStore again(path); }
        QCOMPARE(QDir(QDir(path).filePath("migrations")).entryList(QDir::Files).size(), 1);
    }
    void refusesNewerSchemaWithoutChanges() {
        QTemporaryDir temporary; const auto path = temporary.filePath("project");
        { ProjectStore store(path, true, "Prueba", "Pruebas"); }
        {
            auto db = QSqlDatabase::addDatabase("QSQLITE", "future"); db.setDatabaseName(QDir(path).filePath("project.sqlite")); QVERIFY(db.open());
            QSqlQuery q(db); QVERIFY(q.exec(QString("PRAGMA user_version=%1").arg(ProjectSchemaVersion + 1))); q.finish(); db.close();
        }
        QSqlDatabase::removeDatabase("future");
        QVERIFY_EXCEPTION_THROWN(ProjectStore store(path), std::exception);
        QVERIFY(!QFileInfo::exists(QDir(path).filePath("migrations")));
    }
};
QTEST_GUILESS_MAIN(ProjectStoreTests)
#include "project_store_tests.moc"
