#include "TaskService.h"
#include "core/archaeology/Contracts.h"
#include <QCryptographicHash>
#include <QDate>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLockFile>
#include <QSet>
#include <QSqlDatabase>
#include <QSqlError>
#include <QSqlQuery>
#include <QThread>
#include <QTemporaryFile>
#include <QUuid>
#include <atomic>
#include <stdexcept>

namespace workbench::archaeology {
namespace {
QString timestamp() { return QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs); }
QString uuid() { return QUuid::createUuid().toString(QUuid::WithoutBraces); }
QString nonNull(const QString &value) { return value.isNull() ? QStringLiteral("") : value; }
[[noreturn]] void fail(const QString &message) { throw std::runtime_error(message.toUtf8().constData()); }
QSqlQuery query(const QSqlDatabase &db, const QString &sql, const QVariantList &values = {}) {
    QSqlQuery q(db);
    if (!q.prepare(sql)) fail(QStringLiteral("No se pudo preparar la operación de tareas: ") + q.lastError().text());
    for (const auto &value : values) q.addBindValue(value);
    if (!q.exec()) fail(QStringLiteral("No se pudo guardar o consultar las tareas: ") + q.lastError().text());
    return q;
}
QString json(const QVariant &value) { return QString::fromUtf8(QJsonDocument::fromVariant(value).toJson(QJsonDocument::Compact)); }
QVariant parsed(const QVariant &value) { return QJsonDocument::fromJson(value.toByteArray()).toVariant(); }
void begin(const QSqlDatabase &db) { query(db, QStringLiteral("BEGIN IMMEDIATE")); }
void commit(const QSqlDatabase &db) { query(db, QStringLiteral("COMMIT")); }
void rollback(const QSqlDatabase &db) { QSqlQuery q(db); q.exec(QStringLiteral("ROLLBACK")); }
void recordEvent(const QSqlDatabase &db, const QString &id, const QString &state, const QString &note = {}) {
    query(db, QStringLiteral("INSERT INTO events(task_id,state,note,at) VALUES(?,?,?,?)"),
          {id, state, nonNull(note), timestamp()});
}
QSqlDatabase openDatabase(const QString &path, const QString &connection) {
    auto db = QSqlDatabase::addDatabase(QStringLiteral("QSQLITE"), connection);
    db.setDatabaseName(path);
    db.setConnectOptions(QStringLiteral("QSQLITE_BUSY_TIMEOUT=5000"));
    if (!db.open()) {
        const auto message = db.lastError().text(); db = QSqlDatabase(); QSqlDatabase::removeDatabase(connection);
        fail(QStringLiteral("No se pudo abrir la base local de tareas: ") + message);
    }
    try {
        query(db, QStringLiteral("PRAGMA foreign_keys=ON"));
        query(db, QStringLiteral("PRAGMA busy_timeout=5000"));
        query(db, QStringLiteral("PRAGMA synchronous=FULL"));
    } catch (...) {
        db.close(); db = QSqlDatabase(); QSqlDatabase::removeDatabase(connection); throw;
    }
    return db;
}
void closeDatabase(QSqlDatabase &db) {
    const auto connection = db.connectionName(); db.close(); db = QSqlDatabase();
    QSqlDatabase::removeDatabase(connection);
}
// Columnas comunes a task() y tasks(): job seguido de sus recuentos de items,
// en el mismo orden que la consulta agrupada de ambas. COUNT(i.id) y no
// COUNT(*): con LEFT JOIN, una tarea sin elementos deja una sola fila con el
// lado de items en NULL, y COUNT(*) la contaría como un elemento.
const QLatin1String TaskColumns(
    "j.id,j.name,j.operation,j.state,j.options,j.error,j.created_at,j.updated_at,j.recovery_required,"
    "COUNT(i.id),SUM(i.state='completed'),SUM(i.state='failed'),SUM(i.state='cancelled'),SUM(i.state='running')");
const QLatin1String TaskFromJoin(" FROM jobs j LEFT JOIN items i ON i.task_id=j.id");
QVariantMap taskFromRow(QSqlQuery &q) {
    const auto options = parsed(q.value(4)).toMap();
    QVariantMap result{{"id", q.value(0)}, {"name", q.value(1)}, {"operation", q.value(2)},
                       {"state", q.value(3)}, {"options", options}, {"error", q.value(5)},
                       {"createdAt", q.value(6)}, {"updatedAt", q.value(7)}, {"recoveryRequired", q.value(8).toBool()},
                       {"responsible", options.value("responsible")}, {"priority", options.value("priority", 0)},
                       {"dueDate", options.value("dueDate")}, {"dependencies", options.value("dependencies", QStringList{})}};
    const auto total = q.value(9).toInt(), completed = q.value(10).toInt();
    const auto failed = q.value(11).toInt(), cancelled = q.value(12).toInt();
    result.insert("total", total); result.insert("completed", completed); result.insert("failed", failed);
    result.insert("cancelled", cancelled); result.insert("running", q.value(13).toInt());
    result.insert("progress", total ? double(completed + failed) / total : 0.0);
    result.insert("settledProgress", total ? double(completed + failed + cancelled) / total : 0.0);
    return result;
}
QVariantMap task(const QSqlDatabase &db, const QString &id) {
    auto q = query(db, QLatin1String("SELECT ") + TaskColumns + TaskFromJoin + QLatin1String(" WHERE j.id=? GROUP BY j.id"), {id});
    if (!q.next()) fail(QStringLiteral("La tarea solicitada no existe en este proyecto."));
    return taskFromRow(q);
}
struct Interrupted {};
QByteArray hashFile(const QString &path, const std::atomic_bool &cancelled) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly)) fail(QStringLiteral("No se pudo leer el archivo: ") + path + QStringLiteral(". ") + file.errorString());
    const QFileInfo before(file); const auto sizeBefore = before.size(); const auto modifiedBefore = before.lastModified();
    QCryptographicHash hash(QCryptographicHash::Sha256);
    int chunks = 0;
    while (!file.atEnd()) {
        if (cancelled.load()) throw Interrupted{};
        const auto block = file.read(256 * 1024);
        if (block.isEmpty() && file.error() != QFileDevice::NoError) fail(QStringLiteral("Falló la lectura del archivo: ") + path);
        hash.addData(block);
        if (++chunks % 16 == 0) QThread::msleep(1);
    }
    const QFileInfo after(path);
    if (sizeBefore != after.size() || modifiedBefore != after.lastModified()) fail(QStringLiteral("El archivo cambió durante la lectura: ") + path);
    return hash.result().toHex();
}
QVariantMap processFile(const QVariantMap &item, const QString &operation, const std::atomic_bool &cancelled) {
    const auto path = item.value("path").toString();
    const QFileInfo sourceInfo(path);
    if (!sourceInfo.isFile()) fail(QStringLiteral("El archivo de entrada no existe o no es un archivo: ") + path);
    const auto sourceSize = sourceInfo.size(); const auto sourceModified = sourceInfo.lastModified();
    if (operation == "hash") return {{"sha256", QString::fromLatin1(hashFile(path, cancelled))}, {"bytes", sourceInfo.size()}};
    const auto destination = item.value("destination").toString();
    if (destination.isEmpty()) fail(QStringLiteral("Falta la ruta de destino para copiar el archivo: ") + path);
    const QFileInfo destinationInfo(destination);
    if (destinationInfo.exists()) {
        if (!destinationInfo.isFile()) fail(QStringLiteral("El destino ya existe y no es un archivo: ") + destination);
        const auto sourceHash = hashFile(path, cancelled);
        if (sourceHash != hashFile(destination, cancelled)) fail(QStringLiteral("El destino contiene un archivo diferente; se conservó: ") + destination);
        return {{"sha256", QString::fromLatin1(sourceHash)}, {"bytes", sourceInfo.size()}, {"destination", destination}, {"reused", true}};
    }
    if (!QDir().mkpath(destinationInfo.absolutePath())) fail(QStringLiteral("No se pudo crear la carpeta de destino: ") + destinationInfo.absolutePath());
    QFile source(path); if (!source.open(QIODevice::ReadOnly)) fail(QStringLiteral("No se pudo leer el archivo de entrada: ") + source.errorString());
    QTemporaryFile output(destination + QStringLiteral(".partial.XXXXXX"));
    if (!output.open()) fail(QStringLiteral("No se pudo preparar el archivo de destino: ") + output.errorString());
    QCryptographicHash hash(QCryptographicHash::Sha256); int chunks = 0;
    while (!source.atEnd()) {
        if (cancelled.load()) throw Interrupted{};
        const auto block = source.read(256 * 1024);
        if (block.isEmpty() && source.error() != QFileDevice::NoError) fail(QStringLiteral("Falló la lectura de la copia: ") + path);
        if (output.write(block) != block.size()) fail(QStringLiteral("No se pudo completar la copia: ") + output.errorString());
        hash.addData(block);
        if (++chunks % 16 == 0) QThread::msleep(1);
    }
    const QFileInfo after(path);
    if (sourceSize != after.size() || sourceModified != after.lastModified()) fail(QStringLiteral("El archivo de origen cambió durante la copia: ") + path);
    if (cancelled.load()) throw Interrupted{};
    // Una aparición concurrente del destino se trata como conflicto, no como permiso para reemplazarlo.
    if (QFileInfo::exists(destination)) fail(QStringLiteral("Apareció un archivo en el destino mientras se copiaba; se conservó: ") + destination);
    if (!output.flush()) fail(QStringLiteral("No se pudo escribir la copia temporal: ") + output.errorString());
    output.close();
    if (!output.rename(destination)) fail(QStringLiteral("No se pudo publicar la copia sin reemplazar archivos existentes: ") + output.errorString());
    output.setAutoRemove(false);
    return {{"sha256", QString::fromLatin1(hash.result().toHex())}, {"bytes", sourceInfo.size()}, {"destination", destination}, {"reused", false}};
}
}

