#include "GisService.h"
#include <proj.h>
#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLibrary>
#include <QElapsedTimer>
#include <QProcess>
#include <QProcessEnvironment>
#include <QTemporaryDir>
#include <QSaveFile>
#include <QUuid>
#include <cmath>
#include <functional>
#include <memory>
#include <stdexcept>
#include <type_traits>
#ifdef Q_OS_WIN
#include <qt_windows.h>
#endif

namespace workbench::archaeology {
namespace {
[[noreturn]] void fail(const QString &message) { throw std::runtime_error(message.toUtf8().constData()); }
QString from(const char *value) { return value ? QString::fromUtf8(value) : QString(); }
QString engineDirectory() { return QDir(QCoreApplication::applicationDirPath()).filePath("modules/coordinates/engine"); }
QString projDataDirectory() {
    const QString configured = qEnvironmentVariable("ARCHAEOHUB_PROJ_DATA", qEnvironmentVariable("PROJ_DATA"));
    const QString path = configured.isEmpty() ? QDir(engineDirectory()).filePath("data") : configured;
    if (!QFileInfo::exists(QDir(path).filePath("proj.db"))) fail("No se encontró proj.db. Configure ARCHAEOHUB_PROJ_DATA o instale los recursos geográficos.");
    return QFileInfo(path).absoluteFilePath();
}
QString projLibraryPath() {
    const QString configured = qEnvironmentVariable("ARCHAEOHUB_PROJ_LIBRARY");
    if (!configured.isEmpty()) return configured;
    QFile configuration(QDir(engineDirectory()).filePath("engine.json"));
    if (configuration.open(QIODevice::ReadOnly)) {
        const QString name = QJsonDocument::fromJson(configuration.read(4096)).object().value("library").toString();
        if (!name.isEmpty() && QFileInfo(name).fileName() == name && !name.contains(':')) return QDir(engineDirectory()).filePath(name);
    }
    for (const auto &base : {engineDirectory(), QCoreApplication::applicationDirPath()}) {
        const auto candidates = QDir(base).entryList({"proj*.dll", "libproj.so*", "libproj*.dylib"}, QDir::Files, QDir::Name);
        if (!candidates.isEmpty()) return QDir(base).filePath(candidates.first());
    }
    fail("No se encontró el motor PROJ. Configure ARCHAEOHUB_PROJ_LIBRARY o instale el motor de coordenadas.");
}
class ProjApi {
public:
#ifdef Q_OS_WIN
    struct LibraryDeleter {
        void operator()(HMODULE module) const noexcept { if (module) FreeLibrary(module); }
    };
    std::unique_ptr<std::remove_pointer_t<HMODULE>, LibraryDeleter> library;
#else
    QLibrary library;
#endif
#define DECLARE_PROJ(name) decltype(&::name) name = nullptr;
    DECLARE_PROJ(proj_context_create) DECLARE_PROJ(proj_context_destroy)
    DECLARE_PROJ(proj_context_set_search_paths) DECLARE_PROJ(proj_context_set_enable_network)
    DECLARE_PROJ(proj_create) DECLARE_PROJ(proj_destroy) DECLARE_PROJ(proj_get_area_of_use)
    DECLARE_PROJ(proj_create_crs_to_crs_from_pj) DECLARE_PROJ(proj_normalize_for_visualization)
    DECLARE_PROJ(proj_trans) DECLARE_PROJ(proj_errno) DECLARE_PROJ(proj_trans_get_last_used_operation)
    DECLARE_PROJ(proj_get_name) DECLARE_PROJ(proj_coordoperation_get_accuracy)
    DECLARE_PROJ(proj_as_proj_string) DECLARE_PROJ(proj_as_wkt) DECLARE_PROJ(proj_info)
    DECLARE_PROJ(proj_context_get_database_metadata) DECLARE_PROJ(proj_coordoperation_has_ballpark_transformation)
    DECLARE_PROJ(proj_log_func)
#undef DECLARE_PROJ
    ProjApi() {
        const auto path = QFileInfo(projLibraryPath()).absoluteFilePath();
#ifdef Q_OS_WIN
        // Busca las dependencias primero en la carpeta del motor y después en System32.
        const auto nativePath = QDir::toNativeSeparators(path);
        library.reset(LoadLibraryExW(reinterpret_cast<LPCWSTR>(nativePath.utf16()), nullptr,
                                    LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32));
        if (!library) fail("No se pudo cargar PROJ desde " + path + ". Código de Windows: " + QString::number(GetLastError()));
        const auto resolve = [this](const char *symbol) { return GetProcAddress(library.get(), symbol); };
#else
        library.setFileName(path);
        library.setLoadHints(QLibrary::PreventUnloadHint);
        if (!library.load()) fail("No se pudo cargar PROJ: " + library.errorString());
        const auto resolve = [this](const char *symbol) { return library.resolve(symbol); };
#endif
#define LOAD_PROJ(name) name = reinterpret_cast<decltype(name)>(resolve(#name)); if (!name) fail("La versión de PROJ no ofrece " #name ".");
        LOAD_PROJ(proj_context_create) LOAD_PROJ(proj_context_destroy)
        LOAD_PROJ(proj_context_set_search_paths) LOAD_PROJ(proj_context_set_enable_network)
        LOAD_PROJ(proj_create) LOAD_PROJ(proj_destroy) LOAD_PROJ(proj_get_area_of_use)
        LOAD_PROJ(proj_create_crs_to_crs_from_pj) LOAD_PROJ(proj_normalize_for_visualization)
        LOAD_PROJ(proj_trans) LOAD_PROJ(proj_errno) LOAD_PROJ(proj_trans_get_last_used_operation)
        LOAD_PROJ(proj_get_name) LOAD_PROJ(proj_coordoperation_get_accuracy)
        LOAD_PROJ(proj_as_proj_string) LOAD_PROJ(proj_as_wkt) LOAD_PROJ(proj_info)
        LOAD_PROJ(proj_context_get_database_metadata) LOAD_PROJ(proj_coordoperation_has_ballpark_transformation)
        LOAD_PROJ(proj_log_func)
#undef LOAD_PROJ
        const auto version = proj_info();
        if (version.major != 9 || version.minor < 2) fail("Se requiere PROJ 9.2 o posterior de la serie 9.");
    }
};
QString ogrProgram(const QString &tool, const char *overrideName) {
    const QString configured = qEnvironmentVariable(overrideName);
    QString file = tool;
#ifdef Q_OS_WIN
    file += ".exe";
#endif
    const auto bundled = QDir(QCoreApplication::applicationDirPath()).filePath("modules/gis/engine/" + file);
    const auto legacyLibrary = qEnvironmentVariable("ARCHAEOHUB_GDAL_LIBRARY");
    const auto legacyProgram = legacyLibrary.isEmpty() ? QString() : QDir(QFileInfo(legacyLibrary).absolutePath()).filePath(file);
    const QString path = !configured.isEmpty() ? configured : QFileInfo(bundled).isFile() ? bundled : legacyProgram;
    if (!QFileInfo(path).isFile()) fail("No se encontró " + file + ". Instale el componente SIG o configure " + QString::fromLatin1(overrideName) + ".");
    return QFileInfo(path).absoluteFilePath();
}

QByteArray runOgr(const QString &program, const QStringList &arguments, int timeout = 60000) {
    // GDAL se ejecuta en un proceso propio para separar DLL incompatibles con las de Qt.
    const auto directory = QFileInfo(program).absolutePath();
    const auto systemRoot = qEnvironmentVariable("SystemRoot");
    QProcessEnvironment environment;
    for (const auto *name : {"SystemRoot", "WINDIR", "TEMP", "TMP", "TMPDIR"}) {
        if (qEnvironmentVariableIsSet(name)) environment.insert(QString::fromLatin1(name), qEnvironmentVariable(name));
    }
    QStringList searchPaths{directory};
#ifdef Q_OS_WIN
    if (!systemRoot.isEmpty()) searchPaths << QDir(systemRoot).filePath("System32") << systemRoot;
#endif
    environment.insert("PATH", searchPaths.join(QDir::listSeparator()));
    environment.insert("PROJ_DATA", projDataDirectory());
    environment.insert("PROJ_NETWORK", "OFF");
    environment.insert("GDAL_DRIVER_PATH", "disable");
    environment.insert("OGR_SQLITE_JOURNAL", "DELETE");
    const auto gdalData = QDir(directory).filePath("data");
    if (QFileInfo(gdalData).isDir()) environment.insert("GDAL_DATA", gdalData);
    QProcess process;
    process.setProgram(program);
    process.setArguments(arguments);
    process.setProcessEnvironment(environment);
    process.setWorkingDirectory(directory);
#ifdef Q_OS_WIN
    process.setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments *args) { args->flags |= CREATE_NO_WINDOW; });
#endif
    QElapsedTimer timer; timer.start();
    process.start(QIODevice::ReadOnly);
    if (!process.waitForStarted(qMin(timeout, 5000))) fail("No se pudo iniciar GDAL: " + process.errorString());
    QByteArray output, errors;
    do {
        const auto remaining = timeout - timer.elapsed();
        if (remaining <= 0) { process.kill(); process.waitForFinished(3000); fail("GDAL superó el tiempo permitido. Divida la capa e inténtelo de nuevo."); }
        process.waitForReadyRead(int(qMin<qint64>(remaining, 250)));
        output += process.readAllStandardOutput();
        const auto chunk = process.readAllStandardError();
        if (errors.size() < 4096) errors += chunk.left(4096 - errors.size());
        if (output.size() > 64 * 1024 * 1024) { process.kill(); process.waitForFinished(3000); fail("La salida GDAL supera el límite de 64 MiB. Divida la capa en su SIG."); }
    } while (process.state() != QProcess::NotRunning);
    if (process.exitStatus() != QProcess::NormalExit || process.exitCode() != 0)
        fail("GDAL no pudo completar la operación (código " + QString::number(process.exitCode()) + "): " + QString::fromUtf8(errors).trimmed());
    return output;
}

