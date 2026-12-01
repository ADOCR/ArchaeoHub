#pragma once
#include "core/archaeology/Contracts.h"

namespace workbench::archaeology {
class ImportService {
public:
    static QVariantMap preview(const QString &path);
    static QVariantList mapRows(const QVariantList &rows, const QVariantMap &mapping,
                                const QString &kind, const QString &parentId = {});
};
}
