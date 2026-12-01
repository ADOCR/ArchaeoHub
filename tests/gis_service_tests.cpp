#include "modules/archaeology/GisService.h"
#include <QtTest>
#include <QTemporaryDir>
#include <QFile>
#include <QFileInfo>
#include <QDir>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>
#include <QSqlDatabase>
#include <QSqlQuery>
#include <QUuid>
#include <cmath>
#include <limits>
#include <stdexcept>

using namespace workbench::archaeology;
namespace {
QVariantMap syntheticPit() {
    return {{"id", "qa-pit-0007"}, {"originalId", "0007"}, {"kind", "pit"},
            {"title", "Pozo sintético Ñ"}, {"workState", "executed"}, {"reviewState", "pending"},
            {"data", QVariantMap{{"longitude", -84.11241}, {"latitude", 10.00017}, {"sourceCrs", "EPSG:4326"},
                                 {"height", 1147.25}, {"heightReference", "sin validar"}}}};
}
bool projConfigured() {
    return !qEnvironmentVariable("ARCHAEOHUB_PROJ_LIBRARY").isEmpty()
        || QFileInfo::exists(QDir(QCoreApplication::applicationDirPath()).filePath("modules/coordinates/engine/engine.json"));
}
bool gdalConfigured() {
    return qEnvironmentVariableIsSet("ARCHAEOHUB_OGR2OGR") || qEnvironmentVariableIsSet("ARCHAEOHUB_OGRINFO")
        || qEnvironmentVariableIsSet("ARCHAEOHUB_GDAL_LIBRARY")
        || !QDir(QDir(QCoreApplication::applicationDirPath()).filePath("modules/gis/engine")).entryList({"ogr2ogr*"}, QDir::Files).isEmpty();
}
}
class GisServiceTests : public QObject {
    Q_OBJECT
private slots:
    void csvAndGeoJsonPreserveOriginals() {
        try {
        QTemporaryDir directory; QVERIFY(directory.isValid());
        const auto pit = syntheticPit(); const auto csv = directory.filePath("pozos.csv"), json = directory.filePath("pozos.geojson");
        const QVariantMap absent{{"id", "qa-absent"}, {"originalId", "0000"}, {"kind", "pit"}, {"data", QVariantMap{}}};
        GisService::exportRecords({pit, absent}, csv, "csv");
        QFile csvFile(csv); QVERIFY(csvFile.open(QIODevice::ReadOnly)); const auto text = csvFile.readAll();
        QVERIFY(text.contains("\"0007\"")); QVERIFY(text.contains(QString("Pozo sintético Ñ").toUtf8()));
        GisService::exportRecords({pit, absent}, json, "geojson");
        QFile jsonFile(json); QVERIFY(jsonFile.open(QIODevice::ReadOnly)); const auto object = QJsonDocument::fromJson(jsonFile.readAll()).object();
        QCOMPARE(object.value("type").toString(), QString("FeatureCollection")); QVERIFY(!object.contains("crs"));
        const auto features = object.value("features").toArray(); QCOMPARE(features.size(), 2);
        const auto geometry = features.at(0).toObject().value("geometry").toObject();
        QCOMPARE(geometry.value("coordinates").toArray(), QJsonArray({-84.11241, 10.00017}));
        QVERIFY(features.at(1).toObject().contains("geometry")); QVERIFY(features.at(1).toObject().value("geometry").isNull());
        QCOMPARE(features.at(0).toObject().value("properties").toObject().value("originalId").toString(), QString("0007"));
        QCOMPARE(features.at(0).toObject().value("properties").toObject().value("data").toObject().value("height").toDouble(), 1147.25);
        QVERIFY_EXCEPTION_THROWN(GisService::exportRecords({pit}, json, "geojson"), std::exception);
        } catch (const std::exception &error) { QFAIL(error.what()); }
    }
    void invalidCoordinatesDoNotWriteDestination() {
        QTemporaryDir directory; auto pit = syntheticPit(); auto data = pit.value("data").toMap();
        data["latitude"] = QVariant(); pit["data"] = data;
        const auto destination = directory.filePath("incompleto.geojson");
        QVERIFY_EXCEPTION_THROWN(GisService::exportRecords({pit}, destination, "geojson"), std::exception);
        QVERIFY(!QFileInfo::exists(destination));
        data["latitude"] = 10.; data["sourceCrs"] = "EPSG:8907"; pit["data"] = data;
        QVERIFY_EXCEPTION_THROWN(GisService::exportRecords({pit}, destination, "geojson"), std::exception);
        QVERIFY(!QFileInfo::exists(destination));
    }
    void transformRejectsNonFiniteAndGlobalRange() {
        QVERIFY_EXCEPTION_THROWN(GisService::transform(std::numeric_limits<double>::quiet_NaN(), 10.), std::exception);
        QVERIFY_EXCEPTION_THROWN(GisService::transform(-84., std::numeric_limits<double>::infinity()), std::exception);
        QVERIFY_EXCEPTION_THROWN(GisService::transform(-200., 10.), std::exception);
    }
    void projOperationIsTraceableAndHorizontal() {
        if (!projConfigured()) QSKIP("Configure el motor PROJ para comprobar esta integración real.");
        QVariantMap result;
        try { result = GisService::transform(-84.11241, 10.00017); }
        catch (const std::exception &error) { QFAIL(error.what()); }
        QVERIFY(result.value("easting").toDouble() > 480000.); QVERIFY(result.value("easting").toDouble() < 500000.);
        QVERIFY(result.value("northing").toDouble() > 1100000.); QVERIFY(result.value("northing").toDouble() < 1120000.);
        QVERIFY(!result.value("operation").toString().isEmpty()); QVERIFY(result.value("pipeline").toString().contains("tmerc"));
        QCOMPARE(result.value("sourceCrs").toString(), QString("EPSG:4326"));
        QCOMPARE(result.value("targetCrs").toString(), QString("EPSG:5367"));
        QCOMPARE(result.value("heightTransformed").toBool(), false); QVERIFY(!result.contains("height"));
        QCOMPARE(result.value("network").toBool(), false);
        QVERIFY_EXCEPTION_THROWN(GisService::transform(10., -84.11241), std::exception);
        QVERIFY_EXCEPTION_THROWN(GisService::transform(84.11241, 10.), std::exception);
        // Este control detecta magnitudes y ejes; no sustituye puntos geodésicos independientes.
    }
    void independentMeridianMagnitudeCheck() {
        if (!projConfigured()) QSKIP("Configure el motor PROJ para comprobar esta integración real.");
        // Integración de la curvatura meridiana del elipsoide, independiente de PROJ.
        // La tolerancia incluye el cambio de datum WGS84/CR05: no es un punto geodésico de campo.
        constexpr double a = 6378137., inverseFlattening = 298.257223563, k = .9999;
        constexpr double f = 1. / inverseFlattening, e2 = f * (2. - f), latitude = 10. * 3.14159265358979323846 / 180.;
        constexpr int count = 4096; constexpr double step = latitude / count;
        const auto curvature = [](double phi) { const auto sine = std::sin(phi); return a * (1. - e2) / std::pow(1. - e2 * sine * sine, 1.5); };
        double integral = curvature(0) + curvature(latitude);
        for (int i = 1; i < count; ++i) integral += (i % 2 ? 4. : 2.) * curvature(i * step);
        const double expectedNorthing = k * integral * step / 3.;
        QVariantMap result;
        try { result = GisService::transform(-84., 10.); }
        catch (const std::exception &error) { QFAIL(error.what()); }
        QVERIFY(std::abs(result.value("easting").toDouble() - 500000.) < 20.);
        QVERIFY(std::abs(result.value("northing").toDouble() - expectedNorthing) < 20.);
    }
    void geoPackageRoundTripAndDeclaredCrs() {
        if (!gdalConfigured()) QSKIP("Configure GDAL para comprobar esta integración real.");
        try {
        QTemporaryDir directory; const auto file = directory.filePath("prueba.gpkg");
        GisService::exportRecords({syntheticPit()}, file, "gpkg");
        QVERIFY(QFileInfo(file).size() > 0);
        const auto rows = GisService::readLayer(file); QCOMPARE(rows.size(), 1);
        QCOMPARE(rows.first().toMap().value("originalId").toString(), QString("0007"));
        QVERIFY(std::abs(rows.first().toMap().value("longitude").toDouble() + 84.11241) < 1e-10);
        QVERIFY(std::abs(rows.first().toMap().value("latitude").toDouble() - 10.00017) < 1e-10);
        const QString connection = "gis-test-" + QUuid::createUuid().toString();
        {
            auto database = QSqlDatabase::addDatabase("QSQLITE", connection); database.setDatabaseName(file);
            QVERIFY(database.open());
            {
                QSqlQuery query(database); QVERIFY(query.exec("SELECT srs_id FROM gpkg_geometry_columns WHERE table_name='archaeology'"));
                QVERIFY(query.next()); QCOMPARE(query.value(0).toInt(), 4326);
                QVERIFY(query.exec("SELECT originalId FROM archaeology")); QVERIFY(query.next()); QCOMPARE(query.value(0).toString(), QString("0007"));
            }
            database.close();
        }
        QSqlDatabase::removeDatabase(connection);
        const auto geojson = directory.filePath("prueba.geojson"); GisService::exportRecords({syntheticPit()}, geojson, "geojson");
        QCOMPARE(GisService::readLayer(geojson).size(), 1);
        } catch (const std::exception &error) { QFAIL(error.what()); }
    }
    void readRejectsRemoteAndNonPointLayers() {
        QVERIFY_EXCEPTION_THROWN(GisService::readLayer("https://example.invalid/data.geojson"), std::exception);
        if (!gdalConfigured()) QSKIP("Configure GDAL para comprobar esta integración real.");
        QTemporaryDir directory; QFile file(directory.filePath("polygon.geojson")); QVERIFY(file.open(QIODevice::WriteOnly));
        file.write("{\"type\":\"FeatureCollection\",\"features\":[{\"type\":\"Feature\",\"properties\":{},\"geometry\":{\"type\":\"LineString\",\"coordinates\":[[-84,10],[-84.1,10.1]]}}]}"); file.close();
        QVERIFY_EXCEPTION_THROWN(GisService::readLayer(file.fileName()), std::exception);
    }
};
QTEST_GUILESS_MAIN(GisServiceTests)
#include "gis_service_tests.moc"