QJsonObject ogrJson(const QByteArray &output) {
    const auto document = QJsonDocument::fromJson(output);
    if (!document.isObject()) fail("GDAL no devolvió un objeto JSON válido.");
    return document.object();
}

QVariantMap spatialData(const QVariantMap &record) {
    return record.contains("data") ? record.value("data").toMap() : record;
}
bool hasPosition(const QVariantMap &data) {
    return data.contains("longitude") && !data.value("longitude").isNull() && data.contains("latitude") && !data.value("latitude").isNull();
}
std::pair<double, double> position(const QVariantMap &record) {
    const auto data = spatialData(record);
    if (!hasPosition(data)) fail("El registro " + record.value("originalId").toString() + " no tiene longitud y latitud completas.");
    if (data.value("sourceCrs").toString() != "EPSG:4326") fail("La exportación requiere coordenadas originales identificadas como EPSG:4326; no se asignará otro datum sin transformar.");
    if (data.value("longitude").metaType().id() == QMetaType::Bool || data.value("latitude").metaType().id() == QMetaType::Bool)
        fail("La longitud y latitud no pueden ser valores lógicos.");
    bool xOk = false, yOk = false;
    const double x = data.value("longitude").toDouble(&xOk), y = data.value("latitude").toDouble(&yOk);
    if (!xOk || !yOk || !std::isfinite(x) || !std::isfinite(y) || x < -180 || x > 180 || y < -90 || y > 90)
        fail("Longitud o latitud inválida en el registro " + record.value("originalId").toString() + ".");
    return {x, y};
}
QString csvValue(QString value) { value.replace('"', "\"\""); return '"' + value + '"'; }
void writeFile(const QString &path, const QByteArray &bytes) {
    const QString temporary = QDir(QFileInfo(path).absolutePath()).filePath(".archaeohub-" + QUuid::createUuid().toString(QUuid::WithoutBraces) + ".tmp");
    QSaveFile output(temporary);
    if (!output.open(QIODevice::WriteOnly) || output.write(bytes) != bytes.size() || !output.commit()) fail("No se pudo guardar el archivo: " + path);
    if (!QFile::rename(temporary, path)) { QFile::remove(temporary); fail("No se pudo publicar el archivo con un nombre nuevo: " + path); }
}
void requireNewDestination(const QString &path) {
    if (path.trimmed().isEmpty() || QFileInfo::exists(path)) fail("Elija un nombre de archivo nuevo para conservar los archivos existentes.");
    if (!QFileInfo(QFileInfo(path).absolutePath()).isDir()) fail("La carpeta de destino no existe.");
}
}

