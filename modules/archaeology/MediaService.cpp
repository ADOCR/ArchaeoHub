#include "MediaService.h"
#include "core/archaeology/ProjectStore.h"
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDateTime>
#include <QDir>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QMimeDatabase>
#include <QProcess>
#include <QStringDecoder>
#include <QThread>
#include <cmath>
#include <stdexcept>
#ifdef Q_OS_WIN
#include <qt_windows.h>
#endif

namespace workbench::archaeology {
namespace {
[[noreturn]] void fail(const QString &message) {
    throw std::runtime_error(message.toUtf8().constData());
}

bool supplied(const QVariantMap &data, const QString &key) {
    return data.contains(key) && data.value(key).isValid() && !data.value(key).isNull()
        && !(data.value(key).metaType().id() == QMetaType::QString && data.value(key).toString().trimmed().isEmpty());
}

double number(const QVariantMap &data, const QString &key) {
    bool valid = false;
    const auto &value = data.value(key);
    if (value.metaType().id() == QMetaType::Bool) fail("El campo «" + key + "» requiere un número, no un valor lógico.");
    const auto result = value.toDouble(&valid);
    if (!valid || !std::isfinite(result)) fail("El campo «" + key + "» requiere un número finito.");
    return result;
}

QStringList strings(const QVariant &value) {
    if (!value.isValid() || value.isNull()) return {};
    if (value.metaType().id() == QMetaType::QStringList) return value.toStringList();
    if (value.metaType().id() != QMetaType::QVariantList) fail("Se esperaba una lista de identificadores.");
    QStringList result;
    for (const auto &item : value.toList()) {
        if (item.metaType().id() != QMetaType::QString || item.toString().isEmpty())
            fail("La lista contiene un identificador vacío o de tipo incorrecto.");
        result << item.toString();
    }
    return result;
}

QString utcNow() { return QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs); }

QVariantMap updatedRecord(ProjectStore &store, const QVariantMap &input, const QString &kind) {
    if (input.contains("kind") && input.value("kind").toString() != kind)
        fail("El tipo de registro no corresponde a esta operación.");
    QVariantMap result = input;
    const auto id = input.value("id").toString();
    if (!id.isEmpty()) {
        const auto previous = store.record(id);
        if (previous.isEmpty() || previous.value("kind").toString() != kind)
            fail("No se encontró el registro del tipo solicitado.");
        // La revisión del llamador se conserva: el almacén detecta formularios obsoletos.
        if (!input.contains("revision")) fail("La edición requiere la revisión del registro leído.");
        result = previous;
        for (auto it = input.cbegin(); it != input.cend(); ++it) result.insert(it.key(), it.value());
        auto data = previous.value("data").toMap();
        const auto changes = input.value("data").toMap();
        for (auto it = changes.cbegin(); it != changes.cend(); ++it) data.insert(it.key(), it.value());
        result.insert("data", data);
    }
    result.insert("kind", kind);
    if (!result.contains("workState")) result.insert("workState", "planned");
    if (!result.contains("reviewState")) result.insert("reviewState", "pending");
    return result;
}

void checkMedium(ProjectStore &store, const QString &id) {
    const auto medium = store.record(id);
    if (id.isEmpty() || medium.isEmpty() || medium.value("kind").toString() != "medium")
        fail("El medio original no existe en este proyecto. Adjunta el archivo antes de transcribirlo.");
}

void requireWorkerThread() {
    auto *app = QCoreApplication::instance();
    if (app && app->inherits("QGuiApplication") && QThread::currentThread() == app->thread())
        fail("Ejecuta la herramienta externa mediante un trabajo en segundo plano.");
}
}

MediaService::MediaService(ProjectStore &store) : m_store(store) {}

