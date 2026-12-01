#include "ArchaeologyController.h"
#include "core/archaeology/ProjectStore.h"
#include "modules/archaeology/GisService.h"
#include "modules/archaeology/ImportService.h"
#include "modules/archaeology/MediaService.h"
#include "services/archaeology/TaskService.h"
#include <QDir>
#include <QFileInfo>
#include <QtConcurrentRun>
#include <algorithm>
#include <stdexcept>
#include <utility>

namespace workbench::archaeology {
namespace {
QString localPath(const QVariant &value) {
    const auto url = value.toUrl();
    if (!url.isLocalFile()) throw std::runtime_error("Selecciona una ruta local.");
    return url.toLocalFile();
}
bool running(const QVariantList &tasks) {
    for (const auto &entry : tasks)
        if (entry.toMap().value("state") == "running") return true;
    return false;
}
}

ArchaeologyController::ArchaeologyController(QObject *parent) : QObject(parent) {
    // Un lote emite avisos por cada elemento; se agrupan para no saturar la interfaz.
    m_taskRefresh.setSingleShot(true);
    m_taskRefresh.setInterval(150);
    connect(&m_taskRefresh, &QTimer::timeout, this, [this] { refreshTasks(); });
    connect(&m_worker, &QFutureWatcher<QVariantMap>::finished, this, [this] {
        const auto response = m_worker.result();
        m_busy = false;
        const auto reopen = std::exchange(m_reopen, QString());
        if (!reopen.isEmpty() && !open(QUrl::fromLocalFile(reopen), {}, {})) {
            m_result = response;
            m_result.insert("reopenError", m_status);
            m_project.clear(); m_records.clear(); m_tasks.clear(); m_media.clear(); m_points.clear(); m_counts.clear(); m_offset = 0; m_total = 0;
            emit projectChanged(); emit recordsChanged(); emit tasksChanged(); emit changed();
            return;
        }
        m_result = response;
        if (!response.contains("error")) {
            if (m_operation == "layer") m_layer = response.value("points").toList();
            if (m_operation == "preview") m_preview = response;
        }
        m_status = response.value("error", tr("Operación completada.")).toString();
        if (response.contains("restored")) m_status = tr("Proyecto restaurado en %1").arg(response.value("restored").toString());
        emit changed();
    });
}

ArchaeologyController::~ArchaeologyController() { m_worker.waitForFinished(); }

ProjectStore &ArchaeologyController::store() {
    if (!m_store) throw std::runtime_error("Abre o crea un proyecto arqueológico primero.");
    return *m_store;
}

void ArchaeologyController::refresh() {
    refreshRecords();
    refreshTasks();
}

void ArchaeologyController::refreshRecords() {
    try {
        auto project = m_store ? m_store->project() : QVariantMap{};
        if (m_store) project.insert("directory", m_store->directory());
        QVariantList records, media, points; QVariantMap counts; int total = 0;
        if (m_store) {
            auto page = m_store->recordPage(m_filter, m_offset, PageSize);
            total = page.value("total").toInt();
            if (m_offset > 0 && m_offset >= total) {
                // La página quedó vacía tras borrar o filtrar: se muestra la última con datos.
                m_offset = std::max(0, (total - 1) / PageSize * PageSize);
                page = m_store->recordPage(m_filter, m_offset, PageSize);
            }
            records = page.value("rows").toList();
            counts = m_store->recordCounts();
            media = m_store->recordReferences({QStringLiteral("medium")});
            points = m_store->mapPoints();
        } else m_offset = 0;
        // Sólo se notifica lo que cambió: QML conserva selección y desplazamiento.
        if (project != m_project) { m_project = std::move(project); emit projectChanged(); }
        if (records != m_records || counts != m_counts || media != m_media || points != m_points || total != m_total) {
            m_records = std::move(records); m_counts = std::move(counts); m_media = std::move(media);
            m_points = std::move(points); m_total = total; emit recordsChanged();
        }
    } catch (const std::exception &error) {
        // Una notificación asíncrona comunica el fallo sin lanzar fuera de Qt.
        m_status = QString::fromUtf8(error.what());
        m_result.insert("error", m_status);
    }
    emit changed();
}

QVariantMap ArchaeologyController::recordPage() const {
    return {{"offset", m_offset}, {"limit", PageSize}, {"total", m_total}, {"filter", m_filter}};
}

void ArchaeologyController::setRecordFilter(const QVariantMap &filter) {
    QVariantMap normalized;
    for (const auto &key : {QStringLiteral("kind"), QStringLiteral("workState"), QStringLiteral("reviewState"), QStringLiteral("search")}) {
        const auto value = filter.value(key).toString().trimmed();
        if (!value.isEmpty()) normalized.insert(key, value);
    }
    if (normalized == m_filter && m_offset == 0) return;
    m_filter = normalized; m_offset = 0;
    // Una página distinta siempre se notifica, aunque coincidan sus filas.
    m_total = -1; refreshRecords();
}

void ArchaeologyController::loadRecordPage(int offset) {
    const int target = std::clamp(offset, 0, std::max(0, m_total - 1));
    const int aligned = target / PageSize * PageSize;
    if (aligned == m_offset) return;
    m_offset = aligned; m_total = -1; refreshRecords();
}

QVariantMap ArchaeologyController::recordById(const QString &id) const {
    if (!m_store || id.isEmpty()) return {};
    try { return m_store->record(id); } catch (const std::exception &) { return {}; }
}

QVariantList ArchaeologyController::parentOptions(const QString &search, const QString &excludeId, bool contexts) const {
    if (!m_store) return {};
    try {
        QStringList kinds{QStringLiteral("pit")}; if (contexts) kinds << QStringLiteral("context");
        QVariantList options;
        const auto rows = m_store->recordPage({{"kinds", kinds}, {"search", search}, {"excludeId", excludeId}}, 0, PageSize).value("rows").toList();
        for (const auto &entry : rows) {
            const auto row = entry.toMap();
            options << QVariantMap{{"id", row.value("id")}, {"kind", row.value("kind")},
                                   {"label", row.value("originalId").toString() + QStringLiteral(" · ") + row.value("title").toString()}};
        }
        return options;
    } catch (const std::exception &) { return {}; }
}

void ArchaeologyController::refreshTasks() {
    m_taskRefresh.stop();
    try {
        auto tasks = m_queue ? m_queue->tasks() : QVariantList{};
        if (tasks != m_tasks) { m_tasks = std::move(tasks); emit tasksChanged(); }
    } catch (const std::exception &error) {
        m_status = QString::fromUtf8(error.what());
        m_result.insert("error", m_status);
        emit changed();
    }
}

bool ArchaeologyController::tasksRunning() {
    // Se consulta el estado guardado: el aviso agrupado puede no haber llegado aún.
    refreshTasks();
    return running(m_tasks);
}

bool ArchaeologyController::close() {
    if (m_busy || tasksRunning()) {
        m_status = tr("Termina o cancela las tareas en curso antes de cerrar el proyecto.");
        emit changed();
        return false;
    }
    releaseProject();
    m_layer.clear(); m_preview.clear(); m_result.clear(); m_status.clear();
    refresh();
    return true;
}

void ArchaeologyController::releaseProject() {
    m_taskRefresh.stop();
    m_queue.reset();
    m_store.reset();
}

bool ArchaeologyController::open(const QUrl &folder, const QString &name, const QString &actor) {
    if (m_busy) return false;
    try {
        if (tasksRunning()) throw std::runtime_error("Termina o cancela las tareas en curso antes de cambiar de proyecto.");
        auto directory = localPath(folder);
        const auto trimmed = name.trimmed();
        if (!name.isEmpty()) {
            if (trimmed.isEmpty() || trimmed == "." || trimmed == ".." || trimmed.contains('/') || trimmed.contains('\\') || trimmed.contains(':'))
                throw std::runtime_error("Escribe un nombre válido para la carpeta del proyecto.");
            directory = QDir(directory).filePath(trimmed);
        }
        if (m_store && QFileInfo(m_store->directory()).canonicalFilePath() == QFileInfo(directory).canonicalFilePath()) {
            if (!name.isEmpty()) throw std::runtime_error("Ese proyecto ya existe. Elige otro nombre para crear uno nuevo.");
            return true;
        }
        auto project = std::make_unique<ProjectStore>(directory, !name.isEmpty(), trimmed, actor);
        auto tasks = std::make_unique<TaskService>(directory);
        m_queue = std::move(tasks);
        m_store = std::move(project);
        // Reabrir el mismo proyecto tras adjuntar, respaldar o importar conserva la página.
        if (QFileInfo(m_project.value("directory").toString()).canonicalFilePath() != QFileInfo(directory).canonicalFilePath()) m_offset = 0;
        m_layer.clear(); m_preview.clear(); m_result.clear();
        connect(m_queue.get(), &TaskService::changed, this, [this] { if (!m_taskRefresh.isActive()) m_taskRefresh.start(); });
        connect(m_queue.get(), &TaskService::errorOccurred, this, [this](const QString &error) { m_status = error; emit changed(); });
        m_status = tr("Proyecto abierto.");
        refresh();
        return true;
    } catch (const std::exception &error) {
        m_status = QString::fromUtf8(error.what()); emit changed(); return false;
    }
}

void ArchaeologyController::startJob(const QString &operation, const std::function<QVariantMap()> &job) {
    m_operation = operation;
    m_busy = true;
    m_result.clear();
    m_status = tr("Procesando…");
    m_worker.setFuture(QtConcurrent::run([job] {
        try { return job(); }
        catch (const std::exception &error) { return QVariantMap{{"error", QString::fromUtf8(error.what())}}; }
    }));
    emit changed();
}

bool ArchaeologyController::execute(const QString &operation, const QVariantMap &options) {
    if (m_busy) return false;
    try {
        if (operation == "restore") {
            const auto source = localPath(options.value("url"));
            const auto parent = localPath(options.value("destination"));
            const auto name = options.value("name").toString().trimmed();
            if (name.isEmpty() || name == "." || name == ".." || name.contains('/') || name.contains('\\') || name.contains(':'))
                throw std::runtime_error("Indica un nombre de carpeta nuevo.");
            const auto destination = QDir(parent).filePath(name);
            startJob(operation, [source, destination] { ProjectStore::restore(source, destination); return QVariantMap{{"restored", destination}}; });
            return true;
        }
        auto &database = store();
        const auto id = options.value("id").toString();
        const auto actor = options.value("actor").toString();
        const auto reason = options.value("reason").toString();
        m_result.clear();
        if (operation == "save") {
            auto record = options.value("record").toMap();
            const auto kind = record.value("kind").toString();
            if (kind == "transcript") m_result.insert("savedId", MediaService(database).saveTranscript(record, actor, reason));
            else if (kind == "capture") m_result.insert("savedId", MediaService(database).saveCapture(record, actor, reason));
            else m_result.insert("savedId", database.saveRecord(record, actor, reason));
        } else if (operation == "history") m_result = {{"history", database.history(id)}};
        else if (operation == "summary") m_result = database.summary();
        else if (operation == "attach") {
            const auto path = localPath(options.value("url"));
            const auto managed = options.value("managed", true).toBool();
            if (tasksRunning()) throw std::runtime_error("Termina las tareas activas antes de adjuntar el archivo.");
            m_reopen = database.directory();
            const auto directory = m_reopen;
            releaseProject();
            startJob(operation, [directory, id, path, managed, actor] {
                ProjectStore project(directory);
                return QVariantMap{{"attachment", project.attachFile(id, path, managed, actor)}};
            });
            return true;
        } else if (operation == "backup") {
            const auto source = localPath(options.value("url"));
            const auto name = options.value("name").toString().trimmed();
            if (name.isEmpty() || name == "." || name == ".." || name.contains('/') || name.contains('\\') || name.contains(':'))
                throw std::runtime_error("Indica un nombre de carpeta nuevo.");
            if (tasksRunning()) throw std::runtime_error("Termina las tareas activas antes de respaldar.");
            const auto destination = QDir(source).filePath(name);
            m_reopen = database.directory();
            const auto directory = m_reopen;
            releaseProject();
            startJob(operation, [directory, destination] { ProjectStore project(directory); project.backup(destination); return QVariantMap{{"backup", destination}}; });
            return true;
        } else if (operation == "layer" || operation == "preview" || operation == "export") {
            const auto path = localPath(options.value("url"));
            const auto kind = options.value("kind").toString();
            const auto rows = operation == "export" ? database.records(kind) : QVariantList{};
            const auto format = options.value("format").toString();
            if (operation == "preview") m_preview.clear();
            startJob(operation, [operation, path, rows, format] {
                if (operation == "layer") return QVariantMap{{"points", GisService::readLayer(path)}};
                if (operation == "preview") return ImportService::preview(path);
                GisService::exportRecords(rows, path, format); return QVariantMap{{"export", path}};
            });
            return true;
        } else if (operation == "import") {
            if (m_preview.isEmpty()) throw std::runtime_error("Carga y revisa una tabla primero.");
            const auto kind = options.value("kind").toString();
            auto rows = ImportService::mapRows(m_preview.value("rows").toList(), options.value("mapping").toMap(), kind, options.value("parentId").toString());
            const auto confirmedCrs = options.value("coordinateCrs").toString();
            if (!confirmedCrs.isEmpty() && confirmedCrs != "EPSG:4326")
                throw std::runtime_error("La confirmación de coordenadas debe indicar exactamente EPSG:4326.");
            if (confirmedCrs == "EPSG:4326") {
                for (auto &entry : rows) {
                    auto record = entry.toMap();
                    auto data = record.value("data").toMap();
                    const bool coordinatesPresent = !data.value("longitude").isNull() || !data.value("latitude").isNull();
                    const auto declaredCrs = data.value("sourceCrs");
                    const bool missingCrs = declaredCrs.isNull() ||
                        (declaredCrs.metaType().id() == QMetaType::QString && declaredCrs.toString().trimmed().isEmpty());
                    if (coordinatesPresent && missingCrs) {
                        // La confirmación del usuario sólo completa una referencia ausente.
                        data.insert("sourceCrs", confirmedCrs);
                        record.insert("data", data);
                        entry = record;
                    }
                }
            }
            if (tasksRunning()) throw std::runtime_error("Termina las tareas activas antes de importar.");
            const auto policy = options.value("policy").toString();
            m_reopen = database.directory();
            const auto directory = m_reopen;
            releaseProject();
            startJob(operation, [directory, kind, rows, policy, actor] { ProjectStore project(directory); return project.importRows(kind, rows, policy, actor); });
            return true;
        } else if (operation == "transform") {
            auto record = database.record(id);
            auto data = record.value("data").toMap();
            if (data.value("sourceCrs") != "EPSG:4326" || data.value("longitude").isNull() || data.value("latitude").isNull())
                throw std::runtime_error("El registro requiere longitud y latitud en EPSG:4326.");
            m_result = GisService::transform(data.value("longitude").toDouble(), data.value("latitude").toDouble());
            data.insert("coordinateTransformation", m_result); record.insert("data", data);
            database.saveRecord(record, actor, tr("Transformación horizontal EPSG:4326 a EPSG:5367 mediante PROJ"));
        } else if (operation == "localTool") {
            const auto program = localPath(options.value("url"));
            const auto arguments = options.value("arguments").toStringList();
            const auto directory = database.directory();
            startJob(operation, [program, arguments, directory] { return MediaService::runLocalTool(program, arguments, directory); });
            return true;
        } else if (operation == "task") {
            const auto action = options.value("action").toString();
            if (action == "enqueue") {
                const auto metadata = options.value("metadata").toMap();
                for (const auto &recordId : metadata.value("recordIds").toStringList())
                    if (recordId.isEmpty() || database.record(recordId).isEmpty())
                        throw std::runtime_error("La tarea refiere a un registro que no existe en este proyecto.");
                m_result.insert("taskId", m_queue->enqueue(options.value("name").toString(), options.value("items").toList(), options.value("type").toString(), metadata));
            }
            else if (action == "start") m_queue->start(id);
            else if (action == "cancel") m_queue->cancel(id);
            else if (action == "recover") m_queue->recover(id);
            else if (action == "retry") m_queue->retryFailed(id);
            else if (action == "complete") m_queue->completeManual(id, true, reason);
            else if (action == "items") m_result = {{"items", m_queue->items(id)}};
            else throw std::runtime_error("Acción de tarea inválida.");
        } else throw std::runtime_error("Operación inválida.");
        m_status = tr("Operación completada.");
        if (operation == "task") refreshTasks();
        else if (operation == "save" || operation == "transform") refreshRecords();
        emit changed(); return true;
    } catch (const std::exception &error) {
        m_status = QString::fromUtf8(error.what()); emit changed(); return false;
    }
}
}
