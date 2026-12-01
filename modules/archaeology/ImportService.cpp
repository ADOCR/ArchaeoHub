#include "ImportService.h"
#include <QCoreApplication>
#include <QCryptographicHash>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QMap>
#include <QSet>
#include <QTemporaryDir>
#include <QStringDecoder>
#include <cmath>
#include <stdexcept>

namespace workbench::archaeology {
namespace {
[[noreturn]] void fail(const QString &message) { throw std::runtime_error(message.toStdString()); }
QVariantMap readSpreadsheet(const QString &path) {
    QString program = qEnvironmentVariable("ARCHAEOHUB_SPREADSHEET_WORKER");
    if (program.isEmpty()) program = QDir(QCoreApplication::applicationDirPath()).filePath("modules/coordinates/spreadsheets/SpreadsheetWorker.exe");
    if (!QFileInfo(program).isFile()) fail("No se encuentra el lector XLSX local. Incluye el motor SpreadsheetWorker en la distribución.");
    QProcess process;
    process.setProgram(program);
#ifdef Q_OS_WIN
    process.setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments *args) { args->flags |= 0x08000000; });
#endif
    process.start();
    if (!process.waitForStarted(5000)) fail("No se pudo iniciar el lector XLSX local.");
    const auto request = QJsonDocument(QJsonObject{{"schemaVersion",1},{"op","readArchaeologySpreadsheet"},{"path",path}}).toJson(QJsonDocument::Compact);
    process.write(request); process.closeWriteChannel();
    if (!process.waitForFinished(30000)) { process.kill(); process.waitForFinished(); fail("La lectura XLSX superó 30 segundos. Divide el libro en archivos más pequeños."); }
    const auto result = QJsonDocument::fromJson(process.readAllStandardOutput()).object();
    if (process.exitCode() != 0 || !result.value("ok").toBool()) fail("No se pudo leer el XLSX: " + result.value("code").toString("respuesta no válida"));
    return result.toVariantMap();
}
QVariantMap parseCsv(const QString &text) {
    // El delimitador se decide únicamente con la primera fila, respetando comillas.
    QMap<QChar,int> counts{{',',0},{';',0},{'\t',0}};
    bool quoted = false;
    for (qsizetype i=0;i<text.size();++i) {
        const auto ch=text.at(i);
        if(ch=='"') { if(quoted&&i+1<text.size()&&text.at(i+1)=='"') ++i; else quoted=!quoted; }
        if(!quoted) { if(ch=='\n'||ch=='\r') break; if(counts.contains(ch)) ++counts[ch]; }
    }
    QChar delimiter=','; int best=-1;
    for(auto it=counts.cbegin();it!=counts.cend();++it) if(it.value()>best){delimiter=it.key();best=it.value();}
    QList<QStringList> table; QStringList row; QString cell;
    bool inQuotes=false,afterQuote=false;
    auto endRow=[&]{row<<cell;cell.clear();table<<row;row.clear();afterQuote=false;if(table.size()>10001)fail("El archivo supera 10 000 registros.");};
    for(qsizetype i=0;i<text.size();++i){
        const auto ch=text.at(i);
        if(inQuotes){if(ch=='"'){if(i+1<text.size()&&text.at(i+1)=='"'){cell+='"';++i;}else{inQuotes=false;afterQuote=true;}}else cell+=ch;continue;}
        if(afterQuote&&ch!=delimiter&&ch!='\r'&&ch!='\n')fail("CSV no válido: hay texto después del cierre de comillas.");
        if(ch=='"'){if(!cell.isEmpty()||afterQuote)fail("CSV no válido: comillas dentro de una celda sin escapar.");inQuotes=true;}
        else if(ch==delimiter){row<<cell;cell.clear();afterQuote=false;if(row.size()>127)fail("El archivo supera 128 columnas.");}
        else if(ch=='\n'||ch=='\r'){if(ch=='\r'&&i+1<text.size()&&text.at(i+1)=='\n')++i;endRow();}
        else cell+=ch;
    }
    if(inQuotes)fail("CSV no válido: falta cerrar una celda entre comillas.");
    if(!cell.isEmpty()||!row.isEmpty()||afterQuote)endRow();
    if(table.isEmpty())fail("El archivo está vacío.");
    const auto columns=table.takeFirst();
    QSet<QString> unique;
    for(const auto &column:columns){if(column.trimmed().isEmpty()||column.startsWith("__")||unique.contains(column))fail("Las columnas deben tener nombres únicos, no vacíos y sin prefijo __.");unique.insert(column);}
    QVariantList rows;
    int number=2;
    for(const auto &values:table){
        if(values.size()==1&&values.first().isEmpty()){++number;continue;}
        QVariantMap record{{"__rowNumber",number++}};
        for(int i=0;i<columns.size();++i)record[columns[i]]=i<values.size()?values[i]:QString();
        if(values.size()!=columns.size())record["__importError"]="La cantidad de celdas no coincide con las columnas.";
        rows<<record;
    }
    return {{"columns",columns},{"rows",rows},{"delimiter",QString(delimiter)}};
}
}
QVariantMap ImportService::preview(const QString &path) {
    QFile input(path);
    if(!input.open(QIODevice::ReadOnly))fail("No se pudo abrir el archivo de importación.");
    constexpr qint64 maximumSize=32*1024*1024;
    if(input.size()>maximumSize)fail("El archivo supera 32 MB.");
    const auto bytes=input.read(maximumSize+1);
    if(bytes.size()>maximumSize)fail("El archivo supera 32 MB.");
    if(input.error()!=QFileDevice::NoError)fail("No se pudo leer el archivo completo.");
    const auto hash=QString::fromLatin1(QCryptographicHash::hash(bytes,QCryptographicHash::Sha256).toHex());
    QVariantMap preview;
    const auto suffix=QFileInfo(path).suffix().toLower();
    if(suffix=="xlsx"){
        // El lector procesa los mismos bytes que identifica la huella de procedencia.
        QTemporaryDir snapshot;
        if(!snapshot.isValid())fail("No se pudo preparar la copia temporal del XLSX.");
        QFile staged(snapshot.filePath("import.xlsx"));
        if(!staged.open(QIODevice::WriteOnly)||staged.write(bytes)!=bytes.size()||!staged.flush())fail("No se pudo guardar la copia temporal del XLSX.");
        staged.close();
        preview=readSpreadsheet(staged.fileName());
    }
    else if(suffix=="csv"||suffix=="tsv"||suffix=="txt"){
        QStringDecoder decoder(QStringDecoder::Utf8);
        QString decoded=decoder(bytes);
        if(decoder.hasError())fail("El CSV debe estar codificado en UTF-8.");
        if(decoded.startsWith(QChar(0xfeff)))decoded.remove(0,1);
        preview=parseCsv(decoded);
    }else fail("Selecciona un archivo CSV UTF-8, TSV o XLSX.");
    QVariantList rows=preview.value("rows").toList();
    for(auto &entry:rows){auto row=entry.toMap();row["__sourcePath"]=QFileInfo(path).absoluteFilePath();row["__sourceHash"]=hash;entry=row;}
    preview["rows"]=rows;preview["path"]=QFileInfo(path).absoluteFilePath();preview["sha256"]=hash;
    return preview;
}
QVariantList ImportService::mapRows(const QVariantList &rows,const QVariantMap &mapping,const QString &kind,const QString &parentId){
    if(!RecordKinds.contains(kind))fail("El tipo de registro de importación no es válido.");
    if(!mapping.contains("originalId"))fail("Asigna una columna al identificador original.");
    QVariantList mapped;
    const QSet<QString> common{"id","originalId","title","parentId","workState","reviewState"};
    const QSet<QString> numeric{"longitude","latitude","depthTop","depthBottom","height","quantity","scaleValue","startSeconds","endSeconds"};
    for(const auto &entry:rows){
        const auto input=entry.toMap();QVariantMap output{{"kind",kind},{"parentId",parentId},{"_row",input.value("__rowNumber")}};
        QVariantMap data;
        QString error=input.value("__importError").toString();
        for(auto it=mapping.cbegin();it!=mapping.cend();++it){
            auto key=it.key();const auto column=it.value().toString();
            if(column.isEmpty())continue;
            if(!input.contains(column)){error="No existe la columna asignada: "+column;continue;}
            const auto raw=input.value(column);
            if(common.contains(key)){output[key]=raw.toString();continue;}
            if(key.startsWith("data."))key=key.mid(5);
            if(raw.isNull()||raw.toString().trimmed().isEmpty()){data[key]=QVariant();continue;}
            if(numeric.contains(key)||key=="page"){
                QString text=raw.toString().trimmed();if(text.contains(',')&&!text.contains('.'))text.replace(',','.');
                bool ok=false;const double value=text.toDouble(&ok);
                if(!ok||!std::isfinite(value)||(key=="page"&&(value<1||std::floor(value)!=value)))error="Valor numérico no válido en "+column+": "+raw.toString();
                else data[key]=value;
            }else data[key]=raw;
        }
        data["source"]=QVariantMap{{"path",input.value("__sourcePath")},{"sha256",input.value("__sourceHash")},{"row",input.value("__rowNumber")},{"columnMapping",mapping},{"cells",input.value("__cells")}};
        output["data"]=data;
        if(!error.isEmpty())output["importError"]=error;
        mapped<<output;
    }
    return mapped;
}
}
