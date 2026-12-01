#include "core/archaeology/ProjectStore.h"
#include <QFile>
#include <QFileInfo>
#include <QDirIterator>
#include <QTemporaryDir>
#include <QtTest>
#include <stdexcept>

using workbench::archaeology::ProjectStore;

namespace {
QVariantMap entry(const QString &kind, const QString &code, const QString &parent = {})
{
    return {{"kind", kind}, {"originalId", code}, {"parentId", parent},
            {"title", QString("Registro sintético %1").arg(code)},
            {"workState", "planned"}, {"reviewState", "pending"},
            {"data", QVariantMap{}}};
}

void writeBytes(const QString &path, const QByteArray &content)
{
    QFile file(path);
    if (!file.open(QIODevice::WriteOnly) || file.write(content) != content.size())
        throw std::runtime_error("No se pudo crear el archivo sintético de aceptación.");
}
}

// Estos escenarios comprueban invariantes de usuario desde la API pública.
class ArchaeologyAcceptanceTests : public QObject {
    Q_OBJECT
private slots:
    void fieldChainSurvivesReopen();
    void referencesCannotCrossProjects();
    void staleRevisionCannotOverwriteCorrection();
    void automaticProposalRequiresHumanReview();
    void backupRestoresManagedEvidence();
    void alteredBackupCannotBeRestored();
};

void ArchaeologyAcceptanceTests::fieldChainSurvivesReopen()
{
    QTemporaryDir temporary;
    QVERIFY(temporary.isValid());
    const auto folder = temporary.filePath("proyecto");
    QString pitId, contextId, materialId, observationId, sampleId;
    {
        ProjectStore store(folder, true, "ACEPTACIÓN SINTÉTICA", "Responsable de prueba");
        QCOMPARE(store.project().value("timeZone").toString(), QString("America/Costa_Rica"));
        auto pit = entry("pit", "0007");
        pit["data"] = QVariantMap{{"latitude", 9.95}, {"longitude", -84.1},
                                  {"sourceCrs", "EPSG:4326"}, {"height", QVariant()}};
        pitId = store.saveRecord(pit, "Excavador sintético", "Registro original");
        auto context = entry("context", "00", pitId);
        context["data"] = QVariantMap{{"depthTop", 0}, {"depthBottom", 20}, {"depthUnit", "cm"}};
        contextId = store.saveRecord(context, "Excavador sintético", "Registro original");
        auto material = entry("material", "0000", contextId);
        material["data"] = QVariantMap{{"quantity", 0}, {"weight", QVariant()},
                                       {"uncertainty", "Clasificación pendiente"}};
        material["reviewState"] = "flagged";
        materialId = store.saveRecord(material, "Laboratorio sintético", "Conteo provisional");
        observationId = store.saveRecord(entry("observation", "O-01", contextId),
                                          "Excavador sintético", "Observación de campo");
        sampleId = store.saveRecord(entry("sample", "M-01", contextId),
                                     "Excavador sintético", "Muestra de campo");
    }
    ProjectStore reopened(folder);
    QCOMPARE(reopened.record(pitId).value("originalId").toString(), QString("0007"));
    QCOMPARE(reopened.record(contextId).value("originalId").toString(), QString("00"));
    QCOMPARE(reopened.record(contextId).value("parentId").toString(), pitId);
    const auto material = reopened.record(materialId);
    QCOMPARE(material.value("originalId").toString(), QString("0000"));
    QCOMPARE(material.value("parentId").toString(), contextId);
    const auto data = material.value("data").toMap();
    QVERIFY(data.contains("quantity"));
    QCOMPARE(data.value("quantity").toInt(), 0);
    QVERIFY(data.value("weight").isNull());
    QVERIFY(!data.contains("missingMeasurement"));
    QCOMPARE(material.value("reviewState").toString(), QString("flagged"));
    QCOMPARE(reopened.record(observationId).value("kind").toString(), QString("observation"));
    QCOMPARE(reopened.record(sampleId).value("kind").toString(), QString("sample"));
    QVERIFY(!reopened.history(materialId).isEmpty());
}

void ArchaeologyAcceptanceTests::referencesCannotCrossProjects()
{
    QTemporaryDir temporary;
    QVERIFY(temporary.isValid());
    ProjectStore first(temporary.filePath("primero"), true, "Primero", "Responsable");
    ProjectStore second(temporary.filePath("segundo"), true, "Segundo", "Responsable");
    const auto foreignId = first.saveRecord(entry("pit", "0001"), "Responsable", "Original");
    QVERIFY_EXCEPTION_THROWN(second.saveRecord(entry("context", "01", foreignId),
                                               "Responsable", "Relación inválida"), std::exception);
    auto medium = entry("medium", "foto-01");
    medium["links"] = QStringList{foreignId};
    QVERIFY_EXCEPTION_THROWN(second.saveRecord(medium, "Responsable", "Enlace inválido"), std::exception);
    QVERIFY(second.records().isEmpty());
}