struct TaskService::Impl {
    TaskService *owner;
    QString path, activeId, lastError;
    QSqlDatabase db;
    QLockFile lock;
    std::unique_ptr<QThread> worker;
    std::atomic_bool cancellation{false};
    explicit Impl(TaskService *service, const QString &directory)
        : owner(service), path(QDir(directory).absoluteFilePath("tasks.sqlite")),
          lock(QDir(directory).absoluteFilePath("tasks.lock")) {}
    ~Impl() {
        cancellation.store(true);
        if (worker) worker->wait();
        worker.reset();
        if (db.isValid()) closeDatabase(db);
    }
    void requireThread() const {
        if (QThread::currentThread() != owner->thread()) fail(QStringLiteral("El servicio de tareas debe consultarse desde su hilo propietario."));
    }
    void requireIdleWorker() {
        if (worker && worker->isRunning()) {
            if (task(db, activeId).value("state").toString() == "running")
                fail(QStringLiteral("Ya hay un procesamiento de archivos en ejecución. Espere o solicite su cancelación."));
            // El resultado ya está guardado; sólo resta cerrar la conexión del trabajador.
            worker->wait();
        }
        worker.reset();
    }
    void notify() { QMetaObject::invokeMethod(owner, [service = owner] { emit service->changed(); }, Qt::QueuedConnection); }
    void workerError(const QString &id, const QString &message) {
        QMetaObject::invokeMethod(owner, [service = owner, id, message] {
            auto &p = *service->m_impl; p.lastError = message;
            try {
                query(p.db, "UPDATE jobs SET state=CASE WHEN EXISTS(SELECT 1 FROM items WHERE task_id=? AND state='completed') THEN 'partial' ELSE 'failed' END,error=?,recovery_required=1,updated_at=? WHERE id=?", {id, message, timestamp(), id});
            } catch (const std::exception &) {}
            emit service->errorOccurred(message); emit service->changed();
        }, Qt::QueuedConnection);
    }
    void run(const QString &id) {
        QSqlDatabase workDb;
        try {
            workDb = openDatabase(path, "archaeology-task-worker-" + uuid());
            const auto current = task(workDb, id); const auto operation = current.value("operation").toString();
            auto rowsQuery = query(workDb, "SELECT id,payload FROM items WHERE task_id=? AND state='queued' ORDER BY item_index", {id});
            QList<QPair<QString, QVariantMap>> rows;
            while (rowsQuery.next()) rows.append({rowsQuery.value(0).toString(), parsed(rowsQuery.value(1)).toMap()});
            rowsQuery.finish();
            for (const auto &row : rows) {
                if (cancellation.load()) break;
                query(workDb, "UPDATE items SET state='running',error='',updated_at=? WHERE id=?", {timestamp(), row.first});
                notify();
                try {
                    const auto result = processFile(row.second, operation, cancellation);
                    begin(workDb);
                    try {
                        query(workDb, "UPDATE items SET state='completed',result=?,error='',updated_at=? WHERE id=?", {json(result), timestamp(), row.first});
                        query(workDb, "UPDATE jobs SET updated_at=? WHERE id=?", {timestamp(), id});
                        recordEvent(workDb, id, "item.completed", row.first); commit(workDb);
                    } catch (...) { rollback(workDb); throw; }
                } catch (const Interrupted &) {
                    query(workDb, "UPDATE items SET state='cancelled',error=?,updated_at=? WHERE id=?", {QStringLiteral("Cancelación solicitada; la entrada original se conserva."), timestamp(), row.first});
                    break;
                } catch (const std::exception &error) {
                    query(workDb, "UPDATE items SET state='failed',error=?,updated_at=? WHERE id=?", {QString::fromUtf8(error.what()), timestamp(), row.first});
                    recordEvent(workDb, id, "item.failed", row.first);
                }
                notify();
            }
            begin(workDb);
            try {
                if (cancellation.load()) query(workDb, "UPDATE items SET state='cancelled',error=?,updated_at=? WHERE task_id=? AND state IN ('queued','running')", {QStringLiteral("Cancelación solicitada; pendiente de recuperación explícita."), timestamp(), id});
                const auto counts = task(workDb, id);
                auto state = QStringLiteral("completed");
                if (counts.value("cancelled").toInt()) {
                    state = QStringLiteral("cancelled");
                } else if (counts.value("failed").toInt()) {
                    state = counts.value("completed").toInt() ? QStringLiteral("partial") : QStringLiteral("failed");
                }
                query(workDb, "UPDATE jobs SET state=?,cancel_requested=0,recovery_required=0,error=?,updated_at=? WHERE id=?", {state, counts.value("failed").toInt() ? QStringLiteral("Hay elementos fallidos; consulte su detalle antes de reintentar.") : QStringLiteral(""), timestamp(), id});
                recordEvent(workDb, id, state); commit(workDb);
            } catch (...) { rollback(workDb); throw; }
            closeDatabase(workDb); notify();
        } catch (const std::exception &error) {
            if (workDb.isValid()) closeDatabase(workDb);
            workerError(id, QString::fromUtf8(error.what()));
        }
    }
};

