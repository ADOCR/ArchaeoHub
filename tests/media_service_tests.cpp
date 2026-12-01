#include <QtTest>
#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QTemporaryDir>
#include <cstdio>
#include <stdexcept>
#include "core/archaeology/ProjectStore.h"
#include "modules/archaeology/MediaService.h"

using namespace workbench::archaeology;
namespace {
QString makeFile(const QString &directory, const QString &name, const QByteArray &contents = "original sintético") {
    const auto path = QDir(directory).filePath(name);
    QFile file(path);
    if (!file.open(QIODevice::WriteOnly) || file.write(contents) != contents.size())
        throw std::runtime_error("No se pudo crear la entrada sintética.");
    return path;
}
QVariantMap fragment(const QString &mediumId, const QString &originalId = "fragment-001") {
    return {{"kind", "transcript"}, {"originalId", originalId}, {"title", "Fragmento sintético"},
            {"data", QVariantMap{{"mediumId", mediumId}, {"text", "Pozo 0007, nivel 1."}, {"page", 1}}}};
}
}

class MediaServiceContracts final : public QObject {
    Q_OBJECT
private slots:
    void manualReviewRetainsOriginalAndHistory() {
        QTemporaryDir source, project;
        QVERIFY(source.isValid() && project.isValid());
        const auto sourcePath = makeFile(source.path(), "diario.txt");
        ProjectStore store(project.path(), true, "SYNTHETIC medios", "QA");
        const auto medium = store.attachFile({}, sourcePath, true, "QA");
        MediaService service(store);
        auto input = fragment(medium);
        const auto id = service.saveTranscript(input, "Revisor QA", "Transcripción manual");
        auto saved = store.record(id);
        QCOMPARE(saved.value("data").toMap().value("page").toInt(), 1);
        QCOMPARE(saved.value("data").toMap().value("mediumId").toString(), medium);
        QCOMPARE(saved.value("parentId").toString(), medium);
        QCOMPARE(saved.value("reviewState").toString(), QString("pending"));
        auto data = saved.value("data").toMap();
        data.insert("text", "Pozo 0007, nivel 2; lectura corregida.");
        saved.insert("data", data);
        QCOMPARE(service.saveTranscript(saved, "Revisor QA", "Se contrastó la página original"), id);
        QCOMPARE(store.record(id).value("data").toMap().value("text").toString(), data.value("text").toString());
        QVERIFY(store.history(id).size() >= 2);
        QFile original(sourcePath);
        QVERIFY(original.open(QIODevice::ReadOnly));
        QCOMPARE(original.readAll(), QByteArray("original sintético"));
    }

    void invalidAnchorsAndForeignMediaAreRejected() {
        QTemporaryDir source, project;
        ProjectStore store(project.path(), true, "SYNTHETIC anclas", "QA");
        const auto medium = store.attachFile({}, makeFile(source.path(), "imagen.txt"), false, "QA");
        MediaService service(store);
        const QVariantList invalid{
            QVariantMap{{"page", 0}}, QVariantMap{{"page", 1.5}}, QVariantMap{{"page", true}},
            QVariantMap{{"startSeconds", 0}}, QVariantMap{{"endSeconds", 4}},
            QVariantMap{{"startSeconds", -1}, {"endSeconds", 4}},
            QVariantMap{{"startSeconds", 4}, {"endSeconds", 4}},
            QVariantMap{{"startSeconds", "NaN"}, {"endSeconds", 8}}};
        for (const auto &invalidData : invalid) {
            auto item = fragment(medium);
            auto data = item.value("data").toMap();
            const auto changes = invalidData.toMap();
            for (auto it = changes.cbegin(); it != changes.cend(); ++it) data.insert(it.key(), it.value());
            item.insert("data", data);
            QVERIFY_EXCEPTION_THROWN(service.saveTranscript(item, "QA", "Ancla inválida"), std::runtime_error);
        }
        QVERIFY_EXCEPTION_THROWN(service.saveTranscript(fragment("missing-medium"), "QA", "No existe"), std::runtime_error);
        auto valid = fragment(medium);
        auto data = valid.value("data").toMap();
        data.insert("startSeconds", 0);
        data.insert("endSeconds", 1.25);
        valid.insert("data", data);
        QVERIFY(!service.saveTranscript(valid, "QA", "Intervalo válido").isEmpty());
    }