void ArchaeologyAcceptanceTests::staleRevisionCannotOverwriteCorrection()
{
    QTemporaryDir temporary;
    QVERIFY(temporary.isValid());
    ProjectStore store(temporary.filePath("proyecto"), true, "Revisiones", "Responsable");
    const auto id = store.saveRecord(entry("pit", "0002"), "Responsable", "Original");
    auto firstView = store.record(id);
    auto staleView = firstView;
    firstView["title"] = "Corrección humana vigente";
    store.saveRecord(firstView, "Revisor", "Corrección cotejada con diario");
    staleView["title"] = "Edición anterior que no debe sobrescribir";
    QVERIFY_EXCEPTION_THROWN(store.saveRecord(staleView, "Otro revisor", "Vista obsoleta"), std::exception);
    QCOMPARE(store.record(id).value("title").toString(), QString("Corrección humana vigente"));
    QVERIFY(store.history(id).size() >= 2);
}

void ArchaeologyAcceptanceTests::backupRestoresManagedEvidence()
{
    QTemporaryDir temporary;
    QVERIFY(temporary.isValid());
    const auto source = temporary.filePath("evidencia-original.txt");
    const QByteArray evidence("Evidencia de prueba exclusivamente sintética.\n");
    writeBytes(source, evidence);
    const auto backup = temporary.filePath("respaldo");
    const auto destination = temporary.filePath("restaurado");
    QString pitId, mediumId;
    {
        ProjectStore store(temporary.filePath("proyecto"), true, "Respaldo", "Responsable");
        pitId = store.saveRecord(entry("pit", "0003"), "Responsable", "Original");
        mediumId = store.attachFile(pitId, source, true, "Responsable");
        store.backup(backup);
    }
    QVERIFY(QFile::remove(source));
    ProjectStore::restore(backup, destination);
    ProjectStore restored(destination);
    QCOMPARE(restored.record(pitId).value("originalId").toString(), QString("0003"));
    QCOMPARE(restored.record(mediumId).value("parentId").toString(), pitId);
    QVERIFY(!restored.mediaLinks().isEmpty());
    // El servicio puede organizar adjuntos en subdirectorios, por eso se recorre el árbol.
    QDirIterator files(destination + "/attachments", QDir::Files, QDirIterator::Subdirectories);
    bool foundEvidence = false;
    while (files.hasNext()) {
        QFile file(files.next());
        if (file.open(QIODevice::ReadOnly) && file.readAll() == evidence) foundEvidence = true;
    }
    QVERIFY(foundEvidence);
}

void ArchaeologyAcceptanceTests::automaticProposalRequiresHumanReview()
{
    QTemporaryDir temporary;
    QVERIFY(temporary.isValid());
    ProjectStore store(temporary.filePath("proyecto"), true, "Propuestas", "Responsable");
    const auto source = temporary.filePath("original.txt");
    writeBytes(source, "Documento sintético para revisar.\n");
    const auto mediumId = store.attachFile({}, source, true, "Responsable");
    auto transcript = entry("transcript", "T-01", mediumId);
    transcript["data"] = QVariantMap{{"mediumId", mediumId}, {"origin", "automatic"},
                                      {"source", "Motor sintético de prueba"},
                                      {"proposal", "Sugerencia sin cotejar"},
                                      {"text", "Sugerencia sin cotejar"}};
    transcript["reviewState"] = "validated";
    QVERIFY_EXCEPTION_THROWN(store.saveRecord(transcript, "Responsable", "Propuesta automática"), std::exception);
    transcript["reviewState"] = "pending";
    const auto id = store.saveRecord(transcript, "Responsable", "Propuesta pendiente");
    auto reviewed = store.record(id);
    auto data = reviewed.value("data").toMap();
    data["humanReviewed"] = true;
    data["text"] = "Texto corregido después de consultar el original";
    reviewed["data"] = data;
    reviewed["reviewState"] = "validated";
    store.saveRecord(reviewed, "Revisor humano", "Cotejo de la propuesta con el original");
    const auto validated = store.record(id);
    QCOMPARE(validated.value("data").toMap().value("proposal").toString(), QString("Sugerencia sin cotejar"));
    QCOMPARE(validated.value("reviewState").toString(), QString("validated"));
    QVERIFY(store.history(id).size() >= 2);
}

void ArchaeologyAcceptanceTests::alteredBackupCannotBeRestored()
{
    QTemporaryDir temporary;
    QVERIFY(temporary.isValid());
    const auto backup = temporary.filePath("respaldo");
    {
        ProjectStore store(temporary.filePath("proyecto"), true, "Integridad", "Responsable");
        store.saveRecord(entry("pit", "0004"), "Responsable", "Original");
        store.backup(backup);
    }
    QFile database(backup + "/project.sqlite");
    QVERIFY(database.open(QIODevice::Append));
    QVERIFY(database.write("alteración sintética") > 0);
    database.close();
    const auto destination = temporary.filePath("no-restaurar");
    QVERIFY_EXCEPTION_THROWN(ProjectStore::restore(backup, destination), std::exception);
    QVERIFY(!QFileInfo::exists(destination + "/project.sqlite"));
}

QTEST_GUILESS_MAIN(ArchaeologyAcceptanceTests)
#include "archaeology_acceptance_tests.moc"