QString MediaService::saveTranscript(const QVariantMap &input, const QString &actor, const QString &reason) {
    auto record = updatedRecord(m_store, input, "transcript");
    auto data = record.value("data").toMap();
    for (const auto &key : QStringList{"text", "proposal", "source", "uncertainty"})
        if (supplied(data, key) && data.value(key).metaType().id() != QMetaType::QString)
            fail("El campo «" + key + "» de la transcripción debe contener texto.");
    const auto mediumId = data.value("mediumId").toString();
    checkMedium(m_store, mediumId);
    if (supplied(data, "page")) {
        const double page = number(data, "page");
        if (page < 1 || page != std::floor(page) || page > 100000000)
            fail("La página debe ser un entero positivo.");
    }
    const bool start = supplied(data, "startSeconds"), end = supplied(data, "endSeconds");
    if (start != end) fail("Indica tanto el inicio como el fin del intervalo temporal.");
    if (start) {
        const double first = number(data, "startSeconds"), last = number(data, "endSeconds");
        if (first < 0 || last <= first) fail("El intervalo requiere inicio no negativo y fin posterior al inicio.");
    }
    if (!supplied(data, "origin")) data.insert("origin", "manual");
    const auto origin = data.value("origin").toString();
    if (origin != "manual" && origin != "automatic") fail("El origen debe ser manual o automatic.");
    if (origin == "automatic") {
        if (!supplied(data, "source")) fail("Identifica el motor o la procedencia de la propuesta automática.");
        if (!supplied(data, "proposal")) {
            if (!supplied(data, "text")) fail("La propuesta automática debe contener texto.");
            data.insert("proposal", data.value("text"));
        }
        // El texto sugerido se conserva separado del texto revisado por la persona.
        if (!input.value("id").toString().isEmpty()) {
            const auto previous = m_store.record(input.value("id").toString()).value("data").toMap();
            if (supplied(previous, "proposal") && previous.value("proposal") != data.value("proposal"))
                fail("Conserva la propuesta original; incorpora otra propuesta en un fragmento nuevo.");
        }
        if (record.value("reviewState").toString() == "validated") {
            if (data.value("humanReviewed").metaType().id() != QMetaType::Bool || !data.value("humanReviewed").toBool()
                || actor.trimmed().isEmpty() || !supplied(data, "text"))
                fail("La validación requiere revisión humana explícita, responsable y texto revisado.");
            data.insert("reviewedBy", actor.trimmed());
            data.insert("reviewedAt", utcNow());
        } else if (!supplied(data, "uncertainty")) {
            data.insert("uncertainty", "Propuesta automática pendiente de revisión humana.");
        }
    } else if (!supplied(data, "text") && !(data.value("illegible").metaType().id() == QMetaType::Bool
               && data.value("illegible").toBool() && supplied(data, "uncertainty"))) {
        fail("Escribe la transcripción o marca el pasaje ilegible con su incertidumbre.");
    }
    if (supplied(data, "uncertainty") && record.value("reviewState").toString() == "pending")
        record.insert("reviewState", "flagged");
    if (record.value("parentId").toString().isEmpty()) record.insert("parentId", mediumId);
    auto links = strings(record.value("links"));
    if (!links.contains(mediumId)) links << mediumId;
    record.insert("links", links);
    record.insert("data", data);
    return m_store.saveRecord(record, actor, reason);
}

QString MediaService::saveCapture(const QVariantMap &input, const QString &actor, const QString &reason) {
    auto record = updatedRecord(m_store, input, "capture");
    auto data = record.value("data").toMap();
    const auto method = data.value("method").toString();
    if (method != "photogrammetry" && method != "rti")
        fail("Selecciona una metodología: photogrammetry o rti.");
    const bool scale = supplied(data, "scaleValue"), unit = supplied(data, "scaleUnit");
    if (scale != unit) fail("Registra el valor y la unidad de la escala conjuntamente.");
    if (scale && (number(data, "scaleValue") <= 0 || !QStringList{"mm", "cm", "m"}.contains(data.value("scaleUnit").toString())))
        fail("La escala debe ser positiva y utilizar mm, cm o m.");
    auto inputs = strings(data.value("inputs"));
    auto links = strings(record.value("links"));
    for (const auto &id : inputs) {
        checkMedium(m_store, id);
        if (!links.contains(id)) links << id;
    }
    for (const auto &key : QStringList{"parameters", "qualityChecks"}) {
        if (supplied(data, key) && data.value(key).metaType().id() != QMetaType::QVariantMap)
            fail("El campo «" + key + "» debe contener propiedades estructuradas.");
    }
    if (supplied(data, "stages")) {
        if (data.value("stages").metaType().id() != QMetaType::QVariantList)
            fail("Las etapas deben ser una lista de registros.");
        for (const auto &stage : data.value("stages").toList()) {
            const auto item = stage.toMap();
            if (stage.metaType().id() != QMetaType::QVariantMap || item.value("name").toString().trimmed().isEmpty()
                || !ProcessingStates.contains(item.value("state").toString()))
                fail("Cada etapa requiere un nombre y un estado de procesamiento reconocido.");
        }
    }
    if (record.value("workState").toString() != "planned" && inputs.isEmpty())
        fail("Un conjunto ejecutado o verificado requiere archivos de entrada vinculados.");
    if (record.value("workState").toString() == "verified" && data.value("qualityChecks").toMap().isEmpty())
        fail("Registra los controles de calidad antes de verificar el conjunto.");
    data.insert("inputs", inputs);
    // Guardar un conjunto no inicia una reconstrucción ni cambia el estado de sus etapas.
    record.insert("data", data);
    record.insert("links", links);
    return m_store.saveRecord(record, actor, reason);
}