    void automaticProposalNeedsExplicitHumanReview() {
        QTemporaryDir source, project;
        ProjectStore store(project.path(), true, "SYNTHETIC propuesta", "QA");
        const auto medium = store.attachFile({}, makeFile(source.path(), "audio.txt"), false, "QA");
        MediaService service(store);
        auto item = fragment(medium);
        auto data = item.value("data").toMap();
        data.insert("origin", "automatic");
        data.insert("source", "Motor sintético de prueba; sin inferencia real");
        item.insert("data", data);
        const auto id = service.saveTranscript(item, "QA", "Propuesta sin validar");
        item = store.record(id);
        QCOMPARE(item.value("reviewState").toString(), QString("flagged"));
        data = item.value("data").toMap();
        const auto proposal = data.value("proposal");
        item.insert("reviewState", "validated");
        QVERIFY_EXCEPTION_THROWN(service.saveTranscript(item, "QA", "Falta revisión humana"), std::runtime_error);
        data.insert("humanReviewed", true);
        data.insert("text", "Pozo 0007; lectura humana contrastada.");
        data.insert("uncertainty", QString());
        item.insert("data", data);
        service.saveTranscript(item, "Revisora QA", "Texto cotejado con el original");
        item = store.record(id);
        QCOMPARE(item.value("reviewState").toString(), QString("validated"));
        QCOMPARE(item.value("data").toMap().value("proposal"), proposal);
        QCOMPARE(item.value("data").toMap().value("reviewedBy").toString(), QString("Revisora QA"));
        data = item.value("data").toMap();
        data.insert("proposal", "Propuesta alterada");
        item.insert("data", data);
        QVERIFY_EXCEPTION_THROWN(service.saveTranscript(item, "QA", "No sustituir propuesta"), std::runtime_error);
    }

    void illegiblePassageIsExplicit() {
        QTemporaryDir source, project;
        ProjectStore store(project.path(), true, "SYNTHETIC ilegible", "QA");
        const auto medium = store.attachFile({}, makeFile(source.path(), "pagina.txt"), false, "QA");
        MediaService service(store);
        auto item = fragment(medium);
        auto data = item.value("data").toMap();
        data.insert("text", QString());
        data.insert("illegible", true);
        data.insert("uncertainty", "Mancha sobre la identificación del contexto.");
        item.insert("data", data);
        const auto id = service.saveTranscript(item, "QA", "Se marcó el pasaje ilegible");
        QCOMPARE(store.record(id).value("reviewState").toString(), QString("flagged"));
        QVERIFY(store.record(id).value("data").toMap().value("illegible").toBool());
    }

    void capturesManageStagesWithoutExecutingThem() {
        QTemporaryDir source, project;
        ProjectStore store(project.path(), true, "SYNTHETIC captura", "QA");
        const auto medium = store.attachFile({}, makeFile(source.path(), "captura.txt"), false, "QA");
        MediaService service(store);
        QVariantMap data{{"method", "photogrammetry"}, {"scaleValue", 14}, {"scaleUnit", "cm"},
                         {"software", "Herramienta externa sin ejecutar"}, {"parameters", QVariantMap{{"quality", "high"}}},
                         {"inputs", QStringList{medium}},
                         {"stages", QVariantList{QVariantMap{{"name", "Alineación"}, {"state", "queued"}}}}};
        QVariantMap item{{"kind", "capture"}, {"originalId", "set-0001"}, {"title", "Captura sintética"},
                         {"workState", "executed"}, {"data", data}};
        const auto id = service.saveCapture(item, "QA", "Registrar conjunto y parámetros");
        item = store.record(id);
        QCOMPARE(item.value("data").toMap().value("stages").toList().first().toMap().value("state").toString(), QString("queued"));
        item.insert("workState", "verified");
        QVERIFY_EXCEPTION_THROWN(service.saveCapture(item, "QA", "Falta control de calidad"), std::runtime_error);
        data = item.value("data").toMap();
        data.insert("qualityChecks", QVariantMap{{"scaleErrorMm", 0.2}, {"reviewedBy", "QA"}});
        item.insert("data", data);
        service.saveCapture(item, "QA", "Control de escala revisado");
        item = store.record(id);
        data = item.value("data").toMap();
        data.insert("scaleValue", 0);
        item.insert("data", data);
        QVERIFY_EXCEPTION_THROWN(service.saveCapture(item, "QA", "Escala cero inválida"), std::runtime_error);
    }

