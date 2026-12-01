#include "ProjectStore.h"
#include <QCryptographicHash>
#include <QDateTime>
#include <QDirIterator>
#include <QFile>
#include <QHash>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLockFile>
#include <QSaveFile>
#include <QSqlError>
#include <QSqlQuery>
#include <QTimeZone>
#include <QUuid>
#include <cmath>
#include <stdexcept>

namespace workbench::archaeology {
class QLockFileHolder {
public:
    explicit QLockFileHolder(const QString &path) : lock(path) {
        lock.setStaleLockTime(0);
        if (!lock.tryLock()) throw std::runtime_error("El proyecto está abierto en otra sesión o no se puede bloquear.");
    }
    QLockFile lock;
};
namespace {
constexpr int ApplicationId = 1095911504;
QString stamp() { return QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs); }
QString uuid() { return QUuid::createUuid().toString(QUuid::WithoutBraces); }
[[noreturn]] void fail(const QString &message) { throw std::runtime_error(message.toUtf8().constData()); }
QSqlQuery sql(const QSqlDatabase &db, const QString &statement, const QVariantList &values = {}) {
    QSqlQuery query(db);
    if (!query.prepare(statement)) fail("No se pudo preparar la consulta: " + query.lastError().text());
    for (const auto &value : values) query.addBindValue(value);
    if (!query.exec()) fail("No se pudo guardar o consultar el proyecto: " + query.lastError().text());
    return query;
}
QString encode(const QVariantMap &value) { return QString::fromUtf8(QJsonDocument(QJsonObject::fromVariantMap(value)).toJson(QJsonDocument::Compact)); }
QVariantMap decode(const QVariant &value) { return QJsonDocument::fromJson(value.toByteArray()).object().toVariantMap(); }
void requireActor(const QString &actor, const QString &reason) {
    if (actor.trimmed().isEmpty() || reason.trimmed().isEmpty()) fail("Indique responsable y motivo de la modificación.");
}
void closeDatabase(QSqlDatabase &db) {
    const auto name = db.connectionName(); db.close(); db = QSqlDatabase();
    if (!name.isEmpty()) QSqlDatabase::removeDatabase(name);
}
void begin(const QSqlDatabase &db) { sql(db, "BEGIN IMMEDIATE"); }
void commit(const QSqlDatabase &db) { sql(db, "COMMIT"); }
void rollback(const QSqlDatabase &db) { QSqlQuery query(db); query.exec("ROLLBACK"); }
// Transacción anidable. La externa bloquea la base con BEGIN IMMEDIATE; las
// internas usan SAVEPOINT, de modo que una fila rechazada en una importación se
// revierte sin deshacer las filas aceptadas. Sin commit(), el destructor revierte.
class Transaction {
public:
    // lost se activa cuando SQLite revierte la transacción completa por su cuenta
    // (disco lleno, error de E/S, falta de memoria) mientras una operación anidada
    // seguía abierta: entonces un SAVEPOINT posterior abriría una transacción nueva
    // sin que el código lo note, y cada RELEASE la confirmaría fila por fila sin
    // que el COMMIT final lo sepa. Una vez perdida, se rechaza toda transacción
    // nueva hasta reabrir el proyecto.
    Transaction(const QSqlDatabase &db, int &depth, bool &lost)
        : m_db(db), m_depth(depth), m_lost(lost), m_name(QStringLiteral("nested_%1").arg(depth)) {
        if (m_lost) fail("La transacción anterior se perdió por un error del motor; reabra el proyecto antes de continuar.");
        sql(m_db, m_depth == 0 ? QStringLiteral("BEGIN IMMEDIATE") : QStringLiteral("SAVEPOINT ") + m_name);
        ++m_depth;
    }
    Transaction(const Transaction &) = delete;
    Transaction &operator=(const Transaction &) = delete;
    ~Transaction() {
        if (m_finished) return;
        --m_depth; QSqlQuery query(m_db);
        if (m_depth == 0) { if (!query.exec(QStringLiteral("ROLLBACK"))) m_lost = true; return; }
        if (!query.exec(QStringLiteral("ROLLBACK TO ") + m_name)) {
            // El punto de guardado ya no existe: SQLite revirtió toda la transacción
            // por su cuenta. No queda nada que liberar ni en qué seguir escribiendo.
            m_lost = true;
            return;
        }
        query.exec(QStringLiteral("RELEASE ") + m_name);
    }
    void commit() {
        if (m_lost) fail("La transacción se perdió antes de confirmarse; no se guardó nada nuevo.");
        sql(m_db, m_depth == 1 ? QStringLiteral("COMMIT") : QStringLiteral("RELEASE ") + m_name);
        --m_depth; m_finished = true;
    }
private:
    QSqlDatabase m_db;
    int &m_depth;
    bool &m_lost;
    QString m_name;
    bool m_finished = false;
};
// Migraciones versionadas. Cada paso lleva la base desde to-1 hasta to; sólo se
// añaden pasos nuevos al final y nunca se modifican los ya publicados.
struct Migration {
    int to;
    const char *description;
    QStringList statements;
};
const QList<Migration> &migrations() {
    static const QList<Migration> steps{
        {2, "índices de historial, registros hijos y vínculos inversos",
         {"CREATE INDEX IF NOT EXISTS history_record ON history(record_id,sequence)",
          "CREATE INDEX IF NOT EXISTS records_parent ON records(parent_id)",
          "CREATE INDEX IF NOT EXISTS record_links_target ON record_links(target_id)"}},
    };
    return steps;
}
void applyMigrationStatements(const QSqlDatabase &db, int from) {
    for (const auto &step : migrations())
        if (step.to > from)
            for (const auto &statement : step.statements) sql(db, statement);
}
bool exists(const QVariantMap &data, const QString &key) { return data.contains(key) && data.value(key).isValid() && !data.value(key).isNull(); }
double number(const QVariantMap &data, const QString &key) {
    bool ok = false; const double value = data.value(key).toDouble(&ok);
    if (!ok || !std::isfinite(value) || data.value(key).metaType().id() == QMetaType::Bool) fail("Valor numérico inválido: " + key);
    return value;
}
void validateData(const QVariantMap &data) {
    for (const auto &key : {QString("depthTop"), QString("depthBottom"), QString("height")})
        if (exists(data, key)) number(data, key);
    const bool top = exists(data, "depthTop"), bottom = exists(data, "depthBottom");
    if (top || bottom) {
        const auto unit = data.value("depthUnit").toString();
        if (unit != "cm" && unit != "m") fail("Las profundidades requieren unidad cm o m.");
        if ((top && number(data, "depthTop") < 0) || (bottom && number(data, "depthBottom") < 0)) fail("La profundidad no puede ser negativa.");
        if (top && bottom && number(data, "depthBottom") < number(data, "depthTop")) fail("La profundidad inferior debe ser mayor o igual a la superior.");
    }
    for (const auto &key : {QString("longitude"), QString("latitude")})
        if (exists(data, key)) {
            const double value = number(data, key);
            if (std::abs(value) > (key == "longitude" ? 180.0 : 90.0)) fail("Coordenada fuera del intervalo válido: " + key);
        }
    if (exists(data, "longitude") != exists(data, "latitude")) fail("Registre longitud y latitud juntas, o deje ambas ausentes.");
    if (exists(data, "longitude") && data.value("sourceCrs").toString() != "EPSG:4326") fail("Las claves longitude/latitude requieren sourceCrs=EPSG:4326.");
}
void audit(const QSqlDatabase &db, const QString &recordId, const QVariantMap &before, const QVariantMap &after,
           const QString &actor, const QString &reason) {
    sql(db, "INSERT INTO history(record_id,before_json,after_json,actor,reason,changed_at) VALUES(?,?,?,?,?,?)",
        {recordId, encode(before), encode(after), actor.trimmed(), reason.trimmed(), stamp()});
}
QVariantMap row(QSqlQuery &query) {
    auto value = decode(query.value(0));
    return value;
}
QString digest(const QString &path) {
    QFile file(path);
    if (!file.open(QIODevice::ReadOnly)) fail("No se pudo leer para comprobar su integridad: " + path);
    QCryptographicHash hash(QCryptographicHash::Sha256);
    if (!hash.addData(&file)) fail("No se pudo calcular la integridad del archivo: " + path);
    return QString::fromLatin1(hash.result().toHex());
}
bool inside(const QString &root, const QString &path) {
    const auto relative = QDir(root).relativeFilePath(path);
    return !QDir::isAbsolutePath(relative) && relative != ".." && !relative.startsWith("../") && !relative.startsWith("..\\");
}
void copyFile(const QString &source, const QString &destination) {
    if (!QDir().mkpath(QFileInfo(destination).absolutePath()) || !QFile::copy(source, destination)) fail("No se pudo copiar el archivo: " + source);
}
void checkDatabase(const QSqlDatabase &db) {
    auto integrity = sql(db, "PRAGMA quick_check");
    if (!integrity.next() || integrity.value(0).toString() != "ok") fail("La comprobación de integridad SQLite falló.");
    integrity.finish(); auto foreign = sql(db, "PRAGMA foreign_key_check");
    if (foreign.next()) fail("La base contiene relaciones inválidas.");
}
void snapshot(const QSqlDatabase &db, const QString &destination) {
    // VACUUM INTO produce una instantánea consistente incluso si el origen usa WAL.
    sql(db, "VACUUM INTO ?", {destination});
}
void copyAttachments(const QString &sourceRoot, const QString &targetRoot) {
    if (!QFileInfo::exists(sourceRoot)) return;
    QDirIterator files(sourceRoot, QDir::Files | QDir::Dirs | QDir::NoDotAndDotDot | QDir::Hidden, QDirIterator::Subdirectories);
    while (files.hasNext()) {
        files.next(); const auto info = files.fileInfo();
        if (info.isSymLink() || !inside(sourceRoot, info.canonicalFilePath())) fail("La carpeta de adjuntos contiene un enlace externo; revise los archivos antes de respaldar.");
        const auto target = QDir(targetRoot).filePath(QDir(sourceRoot).relativeFilePath(info.absoluteFilePath()));
        if (info.isDir()) { if (!QDir().mkpath(target)) fail("No se pudo crear la carpeta de adjuntos del respaldo."); }
        else { const auto before = digest(info.absoluteFilePath()); copyFile(info.absoluteFilePath(), target);
            if (before != digest(target) || before != digest(info.absoluteFilePath())) fail("Un archivo cambió durante el respaldo. Vuelva a intentarlo."); }
    }
}
QVariantMap manifestFor(const QString &directory) {
    QVariantMap result; QDirIterator files(directory, QDir::Files | QDir::Hidden, QDirIterator::Subdirectories);
    while (files.hasNext()) { const auto path = files.next(); if (QFileInfo(path).isSymLink()) fail("No se permiten enlaces en un respaldo.");
        result.insert(QDir(directory).relativeFilePath(path).replace('\\', '/'), digest(path)); }
    return result;
}
void writeManifest(const QString &directory) {
    QSaveFile file(QDir(directory).filePath("backup-manifest.json"));
    const auto bytes = QJsonDocument(QJsonObject::fromVariantMap({{"format", "ArchaeoHubBackup"}, {"version", 1}, {"createdAt", stamp()}, {"files", manifestFor(directory)}})).toJson();
    if (!file.open(QIODevice::WriteOnly) || file.write(bytes) != bytes.size() || !file.commit()) fail("No se pudo escribir el manifiesto de respaldo.");
}
void verifyManifest(const QString &directory) {
    QFile file(QDir(directory).filePath("backup-manifest.json"));
    if (!file.open(QIODevice::ReadOnly)) fail("No se encontró el manifiesto del respaldo.");
    const auto object = QJsonDocument::fromJson(file.readAll()).object();
    if (object.value("format") != "ArchaeoHubBackup" || object.value("version").toInt() != 1) fail("El formato del respaldo no está reconocido.");
    const auto files = object.value("files").toObject();
    if (!files.contains("project.sqlite")) fail("El respaldo no contiene su base de proyecto.");
    for (auto it = files.begin(); it != files.end(); ++it) {
        const auto path = QDir(directory).filePath(it.key());
        if (!inside(directory, path) || QFileInfo(path).isSymLink() || !inside(directory, QFileInfo(path).canonicalFilePath()) || digest(path) != it.value().toString()) fail("El respaldo está incompleto o alterado: " + it.key());
    }
    auto actual = manifestFor(directory); actual.remove("backup-manifest.json");
    if (QJsonObject::fromVariantMap(actual) != files) fail("El respaldo contiene archivos ajenos a su manifiesto.");
}
}