QVariantMap GisService::transform(double longitude, double latitude) {
    if (!std::isfinite(longitude) || !std::isfinite(latitude)) fail("Introduzca longitud y latitud numéricas finitas.");
    if (longitude < -180 || longitude > 180 || latitude < -90 || latitude > 90) fail("La longitud debe estar entre −180 y 180 y la latitud entre −90 y 90 grados.");
    ProjApi api;
    using Context = std::unique_ptr<PJ_CONTEXT, std::function<void(PJ_CONTEXT *)>>;
    Context context(api.proj_context_create(), [&api](PJ_CONTEXT *value) { api.proj_context_destroy(value); });
    if (!context) fail("No se pudo crear el contexto PROJ.");
    const auto data = projDataDirectory().toUtf8(); const char *paths[] = {data.constData()};
    api.proj_context_set_search_paths(context.get(), 1, paths); api.proj_context_set_enable_network(context.get(), 0);
    api.proj_log_func(context.get(), nullptr, [](void *, int, const char *) {});
    using Object = std::unique_ptr<PJ, std::function<void(PJ *)>>;
    auto own = [&api](PJ *value) { return Object(value, [&api](PJ *object) { if (object) api.proj_destroy(object); }); };
    auto source = own(api.proj_create(context.get(), "EPSG:4326"));
    auto target = own(api.proj_create(context.get(), "EPSG:5367"));
    if (!source || !target) fail("No se pudieron leer EPSG:4326 y EPSG:5367 en proj.db.");
    double west = 0, south = 0, east = 0, north = 0; const char *area = nullptr;
    if (!api.proj_get_area_of_use(context.get(), target.get(), &west, &south, &east, &north, &area)) fail("PROJ no declaró el ámbito de EPSG:5367.");
    if (longitude < west || longitude > east || latitude < south || latitude > north)
        fail("Las coordenadas están fuera del ámbito de CR05/CRTM05. Revise orden longitud/latitud, signos y unidades en grados.");
    const char *options[] = {"ALLOW_BALLPARK=NO", "ONLY_BEST=YES", nullptr};
    auto raw = own(api.proj_create_crs_to_crs_from_pj(context.get(), source.get(), target.get(), nullptr, options));
    if (!raw) fail("No existe una operación horizontal disponible con los recursos locales y sin aproximación ballpark.");
    auto operation = own(api.proj_normalize_for_visualization(context.get(), raw.get()));
    if (!operation) fail("No se pudo normalizar el orden de ejes de la transformación.");
    PJ_COORD input{}; input.v[0] = longitude; input.v[1] = latitude; input.v[2] = 0; input.v[3] = HUGE_VAL;
    const auto output = api.proj_trans(operation.get(), PJ_FWD, input);
    if (api.proj_errno(operation.get()) || !std::isfinite(output.v[0]) || !std::isfinite(output.v[1])) fail("PROJ no pudo transformar este punto.");
    auto used = own(api.proj_trans_get_last_used_operation(operation.get()));
    const auto actual = used ? used.get() : operation.get();
    if (api.proj_coordoperation_has_ballpark_transformation(context.get(), actual)) fail("La operación seleccionada utiliza una aproximación ballpark no autorizada.");
    const double accuracy = api.proj_coordoperation_get_accuracy(context.get(), actual);
    const auto pipeline = from(api.proj_as_proj_string(context.get(), actual, PJ_PROJ_5, nullptr));
    if (pipeline.isEmpty()) fail("No se pudo registrar la operación PROJ utilizada.");
    return {{"longitude", longitude}, {"latitude", latitude}, {"easting", output.v[0]}, {"northing", output.v[1]},
            {"sourceCrs", "EPSG:4326"}, {"targetCrs", "EPSG:5367"}, {"operation", from(api.proj_get_name(actual))},
            {"pipeline", pipeline}, {"wkt", from(api.proj_as_wkt(context.get(), actual, PJ_WKT2_2019, nullptr))},
            {"accuracy", accuracy < 0 ? QVariant() : QVariant(accuracy)}, {"accuracyUnit", "m"}, {"horizontalUnit", "m"},
            {"axisOrder", "longitude,latitude -> easting,northing"}, {"area", from(area)}, {"network", false},
            {"projVersion", from(api.proj_info().version)}, {"epsgVersion", from(api.proj_context_get_database_metadata(context.get(), "EPSG.VERSION"))},
            {"heightTransformed", false}};
}