    void fileInspectionChecksKnownDigest() {
        QTemporaryDir source, project;
        ProjectStore store(project.path(), true, "SYNTHETIC hash", "QA");
        MediaService service(store);
        const auto report = service.inspectFile(makeFile(source.path(), "abc.txt", "abc"));
        QCOMPARE(report.value("bytes").toLongLong(), qint64(3));
        QCOMPARE(report.value("sha256").toString(), QString("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"));
        QVERIFY_EXCEPTION_THROWN(service.inspectFile(QDir(source.path()).filePath("missing.txt")), std::runtime_error);
    }

    void externalExecutableReceivesLiteralArgumentsAndReportsFailure() {
        QTemporaryDir project;
        ProjectStore store(project.path(), true, "SYNTHETIC proceso", "QA");
        MediaService service(store);
        const QStringList literals{"espacio dentro", "\"comillas\"", "$(sin ejecutar)", "& no es shell", "áéíóú"};
        auto args = literals;
        args.prepend("--media-fixture-echo");
        const auto result = service.runLocalTool(QCoreApplication::applicationFilePath(), args, project.path());
        QCOMPARE(result.value("state").toString(), QString("completed"));
        QCOMPARE(QJsonDocument::fromJson(result.value("stdout").toString().toUtf8()).array(), QJsonArray::fromStringList(literals));
        QVERIFY(!result.contains("arguments"));
        const auto failed = service.runLocalTool(QCoreApplication::applicationFilePath(), {"--media-fixture-fail"}, project.path());
        QCOMPARE(failed.value("state").toString(), QString("failed"));
        QCOMPARE(failed.value("exitCode").toInt(), 17);
        QVERIFY(failed.value("stderr").toString().contains("Error sintético"));
        QVERIFY_EXCEPTION_THROWN(service.runLocalTool("tool.exe", {}, project.path()), std::runtime_error);
    }

    void externalOutputIsBounded() {
        QTemporaryDir project;
        ProjectStore store(project.path(), true, "SYNTHETIC salida", "QA");
        MediaService service(store);
        const auto result = service.runLocalTool(QCoreApplication::applicationFilePath(), {"--media-fixture-output"}, project.path());
        QCOMPARE(result.value("state").toString(), QString("completed"));
        QVERIFY(result.value("outputTruncated").toBool());
        QCOMPARE(result.value("stdout").toString().size(), qsizetype(1024 * 1024));
    }
};

int main(int argc, char **argv) {
    QCoreApplication app(argc, argv);
    const auto args = app.arguments();
    if (args.size() > 1 && args.at(1) == "--media-fixture-echo") {
        const auto bytes = QJsonDocument(QJsonArray::fromStringList(args.mid(2))).toJson(QJsonDocument::Compact);
        std::fwrite(bytes.constData(), 1, size_t(bytes.size()), stdout);
        return 0;
    }
    if (args.size() > 1 && args.at(1) == "--media-fixture-fail") {
        const QByteArray message = QString("Error sintético").toUtf8();
        std::fwrite(message.constData(), 1, size_t(message.size()), stderr);
        return 17;
    }
    if (args.size() > 1 && args.at(1) == "--media-fixture-output") {
        const QByteArray bytes(2 * 1024 * 1024, 'x');
        std::fwrite(bytes.constData(), 1, size_t(bytes.size()), stdout);
        return 0;
    }
    MediaServiceContracts tests;
    return QTest::qExec(&tests, argc, argv);
}

#include "media_service_tests.moc"
