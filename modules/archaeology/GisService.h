#pragma once
#include <QString>
#include <QVariantMap>
#include <QVariantList>

namespace workbench::archaeology {
class GisService {
public:
    static QVariantMap transform(double longitude, double latitude);
    static void exportRecords(const QVariantList &records, const QString &path, const QString &format);
    static QVariantList readLayer(const QString &path);
};
}