void GisService::exportRecords(const QVariantList &records, const QString &path, const QString &format) {
    requireNewDestination(path);
    const QString selected = format.toLower();
    if (!QStringList{"csv", "geojson", "gpkg"}.contains(selected)) fail("Formato de exportación no admitido; utilice CSV, GeoJSON o GeoPackage.");
    if (selected == "csv") {
        QString text = "id,originalId,kind,parentId,title,workState,reviewState,longitude,latitude,sourceCrs,data\r\n";
        for (const auto &item : records) {
            const auto row = item.toMap(); const auto data = spatialData(row); QStringList fields;
            for (const auto &key : {"id", "originalId", "kind", "parentId", "title", "workState", "reviewState"}) fields << csvValue(row.value(key).toString());
            for (const auto &key : {"longitude", "latitude", "sourceCrs"}) fields << csvValue(data.value(key).isNull() ? QString() : data.value(key).toString());
            fields << csvValue(QString::fromUtf8(QJsonDocument::fromVariant(data).toJson(QJsonDocument::Compact)));
            text += fields.join(',') + "\r\n";
        }
        writeFile(path, text.toUtf8()); return;
    }
    // La validación completa precede a la escritura para conservar el destino ante errores.
    for (const auto &item : records) {
        const auto row = item.toMap(), data = spatialData(row);
        if (hasPosition(data)) position(row);
        else if ((!data.value("longitude").isNull()) || (!data.value("latitude").isNull())) fail("Hay una coordenada incompleta; revise el registro " + row.value("originalId").toString() + ".");
    }
    QJsonArray features;
    for (const auto &item : records) {
        const auto row = item.toMap();
        const auto data = spatialData(row);
        QJsonValue geometry(QJsonValue::Null);
        if (hasPosition(data)) {
            const auto [x, y] = position(row);
            geometry = QJsonObject{{"type", "Point"}, {"coordinates", QJsonArray{x, y}}};
        }
        auto properties = QJsonObject::fromVariantMap(row);
        if (selected == "gpkg") {
            properties = {};
            for (const auto *key : {"id", "originalId", "kind", "parentId", "title", "workState", "reviewState"})
                properties.insert(key, row.value(key).toString());
            properties.insert("data", QString::fromUtf8(QJsonDocument::fromVariant(data).toJson(QJsonDocument::Compact)));
        }
        features.append(QJsonObject{{"type", "Feature"}, {"id", row.value("id").toString()},
                                    {"geometry", geometry}, {"properties", properties}});
    }
    const auto collection = QJsonDocument(QJsonObject{{"type", "FeatureCollection"}, {"features", features}});
    if (selected == "geojson") { writeFile(path, collection.toJson(QJsonDocument::Indented)); return; }

    QTemporaryDir staging(QDir(QFileInfo(path).absolutePath()).filePath(".archaeohub-gis-XXXXXX"));
    if (!staging.isValid()) fail("No se pudo preparar una carpeta temporal junto al destino.");
    const auto input = staging.filePath("records.geojson");
    const auto output = staging.filePath("records.gpkg");
    writeFile(input, collection.toJson(QJsonDocument::Compact));
    runOgr(ogrProgram("ogr2ogr", "ARCHAEOHUB_OGR2OGR"),
           {"-f", "GPKG", "-if", "GeoJSON", "-a_srs", "EPSG:4326", "-nln", "archaeology", "-nlt", "POINT", "-dim", "XY", output, input});
    if (QFileInfo(output).size() <= 0 || !QFile::rename(output, path))
        fail("No se pudo publicar el GeoPackage. Revise permisos y que el destino sea nuevo.");
}

