#include <QtTest>
#include <QFile>
#include <QSqlDatabase>
#include <QSqlQuery>
#include <QTemporaryDir>
#include <QUuid>
#include <stdexcept>
#include "services/archaeology/TaskService.h"

using namespace workbench::archaeology;
class ArchaeologyTasks final : public QObject {
    Q_OBJECT
    static void writeFile(const QString &path, const QByteArray &data) {
        QFile file(path);
        if (!file.open(QIODevice::WriteOnly) || file.write(data) != data.size()) throw std::runtime_error("No se pudo preparar el archivo sintético.");
    }
    static QVariantMap state(const TaskService &service, const QString &id) {
        for (const auto &row : service.tasks()) if (row.toMap().value("id").toString() == id) return row.toMap();
        return {};
    }
private slots:
    void hashingAndIdempotentEnqueue() {
        QTemporaryDir dir; QVERIFY(dir.isValid()); const auto path = dir.filePath("entrada.txt"); writeFile(path, "abc");
        TaskService service(dir.path()); const QVariantList entries{QVariantMap{{"path", path}}};
        const auto id = service.enqueue("Hash sintético", entries, "hash", {{"responsible", "QA"}, {"priority", 3}, {"requestKey", "hash-test-001"}});
        QCOMPARE(service.enqueue("Hash sintético", entries, "hash", {{"responsible", "QA"}, {"priority", 3}, {"requestKey", "hash-test-001"}}), id);
        QCOMPARE(service.tasks().size(), 1); service.start(id);
        QTRY_COMPARE_WITH_TIMEOUT(state(service, id).value("state").toString(), QString("completed"), 15000);
        QCOMPARE(state(service, id).value("progress").toDouble(), 1.0);
        const auto item = service.items(id).first().toMap();
        QCOMPARE(item.value("result").toMap().value("sha256").toString(), QString("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"));
        QCOMPARE(item.value("result").toMap().value("bytes").toLongLong(), qint64(3));
        QVERIFY_EXCEPTION_THROWN(service.start(id), std::exception);
        writeFile(path, "cambiado"); const auto fresh = service.enqueue("Hash sintético", entries, "hash"); QVERIFY(fresh != id);
        service.start(fresh); QTRY_COMPARE_WITH_TIMEOUT(state(service, fresh).value("state").toString(), QString("completed"), 15000);
        QVERIFY(service.items(fresh).first().toMap().value("result").toMap().value("sha256") != item.value("result").toMap().value("sha256"));
    }
    void failedRetryKeepsCompletedResults() {
        QTemporaryDir dir; QVERIFY(dir.isValid()); const auto good = dir.filePath("correcto.txt"), missing = dir.filePath("pendiente.txt"); writeFile(good, "original");
        TaskService service(dir.path()); const auto id = service.enqueue("Lote mixto", {QVariantMap{{"path", good}}, QVariantMap{{"path", missing}}}, "hash");
        service.start(id); QTRY_COMPARE_WITH_TIMEOUT(state(service, id).value("state").toString(), QString("partial"), 15000);
        QCOMPARE(state(service, id).value("completed").toInt(), 1); QCOMPARE(state(service, id).value("failed").toInt(), 1);
        const auto completedBefore = service.items(id).first().toMap(); writeFile(missing, "recuperado");
        QVERIFY(QFile::remove(good)); service.retryFailed(id);
        QTRY_COMPARE_WITH_TIMEOUT(state(service, id).value("state").toString(), QString("completed"), 15000);
        QCOMPARE(service.items(id).first().toMap(), completedBefore);
    }
    void copyConflictsPreserveExistingFiles() {
        QTemporaryDir dir; QVERIFY(dir.isValid()); const auto source = dir.filePath("source.txt"), destination = dir.filePath("destination.txt");
        writeFile(source, "dato nuevo"); writeFile(destination, "dato conservado");
        TaskService service(dir.path()); const auto id = service.enqueue("Copia con conflicto", {QVariantMap{{"path", source}, {"destination", destination}}}, "copy");
        service.start(id); QTRY_COMPARE_WITH_TIMEOUT(state(service, id).value("state").toString(), QString("failed"), 15000);
        QFile existing(destination); QVERIFY(existing.open(QIODevice::ReadOnly)); QCOMPARE(existing.readAll(), QByteArray("dato conservado")); existing.close();
        QVERIFY(QFile::remove(destination)); service.retryFailed(id);
        QTRY_COMPARE_WITH_TIMEOUT(state(service, id).value("state").toString(), QString("completed"), 15000);
        QFile copied(destination); QVERIFY(copied.open(QIODevice::ReadOnly)); QCOMPARE(copied.readAll(), QByteArray("dato nuevo")); copied.close();
        const auto second = service.enqueue("Copia idempotente", {QVariantMap{{"path", source}, {"destination", destination}}}, "copy");
        service.start(second); QTRY_COMPARE_WITH_TIMEOUT(state(service, second).value("state").toString(), QString("completed"), 15000);
        QVERIFY(service.items(second).first().toMap().value("result").toMap().value("reused").toBool());
    }
    void cancellationPreservesPartialResultsAndRecovery() {
        QTemporaryDir dir; QVERIFY(dir.isValid()); QVariantList entries;
        const QByteArray data(256 * 1024, 'q');
        for (int i = 0; i < 64; ++i) { const auto path = dir.filePath(QString("entrada_%1.txt").arg(i)); writeFile(path, data); entries.append(QVariantMap{{"path", path}}); }
        TaskService service(dir.path()); const auto id = service.enqueue("Cancelar lote sintético", entries, "hash"); bool requested = false;
        const auto connection = connect(&service, &TaskService::changed, &service, [&] {
            const auto current = state(service, id);
            if (!requested && current.value("state").toString() == "running" && current.value("completed").toInt() > 0) { requested = true; service.cancel(id); }
        });
        service.start(id);
        QTRY_VERIFY_WITH_TIMEOUT(state(service, id).value("state").toString() != "running", 30000);
        disconnect(connection);
        const auto partial = state(service, id);
        if (partial.value("state").toString() == "completed") {
            QSKIP("El lote terminó antes de que el hilo de prueba pudiera cancelar. La variante de checkpoint comprueba la conservación sin depender de tiempos.");
        }
        QCOMPARE(partial.value("state").toString(), QString("cancelled"));
        QVERIFY(requested); QVERIFY(partial.value("completed").toInt() > 0); QVERIFY(partial.value("cancelled").toInt() > 0);
        QVERIFY(partial.value("progress").toDouble() < 1.0); QCOMPARE(partial.value("settledProgress").toDouble(), 1.0);
        const auto completed = service.items(id).first().toMap(); const auto completedPath = completed.value("path").toString(); QVERIFY(QFile::remove(completedPath));
        service.recover(id); QTRY_COMPARE_WITH_TIMEOUT(state(service, id).value("state").toString(), QString("completed"), 30000);
        QCOMPARE(service.items(id).first().toMap(), completed);
    }
    void checkpointRecoveryAndProjectLock_data() {
        QTest::addColumn<bool>("cancelQueued");
        QTest::newRow("interrupción") << false;
        QTest::newRow("cancelación de lote con checkpoint") << true;
    }
    void checkpointRecoveryAndProjectLock() {
        QFETCH(bool, cancelQueued);
        QTemporaryDir dir; QVERIFY(dir.isValid()); const auto first = dir.filePath("primero.txt"), second = dir.filePath("segundo.txt");
        writeFile(first, "primero"); writeFile(second, "segundo"); QString id;
        {
            TaskService service(dir.path()); id = service.enqueue("Interrupción sintética", {QVariantMap{{"path", first}}, QVariantMap{{"path", second}}}, "hash");
            QVERIFY_EXCEPTION_THROWN(TaskService duplicate(dir.path()), std::exception);
        }
        const auto connection = QUuid::createUuid().toString();
        {
            auto db = QSqlDatabase::addDatabase("QSQLITE", connection); db.setDatabaseName(dir.filePath("tasks.sqlite")); QVERIFY(db.open());
            QSqlQuery q(db);
            // Prepara un resultado guardado y una entrada que aún puede recuperarse.
            QVERIFY(q.exec("UPDATE items SET state='completed',result='{\"sha256\":\"checkpoint\"}' WHERE item_index=0"));
            if (!cancelQueued) {
                QVERIFY(q.exec("UPDATE jobs SET state='running'"));
                QVERIFY(q.exec("UPDATE items SET state='running' WHERE item_index=1"));
            }
            q.finish(); db.close();
        }
        QSqlDatabase::removeDatabase(connection); QVERIFY(QFile::remove(first));
        TaskService resumed(dir.path());
        const auto saved = resumed.items(id).first().toMap();
        if (cancelQueued) {
            resumed.cancel(id);
            QCOMPARE(state(resumed, id).value("state").toString(), QString("cancelled"));
            QCOMPARE(state(resumed, id).value("cancelled").toInt(), 1);
            QCOMPARE(state(resumed, id).value("progress").toDouble(), 0.5);
        } else {
            QVERIFY(state(resumed, id).value("recoveryRequired").toBool());
            QCOMPARE(state(resumed, id).value("state").toString(), QString("partial"));
        }
        resumed.recover(id); QTRY_COMPARE_WITH_TIMEOUT(state(resumed, id).value("state").toString(), QString("completed"), 15000);
        QCOMPARE(resumed.items(id).first().toMap(), saved);
        QCOMPARE(resumed.items(id).first().toMap().value("result").toMap().value("sha256").toString(), QString("checkpoint"));
    }
    void manualTasksAndDependencies() {
        QTemporaryDir dir; QVERIFY(dir.isValid()); TaskService service(dir.path());
        QVERIFY_EXCEPTION_THROWN(service.enqueue("Sin responsable", {QVariantMap{{"title", "Inspeccionar"}}}, "manual"), std::exception);
        const auto parent = service.enqueue("Revisar contexto", {QVariantMap{{"title", "Comparar diario"}}}, "manual", {{"responsible", "QA"}, {"dueDate", "2026-11-10"}});
        const auto dependent = service.enqueue("Validar informe", {QVariantMap{{"title", "Validación"}}}, "manual", {{"responsible", "QA"}, {"dependencies", QStringList{parent}}});
        QVERIFY_EXCEPTION_THROWN(service.start(dependent), std::exception);
        QVERIFY_EXCEPTION_THROWN(service.completeManual(dependent, true, "No debe saltar la dependencia"), std::exception); service.start(parent);
        QVERIFY_EXCEPTION_THROWN(service.completeManual(parent), std::exception);
        service.completeManual(parent, true, "Revisión humana con datos sintéticos"); QCOMPARE(state(service, parent).value("state").toString(), QString("completed"));
        service.start(dependent); service.completeManual(dependent, true, "Informe cotejado"); QCOMPARE(state(service, dependent).value("state").toString(), QString("completed"));
    }
};
QTEST_GUILESS_MAIN(ArchaeologyTasks)
#include "task_service_tests.moc"