TaskService::TaskService(const QString &directory, QObject *parent) : QObject(parent), m_impl(std::make_unique<Impl>(this, directory)) {
    auto &p = *m_impl;
    if (!QFileInfo(directory).isDir()) fail(QStringLiteral("Abra o cree primero una carpeta de proyecto para guardar las tareas."));
    p.lock.setStaleLockTime(0);
    if (!p.lock.tryLock(0)) fail(QStringLiteral("Otro proceso utiliza el centro de tareas de este proyecto."));
    p.db = openDatabase(p.path, "archaeology-tasks-" + uuid());
    query(p.db, "PRAGMA journal_mode=WAL");
    auto versionQuery = query(p.db, "PRAGMA user_version"); versionQuery.next(); const auto version = versionQuery.value(0).toInt(); versionQuery.finish();
    if (version > 1) fail(QStringLiteral("La base de tareas pertenece a una versión más reciente de la aplicación."));
    if (!version) {
        auto tables = query(p.db, "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'");
        if (tables.next()) fail(QStringLiteral("La base de tareas tiene un formato desconocido y se conservó sin cambios."));
        tables.finish(); begin(p.db);
        try {
            query(p.db, "CREATE TABLE jobs(id TEXT PRIMARY KEY,name TEXT NOT NULL,operation TEXT NOT NULL CHECK(operation IN ('hash','copy','manual')),state TEXT NOT NULL CHECK(state IN ('queued','running','completed','partial','failed','cancelled')),options TEXT NOT NULL,request_key TEXT NOT NULL UNIQUE,fingerprint TEXT NOT NULL,error TEXT NOT NULL DEFAULT '',cancel_requested INTEGER NOT NULL DEFAULT 0,recovery_required INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL,updated_at TEXT NOT NULL)");
            query(p.db, "CREATE TABLE items(id TEXT PRIMARY KEY,task_id TEXT NOT NULL REFERENCES jobs(id),item_index INTEGER NOT NULL,payload TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('queued','running','completed','failed','cancelled')),result TEXT NOT NULL DEFAULT '{}',error TEXT NOT NULL DEFAULT '',updated_at TEXT NOT NULL,UNIQUE(task_id,item_index))");
            query(p.db, "CREATE TABLE events(id INTEGER PRIMARY KEY,task_id TEXT NOT NULL REFERENCES jobs(id),state TEXT NOT NULL,note TEXT NOT NULL,at TEXT NOT NULL)");
            query(p.db, "CREATE INDEX task_items_state ON items(task_id,state)"); query(p.db, "PRAGMA user_version=1"); commit(p.db);
        } catch (...) { rollback(p.db); throw; }
    }
    begin(p.db);
    try {
        auto interrupted = query(p.db, "SELECT id FROM jobs WHERE state='running'"); QStringList ids;
        while (interrupted.next()) { ids.append(interrupted.value(0).toString()); } interrupted.finish();
        for (const auto &id : ids) {
            query(p.db, "UPDATE items SET state='queued',error=?,updated_at=? WHERE task_id=? AND state='running'", {QStringLiteral("La aplicación se interrumpió antes de guardar el resultado."), timestamp(), id});
            query(p.db, "UPDATE jobs SET state=CASE WHEN EXISTS(SELECT 1 FROM items WHERE task_id=? AND state='completed') THEN 'partial' ELSE 'failed' END,recovery_required=1,cancel_requested=0,error=?,updated_at=? WHERE id=?", {id, QStringLiteral("Trabajo interrumpido. Revise las entradas y solicite recuperar."), timestamp(), id});
            recordEvent(p.db, id, "interrupted");
        }
        commit(p.db);
    } catch (...) { rollback(p.db); throw; }
}
TaskService::~TaskService() = default;
QString TaskService::lastError() const { m_impl->requireThread(); return m_impl->lastError; }
QVariantList TaskService::tasks() const {
    // Una sola consulta agrupada en vez de 1+2N: antes, cada tarea listada
    // repetía la búsqueda de su fila y sus recuentos por separado.
    auto &p = *m_impl; p.requireThread(); QVariantList result;
    auto q = query(p.db, QLatin1String("SELECT ") + TaskColumns + TaskFromJoin
        + QLatin1String(" GROUP BY j.id ORDER BY CAST(json_extract(j.options,'$.priority') AS INTEGER) DESC,j.created_at"));
    while (q.next()) result.append(taskFromRow(q));
    return result;
}
QVariantList TaskService::items(const QString &taskId) const {
    auto &p = *m_impl; p.requireThread(); task(p.db, taskId);
    auto q = query(p.db, "SELECT id,item_index,payload,state,result,error,updated_at FROM items WHERE task_id=? ORDER BY item_index", {taskId});
    QVariantList result;
    while (q.next()) {
        auto item = parsed(q.value(2)).toMap(); item.insert("id", q.value(0)); item.insert("index", q.value(1));
        item.insert("state", q.value(3)); item.insert("result", parsed(q.value(4))); item.insert("error", q.value(5)); item.insert("updatedAt", q.value(6)); result.append(item);
    }
    return result;
}
QString TaskService::enqueue(const QString &name, const QVariantList &inputItems, const QString &operation, const QVariantMap &options) {
    auto &p = *m_impl; p.requireThread();
    if (name.trimmed().isEmpty()) fail(QStringLiteral("Escriba el nombre de la tarea."));
    if (!QStringList{"hash", "copy", "manual"}.contains(operation)) fail(QStringLiteral("La operación de tareas no está implementada: ") + operation);
    if (inputItems.isEmpty()) fail(QStringLiteral("La tarea debe contener al menos un elemento."));
    bool priorityOk = true; const auto priority = options.value("priority", 0).toInt(&priorityOk);
    if (!priorityOk || priority < 0 || priority > 9) fail(QStringLiteral("La prioridad debe ser un entero entre 0 y 9."));
    const auto dueDate = options.value("dueDate").toString();
    if (!dueDate.isEmpty() && !QDate::fromString(dueDate, Qt::ISODate).isValid() && !QDateTime::fromString(dueDate, Qt::ISODate).isValid()) fail(QStringLiteral("La fecha límite debe usar el formato ISO, por ejemplo 2026-11-10."));
    if (operation == "manual" && options.value("responsible").toString().trimmed().isEmpty()) fail(QStringLiteral("Asigne una persona responsable a la tarea manual."));
    auto normalizedOptions = options; normalizedOptions.insert("priority", priority);
    const auto dependencies = options.value("dependencies").toStringList();
    for (const auto &dependency : dependencies) task(p.db, dependency);
    normalizedOptions.insert("dependencies", dependencies);
    QVariantList normalizedItems; QSet<QString> seen;
    for (const auto &value : inputItems) {
        auto item = value.toMap();
        if (item.isEmpty()) fail(QStringLiteral("Cada elemento debe incluir sus datos como un registro."));
        if (operation != "manual") {
            if (item.value("path").toString().isEmpty()) fail(QStringLiteral("Falta la ruta de entrada de un elemento."));
            item.insert("path", QDir::cleanPath(QFileInfo(item.value("path").toString()).absoluteFilePath()));
            if (operation == "copy") {
                if (item.value("destination").toString().isEmpty()) fail(QStringLiteral("Falta el destino de una copia."));
                item.insert("destination", QDir::cleanPath(QFileInfo(item.value("destination").toString()).absoluteFilePath()));
            }
        }
        const auto key = json(item); if (seen.contains(key)) continue; seen.insert(key); normalizedItems.append(item);
    }
    const auto fingerprint = QString::fromLatin1(QCryptographicHash::hash(json(QVariantMap{{"name", name}, {"operation", operation}, {"items", normalizedItems}, {"options", normalizedOptions}}).toUtf8(), QCryptographicHash::Sha256).toHex());
    const auto requestKey = options.value("requestKey", uuid()).toString();
    if (requestKey.isEmpty()) fail(QStringLiteral("La clave de la solicitud no puede estar vacía."));
    auto existing = query(p.db, "SELECT id,fingerprint FROM jobs WHERE request_key=?", {requestKey});
    if (existing.next()) {
        if (existing.value(1).toString() != fingerprint) fail(QStringLiteral("La clave de solicitud ya identifica una tarea con entradas diferentes."));
        return existing.value(0).toString();
    }
    existing.finish(); const auto id = uuid(); begin(p.db);
    try {
        const auto at = timestamp(); query(p.db, "INSERT INTO jobs(id,name,operation,state,options,request_key,fingerprint,created_at,updated_at) VALUES(?,?,?,'queued',?,?,?,?,?)", {id, name, operation, json(normalizedOptions), requestKey, fingerprint, at, at});
        int index = 0; for (const auto &item : normalizedItems) query(p.db, "INSERT INTO items(id,task_id,item_index,payload,state,updated_at) VALUES(?,?,?,?,'queued',?)", {uuid(), id, index++, json(item), at});
        recordEvent(p.db, id, "queued"); commit(p.db);
    } catch (...) { rollback(p.db); throw; }
    emit changed(); return id;
}
void TaskService::start(const QString &id) {
    auto &p = *m_impl; p.requireThread();
    p.requireIdleWorker();
    const auto current = task(p.db, id);
    if (current.value("state").toString() != "queued") fail(QStringLiteral("La tarea no está en cola. Use recuperar o reintentar fallidos según corresponda."));
    for (const auto &dependency : current.value("dependencies").toStringList())
        if (task(p.db, dependency).value("state").toString() != "completed") fail(QStringLiteral("Hay dependencias pendientes de completar."));
    query(p.db, "UPDATE jobs SET state='running',cancel_requested=0,error='',updated_at=? WHERE id=?", {timestamp(), id}); recordEvent(p.db, id, "running");
    if (current.value("operation").toString() == "manual") { emit changed(); return; }
    p.cancellation.store(false); p.activeId = id;
    p.worker.reset(QThread::create([&p, id] { p.run(id); }));
    p.worker->setObjectName(QStringLiteral("ArchaeoHubFileWorker"));
    p.worker->start(QThread::LowPriority); emit changed();
}
void TaskService::cancel(const QString &id) {
    auto &p = *m_impl; p.requireThread(); const auto current = task(p.db, id); const auto state = current.value("state").toString();
    if (state == "running" && current.value("operation").toString() != "manual") {
        if (id != p.activeId || !p.worker) fail(QStringLiteral("El trabajador no está activo; solicite recuperar la tarea."));
        // El trabajador puede terminar mientras se lee el estado. La solicitud
        // cooperativa se transmite antes de esperar acceso de escritura a SQLite.
        if (!p.worker->isRunning()) return;
        p.cancellation.store(true);
        const auto updated = query(p.db, "UPDATE jobs SET cancel_requested=1,updated_at=? WHERE id=? AND state='running'", {timestamp(), id});
        if (updated.numRowsAffected() > 0) recordEvent(p.db, id, "cancel.requested");
    } else if (state == "queued" || (state == "running" && current.value("operation").toString() == "manual")) {
        begin(p.db); try {
            query(p.db, "UPDATE items SET state='cancelled',updated_at=? WHERE task_id=? AND state IN ('queued','running')", {timestamp(), id});
            query(p.db, "UPDATE jobs SET state='cancelled',cancel_requested=0,updated_at=? WHERE id=?", {timestamp(), id}); recordEvent(p.db, id, "cancelled"); commit(p.db);
        } catch (...) { rollback(p.db); throw; }
    }
    emit changed();
}
void TaskService::retryFailed(const QString &id) {
    auto &p = *m_impl; p.requireThread(); const auto current = task(p.db, id);
    p.requireIdleWorker();
    if (current.value("state").toString() == "running") fail(QStringLiteral("Espere a que termine la tarea antes de reintentar."));
    if (!current.value("failed").toInt()) fail(QStringLiteral("La tarea no tiene elementos fallidos para reintentar."));
    begin(p.db); try {
        query(p.db, "UPDATE items SET state='queued',error='',result='{}',updated_at=? WHERE task_id=? AND state='failed'", {timestamp(), id});
        query(p.db, "UPDATE jobs SET state='queued',error='',recovery_required=0,updated_at=? WHERE id=?", {timestamp(), id}); recordEvent(p.db, id, "retry.failed"); commit(p.db);
    } catch (...) { rollback(p.db); throw; }
    emit changed(); start(id);
}
void TaskService::recover(const QString &id) {
    auto &p = *m_impl; p.requireThread(); const auto current = task(p.db, id);
    p.requireIdleWorker();
    if (current.value("state").toString() == "running" || current.value("state").toString() == "completed") fail(QStringLiteral("La tarea ya está en ejecución o completada."));
    auto count = query(p.db, "SELECT COUNT(*) FROM items WHERE task_id=? AND state IN ('queued','cancelled','running')", {id}); count.next(); const auto pending = count.value(0).toInt(); count.finish();
    if (!pending) fail(QStringLiteral("No hay elementos pendientes de recuperación. Use reintentar fallidos si corresponde."));
    begin(p.db); try {
        query(p.db, "UPDATE items SET state='queued',error='',updated_at=? WHERE task_id=? AND state IN ('cancelled','running')", {timestamp(), id});
        query(p.db, "UPDATE jobs SET state='queued',error='',recovery_required=0,cancel_requested=0,updated_at=? WHERE id=?", {timestamp(), id}); recordEvent(p.db, id, "recover"); commit(p.db);
    } catch (...) { rollback(p.db); throw; }
    emit changed(); start(id);
}
void TaskService::completeManual(const QString &id, bool success, const QString &note) {
    auto &p = *m_impl; p.requireThread(); const auto current = task(p.db, id);
    if (current.value("operation").toString() != "manual") fail(QStringLiteral("La finalización manual sólo corresponde a tareas manuales."));
    if (current.value("state").toString() != "running") fail(QStringLiteral("Inicie primero la tarea manual y compruebe sus dependencias antes de completarla."));
    for (const auto &dependency : current.value("dependencies").toStringList())
        if (task(p.db, dependency).value("state").toString() != "completed") fail(QStringLiteral("Hay dependencias pendientes de completar."));
    if (note.trimmed().isEmpty()) fail(QStringLiteral("Registre una nota de finalización de la tarea manual."));
    const auto state = success ? QStringLiteral("completed") : QStringLiteral("failed"); begin(p.db);
    try {
        query(p.db, "UPDATE items SET state=?,result=?,error=?,updated_at=? WHERE task_id=? AND state IN ('queued','running')", {state, json(QVariantMap{{"responsible", current.value("responsible")}, {"note", note}, {"completedAt", timestamp()}}), success ? QStringLiteral("") : note, timestamp(), id});
        query(p.db, "UPDATE jobs SET state=?,error=?,recovery_required=0,updated_at=? WHERE id=?", {state, success ? QStringLiteral("") : note, timestamp(), id});
        recordEvent(p.db, id, state, json(QVariantMap{{"responsible", current.value("responsible")}, {"note", note}})); commit(p.db);
    } catch (...) { rollback(p.db); throw; }
    emit changed();
}
}