QVariantMap MediaService::inspectFile(const QString &path) const {
    const QFileInfo info(path);
    if (!info.exists() || !info.isFile()) fail("No se encontró el archivo: " + path);
    QFile file(info.absoluteFilePath());
    if (!file.open(QIODevice::ReadOnly)) fail("No se pudo leer el archivo: " + file.errorString());
    QCryptographicHash hash(QCryptographicHash::Sha256);
    if (!hash.addData(&file)) fail("La lectura del archivo se interrumpió: " + file.errorString());
    const QFileInfo after(info.absoluteFilePath());
    if (!after.exists() || after.size() != info.size() || after.lastModified() != info.lastModified())
        fail("El archivo cambió durante la inspección. Repite la operación.");
    QMimeDatabase mime;
    return {{"path", info.absoluteFilePath()}, {"name", info.fileName()}, {"bytes", info.size()},
            {"sha256", QString::fromLatin1(hash.result().toHex())},
            {"mimeType", mime.mimeTypeForFile(info, QMimeDatabase::MatchExtension).name()},
            {"modifiedAt", info.lastModified().toUTC().toString(Qt::ISODateWithMs)}, {"inspectedAt", utcNow()}};
}

QVariantMap MediaService::runLocalTool(const QString &program, const QStringList &arguments,
                                     const QString &workingDirectory) {
    requireWorkerThread();
    const QFileInfo executable(program), working(workingDirectory);
    if (!executable.isAbsolute() || !executable.isFile() || !executable.isExecutable())
        fail("Configura la ruta absoluta de un ejecutable local existente.");
    if (!working.isAbsolute() || !working.isDir()) fail("La carpeta de trabajo debe existir y tener una ruta absoluta.");
    const auto suffix = executable.suffix().toLower();
    if (QStringList{"bat", "cmd", "ps1", "sh"}.contains(suffix))
        fail("Selecciona el ejecutable de la herramienta. No se aceptan archivos de órdenes de un intérprete.");
    for (const auto &argument : arguments) if (argument.contains(QChar::Null)) fail("Un argumento contiene un carácter nulo.");
    QProcess process;
    process.setProgram(executable.absoluteFilePath());
    process.setArguments(arguments);
    process.setWorkingDirectory(working.absoluteFilePath());
    process.setProcessChannelMode(QProcess::SeparateChannels);
#ifdef Q_OS_WIN
    process.setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments *args) {
        args->flags |= CREATE_NO_WINDOW;
        args->startupInfo->dwFlags |= STARTF_USESHOWWINDOW;
        args->startupInfo->wShowWindow = SW_HIDE;
    });
#endif
    const auto startedAt = utcNow();
    QElapsedTimer elapsed;
    elapsed.start();
    process.start();
    if (!process.waitForStarted(5000)) fail("No se pudo iniciar la herramienta: " + process.errorString());
    process.closeWriteChannel();
    constexpr qsizetype outputLimit = 1024 * 1024;
    QByteArray output, errors;
    bool truncated = false, timedOut = false;
    auto drain = [&](QByteArray &destination, const QByteArray &bytes) {
        const auto available = outputLimit - destination.size();
        if (bytes.size() > available) truncated = true;
        if (available > 0) destination.append(bytes.constData(), qMin(available, bytes.size()));
    };
    while (process.state() != QProcess::NotRunning) {
        process.waitForFinished(50);
        drain(output, process.readAllStandardOutput());
        drain(errors, process.readAllStandardError());
        if (elapsed.elapsed() >= 60000 && process.state() != QProcess::NotRunning) {
            timedOut = true;
            process.kill();
            process.waitForFinished(1000);
            break;
        }
    }
    drain(output, process.readAllStandardOutput());
    drain(errors, process.readAllStandardError());
    const bool success = !timedOut && process.exitStatus() == QProcess::NormalExit && process.exitCode() == 0;
    QStringDecoder utf8(QStringDecoder::Utf8, QStringConverter::Flag::Stateless);
    const QString outputText = utf8(output);
    // Los argumentos y las salidas se devuelven al llamador; no se escriben en registros de diagnóstico globales.
    return {{"program", executable.absoluteFilePath()}, {"workingDirectory", working.absoluteFilePath()},
            {"argumentsSha256", QString::fromLatin1(QCryptographicHash::hash(
                QJsonDocument(QJsonArray::fromStringList(arguments)).toJson(QJsonDocument::Compact), QCryptographicHash::Sha256).toHex())},
            {"startedAt", startedAt}, {"finishedAt", utcNow()}, {"durationMs", elapsed.elapsed()},
            {"exitCode", process.exitCode()}, {"exitStatus", process.exitStatus() == QProcess::NormalExit ? "normal" : "crashed"},
            {"state", success ? "completed" : "failed"}, {"timedOut", timedOut}, {"outputTruncated", truncated},
            {"stdout", outputText}, {"stdoutUtf8", !utf8.hasError()}, {"stderr", QString::fromUtf8(errors)},
            {"error", timedOut ? QString("La herramienta superó el límite de 60 segundos.")
                              : (success ? QString() : QString("La herramienta terminó con un error. Revisa su salida."))}};
}
}