ProjectStore::ProjectStore(const QString &directory, bool create, const QString &name, const QString &responsible)
    : m_directory(QFileInfo(directory).absoluteFilePath()) {
    if (directory.trimmed().isEmpty()) fail("Seleccione una carpeta de proyecto.");
    const QString path = QDir(m_directory).filePath("project.sqlite");
    const bool present = QFileInfo::exists(path);
    if (!present && !create) fail("La carpeta seleccionada no contiene un proyecto arqueológico.");
    if (present && create) fail("Ya existe un proyecto en esta carpeta; utilice Abrir proyecto.");
    if (!present) { requireActor(responsible, name); if (!QDir().mkpath(m_directory)) fail("No se pudo crear la carpeta del proyecto."); }
    m_lock = std::make_unique<QLockFileHolder>(QDir(m_directory).filePath(".archaeology.lock"));
    m_db = QSqlDatabase::addDatabase("QSQLITE", "archaeology-" + uuid()); m_db.setDatabaseName(path);
    try {
        if (!m_db.open()) fail("No se pudo abrir la base local: " + m_db.lastError().text());
        sql(m_db, "PRAGMA foreign_keys=ON"); sql(m_db, "PRAGMA busy_timeout=3000");
        if (!present) {
            begin(m_db);
            try {
                sql(m_db, "CREATE TABLE project(id TEXT PRIMARY KEY, metadata TEXT NOT NULL)");
                sql(m_db, "CREATE TABLE records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,parent_id TEXT REFERENCES records(id),original_id TEXT NOT NULL,payload TEXT NOT NULL,revision INTEGER NOT NULL CHECK(revision>0))");
                sql(m_db, "CREATE UNIQUE INDEX record_identity ON records(kind,COALESCE(parent_id,''),original_id)");
                sql(m_db, "CREATE TABLE record_links(record_id TEXT NOT NULL REFERENCES records(id),target_id TEXT NOT NULL REFERENCES records(id),PRIMARY KEY(record_id,target_id),CHECK(record_id<>target_id))");
                sql(m_db, "CREATE TABLE history(sequence INTEGER PRIMARY KEY,record_id TEXT NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL,actor TEXT NOT NULL,reason TEXT NOT NULL,changed_at TEXT NOT NULL)");
                const auto id = uuid(), date = stamp();
                QVariantMap meta{{"id", id}, {"name", name.trimmed()}, {"responsible", responsible.trimmed()}, {"timeZone", DefaultTimeZone}, {"demo", false}, {"schemaVersion", ProjectSchemaVersion}, {"revision", 1}, {"createdAt", date}, {"updatedAt", date}, {"updatedBy", responsible.trimmed()}};
                sql(m_db, "INSERT INTO project VALUES(?,?)", {id, encode(meta)});
                audit(m_db, id, {}, meta, responsible, "Creación del proyecto");
                // Un proyecto nuevo nace con el esquema vigente, sin copias de migración.
                applyMigrationStatements(m_db, 1);
                sql(m_db, QString("PRAGMA application_id=%1").arg(ApplicationId));
                sql(m_db, QString("PRAGMA user_version=%1").arg(ProjectSchemaVersion)); commit(m_db);
            } catch (...) { rollback(m_db); throw; }
        }
        auto version = sql(m_db, "PRAGMA user_version"); version.next(); const int schema = version.value(0).toInt(); version.finish();
        auto appId = sql(m_db, "PRAGMA application_id"); appId.next(); const int identity = appId.value(0).toInt(); appId.finish();
        if (identity != ApplicationId || schema < 1) fail("La versión o identidad de la base no es compatible; se conservaron sus datos.");
        if (schema > ProjectSchemaVersion) fail("El proyecto pertenece a una versión más reciente de ArchaeoHub; se conservaron sus datos sin cambios.");
        checkDatabase(m_db);
        if (schema < ProjectSchemaVersion) migrate(schema);
        sql(m_db, "PRAGMA journal_mode=WAL"); sql(m_db, "PRAGMA synchronous=FULL");
        if (!QDir().mkpath(QDir(m_directory).filePath("attachments"))) fail("No se pudo preparar la carpeta de adjuntos.");
    } catch (...) { closeDatabase(m_db); throw; }
}
ProjectStore::~ProjectStore() { closeDatabase(m_db); }
void ProjectStore::migrate(int from) {
    // Antes de migrar se conserva una instantánea verificable de la versión anterior.
    const auto folder = QDir(m_directory).filePath("migrations");
    if (!QDir().mkpath(folder)) fail("No se pudo preparar la carpeta de copias previas a la migración.");
    const auto copy = QDir(folder).filePath(QStringLiteral("project-v%1-%2.sqlite").arg(from)
        .arg(QDateTime::currentDateTimeUtc().toString("yyyyMMddTHHmmsszzzZ")));
    if (QFileInfo::exists(copy)) fail("Ya existe una copia previa con el mismo nombre; vuelva a intentarlo.");
    snapshot(m_db, copy);
    {
        auto connection = QSqlDatabase::addDatabase("QSQLITE", "archaeology-migration-" + uuid());
        connection.setConnectOptions("QSQLITE_OPEN_READONLY"); connection.setDatabaseName(copy);
        try { if (!connection.open()) fail("No se pudo comprobar la copia previa a la migración."); checkDatabase(connection); }
        catch (...) { closeDatabase(connection); throw; } closeDatabase(connection);
    }
    Transaction transaction(m_db, m_transactionDepth, m_transactionLost);
    QStringList applied;
    for (const auto &step : migrations())
        if (step.to > from) { for (const auto &statement : step.statements) sql(m_db, statement); applied << QString::fromUtf8(step.description); }
    const auto old = project(); auto updated = old;
    updated["schemaVersion"] = ProjectSchemaVersion; updated["revision"] = old.value("revision").toInt() + 1; updated["updatedAt"] = stamp();
    sql(m_db, "UPDATE project SET metadata=? WHERE id=?", {encode(updated), old.value("id")});
    audit(m_db, old.value("id").toString(), old, updated, "ArchaeoHub",
          QStringLiteral("Migración del esquema %1 a %2: %3. Copia previa: migrations/%4")
              .arg(from).arg(ProjectSchemaVersion).arg(applied.join("; "), QFileInfo(copy).fileName()));
    sql(m_db, QString("PRAGMA user_version=%1").arg(ProjectSchemaVersion));
    transaction.commit();
    checkDatabase(m_db);
}
QString ProjectStore::directory() const { return m_directory; }
QVariantMap ProjectStore::project() const { auto query = sql(m_db, "SELECT metadata FROM project"); if (!query.next()) fail("No se encontró la ficha del proyecto."); return row(query); }
void ProjectStore::updateProject(const QVariantMap &changes, const QString &actor, const QString &reason) {
    requireActor(actor, reason); Transaction transaction(m_db, m_transactionDepth, m_transactionLost);
    {
        const auto old = project(); auto updated = old;
        if (changes.value("revision").toInt() != old.value("revision").toInt()) fail("El proyecto cambió desde su lectura. Actualice la ficha antes de guardar.");
        for (const auto &key : {QString("name"), QString("responsible"), QString("timeZone"), QString("demo")}) if (changes.contains(key)) updated[key] = changes.value(key);
        if (updated.value("name").toString().trimmed().isEmpty() || updated.value("responsible").toString().trimmed().isEmpty()) fail("El nombre y responsable del proyecto son obligatorios.");
        if (!QTimeZone(updated.value("timeZone").toString().toUtf8()).isValid()) fail("La zona horaria indicada no es válida.");
        updated["revision"] = old.value("revision").toInt() + 1; updated["updatedAt"] = stamp(); updated["updatedBy"] = actor.trimmed();
        sql(m_db, "UPDATE project SET metadata=? WHERE id=?", {encode(updated), old.value("id")}); audit(m_db, old.value("id").toString(), old, updated, actor, reason); transaction.commit();
    }
}
QVariantList ProjectStore::records(const QString &kind, const QString &parentId) const {
    QVariantList result, values; QString statement = "SELECT payload FROM records WHERE 1=1";
    if (!kind.isEmpty()) { statement += " AND kind=?"; values << kind; }
    if (!parentId.isEmpty()) { statement += " AND parent_id=?"; values << parentId; }
    auto query = sql(m_db, statement + " ORDER BY kind,original_id,id", values); while (query.next()) result << row(query); return result;
}
namespace {
// Escapa comodines de LIKE para que la búsqueda trate el texto literalmente.
QString likePattern(const QString &text) {
    QString escaped = text; escaped.replace('\\', "\\\\").replace('%', "\\%").replace('_', "\\_");
    return '%' + escaped + '%';
}
}
QVariantMap ProjectStore::recordPage(const QVariantMap &filter, int offset, int limit) const {
    if (offset < 0 || limit < 1 || limit > 5000) fail("La página de registros solicitada no es válida.");
    QString where = " WHERE 1=1"; QVariantList values;
    const auto kind = filter.value("kind").toString(), work = filter.value("workState").toString();
    const auto review = filter.value("reviewState").toString(), parent = filter.value("parentId").toString();
    const auto search = filter.value("search").toString().trimmed();
    if (!kind.isEmpty()) { where += " AND kind=?"; values << kind; }
    const auto kindList = filter.value("kinds").toStringList();
    if (!kindList.isEmpty()) {
        QStringList marks; for (const auto &entry : kindList) { marks << "?"; values << entry; }
        where += " AND kind IN (" + marks.join(',') + ")";
    }
    const auto excluded = filter.value("excludeId").toString();
    if (!excluded.isEmpty()) { where += " AND id<>?"; values << excluded; }
    if (!parent.isEmpty()) { where += " AND parent_id=?"; values << parent; }
    if (!work.isEmpty()) { where += " AND json_extract(payload,'$.workState')=?"; values << work; }
    if (!review.isEmpty()) { where += " AND json_extract(payload,'$.reviewState')=?"; values << review; }
    if (!search.isEmpty()) {
        // LIKE de SQLite ignora mayúsculas sólo en ASCII; se busca también el texto tal cual.
        where += " AND (original_id LIKE ? ESCAPE '\\' OR COALESCE(json_extract(payload,'$.title'),'') LIKE ? ESCAPE '\\' OR kind LIKE ? ESCAPE '\\')";
    }
    auto bind = [&](const QString &statement) {
        QSqlQuery query(m_db);
        if (!query.prepare(statement)) fail("No se pudo preparar la consulta: " + query.lastError().text());
        int index = 0; for (const auto &value : values) query.bindValue(index++, value);
        if (!search.isEmpty()) for (int i = 0; i < 3; ++i) query.bindValue(index++, likePattern(search));
        if (!query.exec()) fail("No se pudo consultar el proyecto: " + query.lastError().text());
        return query;
    };
    QVariantMap result;
    auto count = bind("SELECT COUNT(*) FROM records" + where); count.next();
    const int total = count.value(0).toInt(); count.finish();
    QVariantList rows;
    auto page = bind("SELECT payload FROM records" + where + QString(" ORDER BY kind,original_id,id LIMIT %1 OFFSET %2").arg(limit).arg(offset));
    while (page.next()) rows << row(page);
    result["rows"] = rows; result["total"] = total; result["offset"] = offset; result["limit"] = limit;
    return result;
}
QVariantMap ProjectStore::recordCounts() const {
    QVariantMap work, review, kinds; int total = 0;
    for (const auto &state : WorkStates) work[state] = 0;
    for (const auto &state : ReviewStates) review[state] = 0;
    for (const auto &kind : RecordKinds) kinds[kind] = 0;
    auto query = sql(m_db, "SELECT kind,json_extract(payload,'$.workState'),json_extract(payload,'$.reviewState'),COUNT(*) FROM records GROUP BY 1,2,3");
    while (query.next()) {
        const int n = query.value(3).toInt(); total += n;
        for (auto [map, value] : {std::pair{&kinds, query.value(0)}, std::pair{&work, query.value(1)}, std::pair{&review, query.value(2)}})
            (*map)[value.toString()] = (*map).value(value.toString()).toInt() + n;
    }
    return {{"total", total}, {"workState", work}, {"reviewState", review}, {"kind", kinds}};
}
QVariantList ProjectStore::recordReferences(const QStringList &kinds) const {
    QVariantList result; if (kinds.isEmpty()) return result;
    QStringList marks; QVariantList values;
    for (const auto &kind : kinds) { marks << "?"; values << kind; }
    auto query = sql(m_db, "SELECT id,kind,COALESCE(parent_id,''),original_id,COALESCE(json_extract(payload,'$.title'),''),"
                           "json_extract(payload,'$.data.path'),json_extract(payload,'$.data.managed') FROM records WHERE kind IN ("
                           + marks.join(',') + ") ORDER BY kind,original_id,id", values);
    while (query.next()) {
        QVariantMap item{{"id", query.value(0)}, {"kind", query.value(1)}, {"parentId", query.value(2)}, {"originalId", query.value(3)}, {"title", query.value(4)}};
        if (item.value("kind") == "medium") item["data"] = QVariantMap{{"path", query.value(5)}, {"managed", query.value(6).toInt() != 0}};
        result << item;
    }
    return result;
}
QVariantList ProjectStore::mapPoints() const {
    QVariantList result;
    // json_type distingue números de textos; los textos no se dibujan como coordenadas.
    auto query = sql(m_db, "SELECT id,original_id,json_extract(payload,'$.data.longitude'),json_extract(payload,'$.data.latitude') FROM records "
                           "WHERE kind='pit' AND json_type(payload,'$.data.longitude') IN ('integer','real') AND json_type(payload,'$.data.latitude') IN ('integer','real') ORDER BY original_id,id");
    while (query.next()) result << QVariantMap{{"id", query.value(0)}, {"name", query.value(1)}, {"longitude", query.value(2).toDouble()}, {"latitude", query.value(3).toDouble()}};
    return result;
}
QVariantMap ProjectStore::record(const QString &id) const { auto query = sql(m_db, "SELECT payload FROM records WHERE id=?", {id}); return query.next() ? row(query) : QVariantMap{}; }
QString ProjectStore::saveRecord(const QVariantMap &input, const QString &actor, const QString &reason) {
    requireActor(actor, reason); Transaction transaction(m_db, m_transactionDepth, m_transactionLost);
    {
        const auto suppliedId = input.value("id").toString(); const auto old = suppliedId.isEmpty() ? QVariantMap{} : record(suppliedId);
        if (!suppliedId.isEmpty() && old.isEmpty()) fail("El registro solicitado no existe.");
        auto value = old; for (auto it = input.begin(); it != input.end(); ++it) value[it.key()] = it.value();
        const QString kind = value.value("kind").toString(), parent = value.value("parentId").toString();
        if (!RecordKinds.contains(kind)) fail("Tipo de registro no reconocido.");
        if (value.value("originalId").metaType().id() != QMetaType::QString || value.value("originalId").toString().isEmpty()) fail("El identificador original es obligatorio y debe ser texto.");
        if (!old.isEmpty() && input.value("revision").toInt() != old.value("revision").toInt()) fail("El registro cambió desde su lectura. Actualice la ficha antes de guardar.");
        if (!old.isEmpty() && kind != old.value("kind").toString()) fail("No se puede cambiar el tipo de un registro existente.");
        const auto parentRecord = parent.isEmpty() ? QVariantMap{} : record(parent);
        if (!parent.isEmpty() && parentRecord.isEmpty()) fail("El pozo o contexto padre no existe en este proyecto.");
        if (parent == suppliedId && !parent.isEmpty()) fail("Un registro no puede ser su propio padre.");
        if (kind == "pit" && !parent.isEmpty()) fail("Un pozo debe pertenecer directamente al proyecto.");
        const auto parentKind = parentRecord.value("kind").toString();
        if (kind == "context" && parentKind != "pit") fail("Un contexto o nivel requiere un pozo padre.");
        if (QStringList{"observation", "material", "sample"}.contains(kind) && parentKind != "pit" && parentKind != "context") fail("El registro requiere un pozo o contexto padre.");
        for (QString ancestor = parent; !ancestor.isEmpty();) { if (ancestor == suppliedId) fail("La relación padre produciría un ciclo."); ancestor = record(ancestor).value("parentId").toString(); }
        const auto work = value.value("workState", "planned").toString(), review = value.value("reviewState", "pending").toString();
        if (!WorkStates.contains(work) || !ReviewStates.contains(review)) fail("Estado arqueológico o de revisión no reconocido.");
        if (value.contains("data") && value.value("data").isValid() && !value.value("data").isNull()
            && value.value("data").metaType().id() != QMetaType::QVariantMap) fail("Los datos del registro deben ser un objeto de campos y valores.");
        auto data = value.value("data").toMap();
        const auto oldData = old.value("data").toMap();
        const QString transformationKey = "coordinateTransformation";
        const auto transformation = data.value(transformationKey);
        const bool coordinatesChanged = data.value("longitude") != oldData.value("longitude")
            || data.value("latitude") != oldData.value("latitude")
            || data.value("sourceCrs") != oldData.value("sourceCrs");
        if (coordinatesChanged && transformation == oldData.value(transformationKey)) {
            // El historial conserva la transformación asociada a la posición anterior.
            data.remove(transformationKey);
        }
        validateData(data);
        if (exists(data, transformationKey)) {
            const auto provenance = data.value(transformationKey).toMap();
            if (!exists(data, "longitude") || !exists(provenance, "longitude") || !exists(provenance, "latitude")
                || provenance.value("sourceCrs") != data.value("sourceCrs")
                || number(provenance, "longitude") != number(data, "longitude")
                || number(provenance, "latitude") != number(data, "latitude"))
                fail("La transformación debe corresponder a las coordenadas originales del registro.");
        }
        if (data.value("origin").toString() == "automatic") {
            const auto source = data.value("source");
            if (source.toString().trimmed().isEmpty() && source.toMap().isEmpty()) fail("Una propuesta automática requiere procedencia explícita.");
            if (review == "validated") {
                if (data.value("humanReviewed").metaType().id() != QMetaType::Bool || !data.value("humanReviewed").toBool()) fail("La validación de una propuesta automática requiere revisión humana explícita.");
                if (kind == "transcript" && data.value("text").toString().trimmed().isEmpty()) fail("La transcripción validada requiere texto revisado por una persona.");
            }
        }
        const auto id = old.isEmpty() ? uuid() : suppliedId, date = stamp();
        QStringList links = value.value("links").toStringList(); links.removeDuplicates();
        for (const auto &link : links) if (link == id || record(link).isEmpty()) fail("Un vínculo no existe en el proyecto o se refiere al mismo registro.");
        value["id"] = id; value["kind"] = kind; value["parentId"] = parent; value["workState"] = work; value["reviewState"] = review;
        value["data"] = data; value["links"] = links; value["revision"] = old.value("revision").toInt() + 1;
        value["projectId"] = project().value("id"); value["createdAt"] = old.isEmpty() ? date : old.value("createdAt");
        value["createdBy"] = old.isEmpty() ? actor.trimmed() : old.value("createdBy"); value["updatedAt"] = date; value["updatedBy"] = actor.trimmed();
        if (review == "validated") {
            const bool keepReview = !input.contains("reviewState") && old.value("reviewState") == "validated";
            value["validatedBy"] = keepReview ? old.value("validatedBy") : QVariant(actor.trimmed());
            value["validatedAt"] = keepReview ? old.value("validatedAt") : QVariant(date);
        }
        else { value.remove("validatedBy"); value.remove("validatedAt"); }
        QVariant parentValue = parent.isEmpty() ? QVariant(QMetaType::fromType<QString>()) : QVariant(parent);
        sql(m_db, "INSERT INTO records(id,kind,parent_id,original_id,payload,revision) VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET parent_id=excluded.parent_id,original_id=excluded.original_id,payload=excluded.payload,revision=excluded.revision",
            {id, kind, parentValue, value.value("originalId"), encode(value), value.value("revision")});
        sql(m_db, "DELETE FROM record_links WHERE record_id=?", {id});
        for (const auto &link : links) sql(m_db, "INSERT INTO record_links VALUES(?,?)", {id, link});
        audit(m_db, id, old, value, actor, reason); transaction.commit(); return id;
    }
}
QVariantList ProjectStore::history(const QString &recordId) const {
    QVariantList result; auto query = sql(m_db, "SELECT sequence,record_id,before_json,after_json,actor,reason,changed_at FROM history" + QString(recordId.isEmpty() ? "" : " WHERE record_id=?") + " ORDER BY sequence", recordId.isEmpty() ? QVariantList{} : QVariantList{recordId});
    while (query.next()) { result << QVariantMap{{"sequence", query.value(0)}, {"recordId", query.value(1)}, {"before", decode(query.value(2))}, {"after", decode(query.value(3))}, {"actor", query.value(4)}, {"reason", query.value(5)}, {"changedAt", query.value(6)}}; } return result;
}
QVariantMap ProjectStore::importRows(const QString &kind, const QVariantList &rows, const QString &policy, const QString &actor) {
    requireActor(actor, "Importación");
    if (!QStringList{"reject", "skip", "update"}.contains(policy)) fail("Seleccione una resolución de conflictos: reject, skip o update.");
    QVariantList accepted, rejected, pending; int index = 0;
    // Una sola transacción para toda la tabla: cada fila usa su propio SAVEPOINT.
    // Si la aplicación se interrumpe, no queda una importación a medias.
    Transaction transaction(m_db, m_transactionDepth, m_transactionLost);
    for (const auto &entry : rows) {
        ++index; auto incoming = entry.toMap(); incoming["kind"] = kind;
        const int sourceRow = incoming.value("_row", index).toInt();
        try {
            if (!incoming.value("importError").toString().isEmpty()) fail(incoming.value("importError").toString());
            const auto parent = incoming.value("parentId").toString();
            const auto originalId = incoming.value("originalId");
            if (originalId.metaType().id() != QMetaType::QString || originalId.toString().isEmpty())
                fail("El identificador original es obligatorio y debe ser texto.");
            // Una fila de raíz puede llegar con un QString nulo, que SQLite recibe como NULL.
            auto duplicate = sql(m_db, "SELECT payload FROM records WHERE kind=? AND COALESCE(parent_id,'')=COALESCE(?,'') AND original_id=?", {kind, parent, originalId});
            const auto old = duplicate.next() ? row(duplicate) : QVariantMap{}; duplicate.finish();
            if (!old.isEmpty()) {
                if (policy == "skip") { pending << QVariantMap{{"row", sourceRow}, {"reason", "Duplicado omitido; el registro existente se conserva."}, {"record", old}}; continue; }
                if (policy == "reject") { rejected << QVariantMap{{"row", sourceRow}, {"reason", "Identificador duplicado en el mismo contexto."}, {"record", incoming}}; continue; }
                incoming["id"] = old.value("id"); incoming["revision"] = old.value("revision");
                const auto previousData = old.value("data").toMap();
                auto mergedData = previousData;
                const auto inputData = incoming.value("data");
                if (inputData.isValid() && !inputData.isNull() && inputData.metaType().id() != QMetaType::QVariantMap)
                    fail("Los datos del registro deben ser un objeto de campos y valores.");
                const auto importedData = inputData.toMap();
                for (auto it = importedData.begin(); it != importedData.end(); ++it) mergedData[it.key()] = it.value();
                if (old.value("reviewState") == "validated" && !incoming.contains("reviewState")) {
                    auto previousContent = previousData;
                    auto importedContent = mergedData;
                    previousContent.remove("source");
                    importedContent.remove("source");
                    const bool titleChanged = incoming.contains("title") && incoming.value("title") != old.value("title");
                    if (titleChanged || encode(previousContent) != encode(importedContent)) {
                        // La validación anterior corresponde a la ficha que queda en el historial.
                        incoming["reviewState"] = "pending";
                        mergedData.remove("humanReviewed");
                    }
                }
                incoming["data"] = mergedData;
            } else { incoming.remove("id"); incoming.remove("revision"); }
            incoming.remove("importError"); incoming.remove("_row");
            const auto id = saveRecord(incoming, actor, old.isEmpty() ? "Importación de fila" : "Actualización de conflicto autorizada en importación");
            accepted << QVariantMap{{"row", sourceRow}, {"record", record(id)}};
        } catch (const std::exception &error) {
            // Si la transacción se perdió, el resto de filas no tiene nada fiable que
            // intentar: se detiene la importación en lugar de rechazarlas una por una.
            if (m_transactionLost) throw;
            rejected << QVariantMap{{"row", sourceRow}, {"reason", QString::fromUtf8(error.what())}, {"record", incoming}};
        }
    }
    transaction.commit();
    return {{"accepted", accepted}, {"rejected", rejected}, {"pending", pending}, {"acceptedCount", accepted.size()}, {"rejectedCount", rejected.size()}, {"pendingCount", pending.size()}};
}
QVariantMap ProjectStore::summary() const {
    // Se agrupa en listas locales para evitar copiar cada lista en cada registro.
    QVariantMap result; const auto all = records(); result["total"] = all.size();
    QHash<QString, QVariantList> groups;
    for (const auto &state : WorkStates + ReviewStates) groups[state];
    for (const auto &item : all) {
        const auto record = item.toMap();
        for (const auto &key : {QStringLiteral("workState"), QStringLiteral("reviewState")}) groups[record.value(key).toString()].append(item);
    }
    QVariantMap evidence; evidence["total"] = all;
    for (auto it = groups.cbegin(); it != groups.cend(); ++it) { result[it.key()] = it.value().size(); evidence[it.key()] = it.value(); }
    result["records"] = evidence; return result;
}
QString ProjectStore::attachFile(const QString &parentId, const QString &path, bool managed, const QString &actor) {
    requireActor(actor, "Adjunto"); const QFileInfo source(path);
    if (!source.isFile() || source.isSymLink()) fail("Seleccione un archivo existente; no se admiten enlaces simbólicos administrados.");
    QString stored = source.absoluteFilePath(), copied;
    const auto hash = digest(stored);
    if (managed) {
        const auto relative = QString("attachments/%1/%2").arg(uuid(), source.fileName()); copied = QDir(m_directory).filePath(relative); copyFile(stored, copied);
        if (digest(copied) != hash) { QFile::remove(copied); fail("La copia del adjunto no coincide con el original."); } stored = relative;
    }
    try { return saveRecord({{"kind", "medium"}, {"originalId", uuid()}, {"parentId", parentId}, {"title", source.fileName()}, {"data", QVariantMap{{"path", stored}, {"managed", managed}, {"sha256", hash}, {"source", source.absoluteFilePath()}, {"origin", "original"}, {"size", source.size()}}}}, actor, "Archivo adjuntado al proyecto"); }
    catch (...) { if (!copied.isEmpty()) QFile::remove(copied); throw; }
}
QVariantList ProjectStore::mediaLinks() const {
    QVariantList result;
    for (const auto &entry : records("medium")) { auto medium = entry.toMap(); const auto data = medium.value("data").toMap();
        const bool managed = data.value("managed").toBool(); const auto stored = data.value("path").toString(); const auto resolved = managed ? QDir(m_directory).filePath(stored) : stored;
        medium["resolvedPath"] = resolved; medium["exists"] = QFileInfo(resolved).isFile() && (!managed || inside(m_directory, QFileInfo(resolved).canonicalFilePath())); result << medium;
    } return result;
}
void ProjectStore::relocateMedia(const QString &id, const QString &path, const QString &actor) {
    auto medium = record(id); if (medium.value("kind") != "medium") fail("El registro no es un medio adjunto.");
    auto data = medium.value("data").toMap(); const QFileInfo file(path);
    if (!file.isFile()) fail("La nueva ubicación no contiene un archivo.");
    const auto hash = digest(path);
    if (!data.value("sha256").toString().isEmpty() && hash != data.value("sha256").toString()) fail("El archivo seleccionado no coincide con la huella del medio original.");
    const bool managed = data.value("managed").toBool();
    if (managed) { if (!inside(m_directory, file.canonicalFilePath())) fail("Para un adjunto administrado seleccione un archivo dentro de la carpeta del proyecto."); data["path"] = QDir(m_directory).relativeFilePath(file.canonicalFilePath()); }
    else data["path"] = file.absoluteFilePath();
    data["sha256"] = hash; medium["data"] = data; saveRecord(medium, actor, "Localización de archivo movido, comprobada por SHA-256");
}
void ProjectStore::backup(const QString &destination) const {
    const auto target = QFileInfo(destination).absoluteFilePath();
    if (QFileInfo::exists(target) || inside(m_directory, target)) fail("Seleccione una carpeta nueva fuera del proyecto para el respaldo.");
    QLockFile tasksLock(QDir(m_directory).filePath("tasks.lock")); tasksLock.setStaleLockTime(0);
    if (!tasksLock.tryLock()) fail("Cierre el servicio de tareas antes de respaldar. Si hay un lote activo, solicite su cancelación y espere su finalización.");
    const auto stage = target + ".partial-" + uuid(); if (!QDir().mkpath(stage)) fail("No se pudo crear el respaldo.");
    try {
        snapshot(m_db, QDir(stage).filePath("project.sqlite"));
        const auto tasks = QDir(m_directory).filePath("tasks.sqlite");
        if (QFileInfo::exists(tasks)) {
            auto connection = QSqlDatabase::addDatabase("QSQLITE", "archaeology-backup-" + uuid()); connection.setDatabaseName(tasks);
            try { if (!connection.open()) fail("No se pudo respaldar la base de tareas."); sql(connection, "PRAGMA busy_timeout=3000"); checkDatabase(connection); snapshot(connection, QDir(stage).filePath("tasks.sqlite")); }
            catch (...) { closeDatabase(connection); throw; } closeDatabase(connection);
        }
        copyAttachments(QDir(m_directory).filePath("attachments"), QDir(stage).filePath("attachments"));
        writeManifest(stage); verifyManifest(stage); if (!QDir().rename(stage, target)) fail("No se pudo finalizar el respaldo; revise la carpeta parcial.");
    } catch (...) { /* El directorio parcial se conserva para inspección; no se publica como respaldo completo. */ throw; }
}
void ProjectStore::restore(const QString &backupDirectory, const QString &destination) {
    const auto source = QFileInfo(backupDirectory).absoluteFilePath(), target = QFileInfo(destination).absoluteFilePath();
    if (QFileInfo::exists(target) || inside(source, target)) fail("La restauración requiere una carpeta nueva fuera del respaldo.");
    verifyManifest(source);
    const auto stage = target + ".partial-" + uuid(); if (!QDir().mkpath(stage)) fail("No se pudo preparar la restauración.");
    copyFile(QDir(source).filePath("project.sqlite"), QDir(stage).filePath("project.sqlite"));
    if (QFileInfo::exists(QDir(source).filePath("tasks.sqlite"))) copyFile(QDir(source).filePath("tasks.sqlite"), QDir(stage).filePath("tasks.sqlite"));
    copyAttachments(QDir(source).filePath("attachments"), QDir(stage).filePath("attachments"));
    { ProjectStore validation(stage); checkDatabase(validation.m_db); }
    const auto tasks = QDir(stage).filePath("tasks.sqlite");
    if (QFileInfo::exists(tasks)) {
        auto connection = QSqlDatabase::addDatabase("QSQLITE", "archaeology-restore-" + uuid());
        connection.setConnectOptions("QSQLITE_OPEN_READONLY"); connection.setDatabaseName(tasks);
        try { if (!connection.open()) fail("No se pudo comprobar la base de tareas restaurada."); checkDatabase(connection); }
        catch (...) { closeDatabase(connection); throw; } closeDatabase(connection);
    }
    if (!QDir().rename(stage, target)) fail("No se pudo finalizar la restauración; el proyecto original y el respaldo se conservan.");
}
}