QVariantList GisService::readLayer(const QString &path) {
    const QFileInfo source(path);
    const auto filename = QDir::fromNativeSeparators(source.canonicalFilePath());
    if (!source.isFile() || filename.isEmpty() || filename.startsWith("//") || path.startsWith("/vsi") || path.contains("://"))
        fail("Seleccione una capa local existente; no se admiten fuentes remotas.");
    const auto suffix = source.suffix().toLower();
    QString driver;
    if (suffix == "gpkg") driver = "GPKG";
    else if (suffix == "geojson" || suffix == "json") driver = "GeoJSON";
    else if (suffix == "shp") driver = "ESRI Shapefile";
    else fail("Seleccione un GeoPackage, GeoJSON o Shapefile local.");
    QElapsedTimer timer; timer.start();
    const auto info = ogrJson(runOgr(ogrProgram("ogrinfo", "ARCHAEOHUB_OGRINFO"),
                                    {"-ro", "-so", "-al", "-json", "-if", driver, filename}));
    const auto layers = info.value("layers").toArray();
    if (layers.size() > 128) fail("El archivo supera 128 capas. Separe las capas en su SIG.");
    const auto convert = ogrProgram("ogr2ogr", "ARCHAEOHUB_OGR2OGR");
    QVariantList rows;
    for (qsizetype layerIndex = 0; layerIndex < layers.size(); ++layerIndex) {
        const auto layer = layers.at(layerIndex).toObject();
        const auto geometryFields = layer.value("geometryFields").toArray();
        if (geometryFields.isEmpty()) continue;
        const auto reference = geometryFields.first().toObject().value("coordinateSystem").toObject();
        if (reference.value("wkt").toString().isEmpty()) fail("La capa no declara su sistema de referencia. Asígnelo en su SIG antes de abrirla.");
        const auto name = layer.value("name").toString();
        if (name.isEmpty() || name.startsWith('-') || name.contains(QChar::Null)) fail("El nombre de la capa no se puede interpretar.");
        const auto remaining = 60000 - timer.elapsed();
        if (remaining <= 0) fail("La lectura de las capas superó el tiempo permitido.");
        const auto json = ogrJson(runOgr(convert,
            {"-f", "GeoJSON", "-if", driver, "-lco", "RFC7946=YES", "-lco", "COORDINATE_PRECISION=15",
             "-t_srs", "EPSG:4326", "-ct_opt", "ALLOW_BALLPARK=NO", "-ct_opt", "ONLY_BEST=YES", "-dim", "XY",
             "-limit", QString::number(100001 - rows.size()), "/vsistdout/", filename, name}, int(remaining)));
        const auto features = json.value("features").toArray();
        if (features.size() + rows.size() > 100000) fail("La capa supera el límite del visor de 100 000 entidades. Filtre o divida la capa en su SIG.");
        for (qsizetype index = 0; index < features.size(); ++index) {
            const auto feature = features.at(index).toObject();
            const auto value = feature.value("geometry");
            if (value.isNull()) continue;
            const auto geometry = value.toObject();
            if (geometry.value("type").toString() != "Point") fail("El visor local admite capas de puntos. La capa contiene otras geometrías.");
            const auto coordinates = geometry.value("coordinates").toArray();
            if (coordinates.size() != 2 || !coordinates.at(0).isDouble() || !coordinates.at(1).isDouble()) fail("La geometría de la capa no tiene dos coordenadas numéricas.");
            const double x = coordinates.at(0).toDouble(), y = coordinates.at(1).toDouble();
            if (!std::isfinite(x) || !std::isfinite(y) || x < -180 || x > 180 || y < -90 || y > 90) fail("Una geometría de la capa no pudo convertirse a longitud/latitud.");
            QVariantMap row{{"id", QString("layer-%1-feature-%2").arg(layerIndex).arg(index)},
                            {"longitude", x}, {"latitude", y}, {"displayOnly", true}, {"network", false}, {"ballparkAllowed", false},
                            {"data", QVariantMap{{"longitude", x}, {"latitude", y}, {"sourceCrs", "EPSG:4326"},
                                                 {"coordinateUse", "display-only"}, {"coordinateAccuracy", QVariant()}}}};
            const auto properties = feature.value("properties").toObject();
            for (const auto *key : {"id", "originalId", "title", "kind", "workState", "reviewState"}) {
                if (properties.contains(key)) row.insert(key, properties.value(key).toVariant().toString());
            }
            rows << row;
        }
    }
    return rows;
}
}
