#include "WorkspaceWindow.h"
#include "core/archaeology/ProjectStore.h"
#include "modules/archaeology/GisService.h"
#include "modules/archaeology/ImportService.h"
#include "modules/archaeology/MediaService.h"
#include "services/archaeology/TaskService.h"
#include <QApplication>
#include <QAction>
#include <QCheckBox>
#include <QComboBox>
#include <QDateTime>
#include <QDesktopServices>
#include <QDialog>
#include <QDialogButtonBox>
#include <QDir>
#include <QDoubleValidator>
#include <QFile>
#include <QFileDialog>
#include <QFileInfo>
#include <QFormLayout>
#include <QFutureWatcher>
#include <QGraphicsEllipseItem>
#include <QGraphicsScene>
#include <QGraphicsView>
#include <QHeaderView>
#include <QInputDialog>
#include <QImageReader>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLabel>
#include <QLineEdit>
#include <QListWidget>
#include <QLocale>
#include <QMenuBar>
#include <QMessageBox>
#include <QMouseEvent>
#include <QPainter>
#include <QPlainTextEdit>
#include <QProgressDialog>
#include <QPushButton>
#include <QScrollArea>
#include <QSettings>
#include <QShortcut>
#include <QSplitter>
#include <QStackedWidget>
#include <QStatusBar>
#include <QTableWidget>
#include <QTabWidget>
#include <QTextBrowser>
#include <QTimeZone>
#include <QToolBar>
#include <QUrl>
#include <QUuid>
#include <QVBoxLayout>
#include <QWheelEvent>
#include <QtConcurrent/QtConcurrentRun>
#include <cmath>
#include <functional>
#include <stdexcept>

namespace workbench::archaeology {
namespace {
const QStringList kindLabels{QStringLiteral("Pozos"), QStringLiteral("Niveles / contextos"),
    QStringLiteral("Observaciones"), QStringLiteral("Materiales"), QStringLiteral("Muestras"),
    QStringLiteral("Medios"), QStringLiteral("Diarios / transcripciones"),
    QStringLiteral("Fotogrametría / RTI"), QStringLiteral("Entregables")};
const QStringList workLabels{QStringLiteral("Planificado"), QStringLiteral("Ejecutado"), QStringLiteral("Verificado")};
const QStringList reviewLabels{QStringLiteral("Pendiente"), QStringLiteral("Observado"), QStringLiteral("Validado"), QStringLiteral("Rechazado")};
const QStringList processLabels{QStringLiteral("En cola"), QStringLiteral("En ejecución"), QStringLiteral("Completado"),
    QStringLiteral("Parcialmente completado"), QStringLiteral("Fallido"), QStringLiteral("Cancelado")};
QString label(const QString &code, const QStringList &codes, const QStringList &labels) {
    const int index = codes.indexOf(code);
    return index >= 0 && index < labels.size() ? labels.at(index) : code;
}
QString recordLabel(const QVariantMap &record) {
    return QStringLiteral("%1 · %2 — %3").arg(label(record.value("kind").toString(), RecordKinds, kindLabels),
        record.value("originalId").toString(), record.value("title").toString());
}
QString pretty(const QVariant &value) {
    if (value.metaType().id() == QMetaType::QVariantList)
        return QString::fromUtf8(QJsonDocument(QJsonArray::fromVariantList(value.toList())).toJson(QJsonDocument::Indented));
    return QString::fromUtf8(QJsonDocument(QJsonObject::fromVariantMap(value.toMap())).toJson(QJsonDocument::Indented));
}
QVariantMap objectFromText(const QString &text) {
    if (text.trimmed().isEmpty()) return {};
    QJsonParseError error;
    const auto doc = QJsonDocument::fromJson(text.toUtf8(), &error);
    if (error.error != QJsonParseError::NoError || !doc.isObject())
        throw std::runtime_error(QStringLiteral("Los datos adicionales deben ser un objeto JSON válido: %1").arg(error.errorString()).toStdString());
    return doc.object().toVariantMap();
}
QVariantList arrayFromText(const QString &text) {
    if (text.trimmed().isEmpty()) return {};
    QJsonParseError error;
    const auto doc = QJsonDocument::fromJson(text.toUtf8(), &error);
    if (error.error != QJsonParseError::NoError || !doc.isArray())
        throw std::runtime_error(QStringLiteral("Las etapas y controles deben ser listas JSON válidas: %1").arg(error.errorString()).toStdString());
    return doc.array().toVariantList();
}
void setCell(QTableWidget *table, int row, int column, const QString &text, const QString &id = {}) {
    auto item = new QTableWidgetItem(text);
    item->setData(Qt::UserRole, id);
    item->setToolTip(text);
    table->setItem(row, column, item);
}
QTableWidget *makeTable(const QStringList &columns, QWidget *parent = nullptr) {
    auto table = new QTableWidget(0, columns.size(), parent);
    table->setHorizontalHeaderLabels(columns);
    table->setSelectionBehavior(QAbstractItemView::SelectRows);
    table->setSelectionMode(QAbstractItemView::SingleSelection);
    table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    table->setAlternatingRowColors(true);
    table->setWordWrap(false);
    table->verticalHeader()->setVisible(false);
    table->verticalHeader()->setDefaultSectionSize(36);
    table->horizontalHeader()->setStretchLastSection(true);
    table->horizontalHeader()->setSectionResizeMode(QHeaderView::Interactive);
    table->setSortingEnabled(false);
    return table;
}
QPushButton *addButton(QHBoxLayout *layout, const QString &text, QWidget *context, const std::function<void()> &action) {
    auto button = new QPushButton(text, context);
    layout->addWidget(button);
    QObject::connect(button, &QPushButton::clicked, context, action);
    return button;
}
void fillCombo(QComboBox *combo, const QStringList &codes, const QStringList &labels, bool all = false) {
    if (all) combo->addItem(QStringLiteral("Todos"), QString());
    for (int i = 0; i < codes.size(); ++i) combo->addItem(labels.value(i, codes[i]), codes[i]);
}
void selectCombo(QComboBox *combo, const QString &value) {
    const int index = combo->findData(value);
    if (index >= 0) combo->setCurrentIndex(index);
}
QString displayDate(const QVariant &value, const QString &zone) {
    const auto datetime = QDateTime::fromString(value.toString(), Qt::ISODateWithMs);
    return datetime.isValid() ? datetime.toTimeZone(QTimeZone(zone.toUtf8())).toString("dd/MM/yyyy HH:mm:ss") : value.toString();
}
class MapView : public QGraphicsView {
public:
    using QGraphicsView::QGraphicsView;
    std::function<void(const QString &)> selected;
protected:
    void mouseDoubleClickEvent(QMouseEvent *event) override {
        if (auto item = itemAt(event->position().toPoint())) {
            const auto id = item->data(0).toString();
            if (!id.isEmpty() && selected) selected(id);
        }
        QGraphicsView::mouseDoubleClickEvent(event);
    }
    void wheelEvent(QWheelEvent *event) override {
        const double factor = event->angleDelta().y() > 0 ? 1.2 : 1.0 / 1.2;
        if ((transform().m11() < 100000 && factor > 1) || (transform().m11() > .00001 && factor < 1)) scale(factor, factor);
        event->accept();
    }
};

class RecordEditor : public QDialog {
public:
    RecordEditor(ProjectStore &store, QVariantMap record, QWidget *parent)
        : QDialog(parent), m_store(store), m_record(std::move(record)) {
        setWindowTitle(m_record.value("id").toString().isEmpty() ? QStringLiteral("Nuevo registro") : QStringLiteral("Revisar y editar registro"));
        resize(900, 700);
        auto root = new QVBoxLayout(this);
        auto tabs = new QTabWidget(this);
        root->addWidget(tabs);
        auto generalScroll = new QScrollArea(this); generalScroll->setWidgetResizable(true);
        auto general = new QWidget(this); auto form = new QFormLayout(general);
        generalScroll->setWidget(general); tabs->addTab(generalScroll, QStringLiteral("Ficha"));
        m_kind = new QComboBox(this); fillCombo(m_kind, RecordKinds, kindLabels);
        selectCombo(m_kind, m_record.value("kind", "pit").toString());
        m_kind->setEnabled(m_record.value("id").toString().isEmpty());
        form->addRow(QStringLiteral("&Tipo"), m_kind);
        m_original = new QLineEdit(m_record.value("originalId").toString(), this);
        m_original->setObjectName("recordOriginalId");
        form->addRow(QStringLiteral("Identificador &original"), m_original);
        m_title = new QLineEdit(m_record.value("title").toString(), this);
        form->addRow(QStringLiteral("&Descripción"), m_title);
        m_parent = new QComboBox(this); m_parent->addItem(QStringLiteral("Proyecto (sin registro padre)"), QString());
        for (const auto &value : store.records()) {
            const auto row = value.toMap();
            if (row.value("id") != m_record.value("id")) m_parent->addItem(recordLabel(row), row.value("id"));
        }
        selectCombo(m_parent, m_record.value("parentId").toString());
        form->addRow(QStringLiteral("Pozo / &contexto padre"), m_parent);
        m_work = new QComboBox(this); fillCombo(m_work, WorkStates, workLabels);
        selectCombo(m_work, m_record.value("workState", "planned").toString());
        form->addRow(QStringLiteral("Trabajo ar&queológico"), m_work);
        m_review = new QComboBox(this); fillCombo(m_review, ReviewStates, reviewLabels);
        selectCombo(m_review, m_record.value("reviewState", "pending").toString());
        form->addRow(QStringLiteral("Re&visión del dato"), m_review);
        const auto data = m_record.value("data").toMap();
        m_humanReviewed = new QCheckBox(QStringLiteral("He revisado personalmente el dato y la propuesta automática, si existe"), this);
        m_humanReviewed->setChecked(data.value("humanReviewed").toBool());
        form->addRow(QStringLiteral("Revisión humana"), m_humanReviewed);
        auto addField = [&](const QString &key, const QString &caption) {
            auto field = new QLineEdit(this);
            if (data.contains(key) && !data.value(key).isNull()) field->setText(data.value(key).toString());
            m_fields.insert(key, field); form->addRow(caption, field);
        };
        addField("longitude", QStringLiteral("Longitud WGS84 (grados)"));
        addField("latitude", QStringLiteral("Latitud WGS84 (grados)"));
        addField("height", QStringLiteral("Altura (separada de XY)"));
        addField("heightReference", QStringLiteral("Referencia de altura / unidad"));
        addField("depthTop", QStringLiteral("Profundidad inicial"));
        addField("depthBottom", QStringLiteral("Profundidad final"));
        m_unit = new QComboBox(this); m_unit->addItems({"cm", "m"});
        m_unit->setCurrentText(data.value("depthUnit", "cm").toString());
        form->addRow(QStringLiteral("Unidad de profundidad"), m_unit);
        addField("category", QStringLiteral("Categoría / material"));
        addField("quantity", QStringLiteral("Cantidad (vacío = sin dato)"));
        addField("uncertainty", QStringLiteral("Incertidumbre / pasaje ilegible"));
        addField("source", QStringLiteral("Procedencia / fuente"));
        m_actor = new QLineEdit(QSettings().value("workspace/responsible").toString(), this);
        form->addRow(QStringLiteral("&Responsable de este cambio"), m_actor);
        m_reason = new QLineEdit(this);
        m_reason->setPlaceholderText(QStringLiteral("Indica por qué se registra o corrige el dato"));
        form->addRow(QStringLiteral("&Motivo"), m_reason);
        auto hint = new QLabel(QStringLiteral("Los campos numéricos vacíos se conservan como datos ausentes; un 0 se guarda como cero. La revisión humana y el avance arqueológico son estados distintos."), this);
        hint->setWordWrap(true); form->addRow(hint);

        auto diary = new QWidget(this); auto diaryLayout = new QVBoxLayout(diary);
        auto sourceForm = new QFormLayout;
        m_medium = new QComboBox(this); m_medium->addItem(QStringLiteral("Selecciona el original"), QString());
        for (const auto &value : store.records("medium")) {
            const auto medium = value.toMap(); m_medium->addItem(recordLabel(medium), medium.value("id"));
        }
        selectCombo(m_medium, data.value("mediumId").toString());
        sourceForm->addRow(QStringLiteral("&Medio original"), m_medium);
        m_page = new QLineEdit(data.value("page").toString(), this);
        m_start = new QLineEdit(data.value("startSeconds").toString(), this);
        m_end = new QLineEdit(data.value("endSeconds").toString(), this);
        auto anchor = new QWidget(this); auto anchorLayout = new QHBoxLayout(anchor); anchorLayout->setContentsMargins(0,0,0,0);
        anchorLayout->addWidget(new QLabel(QStringLiteral("Página"), this)); anchorLayout->addWidget(m_page);
        anchorLayout->addWidget(new QLabel(QStringLiteral("Inicio (s)"), this)); anchorLayout->addWidget(m_start);
        anchorLayout->addWidget(new QLabel(QStringLiteral("Fin (s)"), this)); anchorLayout->addWidget(m_end);
        sourceForm->addRow(QStringLiteral("Ubicación del fragmento"), anchor); diaryLayout->addLayout(sourceForm);
        auto editors = new QSplitter(this);
        auto originalContainer = new QWidget(this); auto originalLayout = new QVBoxLayout(originalContainer);
        originalLayout->addWidget(new QLabel(QStringLiteral("Original — vista local"), this));
        m_originalPreview = new QStackedWidget(this);
        m_originalText = new QPlainTextEdit(this); m_originalText->setReadOnly(true);
        auto imageScroll = new QScrollArea(this); imageScroll->setWidgetResizable(true);
        m_originalImage = new QLabel(this); m_originalImage->setAlignment(Qt::AlignCenter); imageScroll->setWidget(m_originalImage);
        m_originalPreview->addWidget(m_originalText); m_originalPreview->addWidget(imageScroll); originalLayout->addWidget(m_originalPreview);
        auto openOriginal = new QPushButton(QStringLiteral("Abrir original en su aplicación"), this); originalLayout->addWidget(openOriginal);
        connect(openOriginal, &QPushButton::clicked, this, [this] { if (!m_sourcePath.isEmpty()) QDesktopServices::openUrl(QUrl::fromLocalFile(m_sourcePath)); });
        auto transcriptContainer = new QWidget(this); auto transcriptLayout = new QVBoxLayout(transcriptContainer);
        transcriptLayout->addWidget(new QLabel(QStringLiteral("Transcripción humana"), this));
        m_transcript = new QPlainTextEdit(data.value("text").toString(), this); m_transcript->setObjectName("transcriptText");
        transcriptLayout->addWidget(m_transcript);
        transcriptLayout->addWidget(new QLabel(QStringLiteral("Propuesta automática (se conserva separada)"), this));
        m_proposal = new QPlainTextEdit(data.value("proposal").toString(), this); m_proposal->setReadOnly(true);
        m_proposal->setMaximumHeight(120); transcriptLayout->addWidget(m_proposal);
        editors->addWidget(originalContainer); editors->addWidget(transcriptContainer); diaryLayout->addWidget(editors);
        auto diaryHint = new QLabel(QStringLiteral("Fotografías y texto se previsualizan aquí. Audio, video y otros documentos se abren a solicitud en su aplicación local. La transcripción manual funciona sin conexión; los motores OCR y voz se configuran en el Hub."), this);
        diaryHint->setWordWrap(true); diaryLayout->addWidget(diaryHint);
        tabs->addTab(diary, QStringLiteral("Diario y original"));
        connect(m_medium, &QComboBox::currentIndexChanged, this, [this] { previewOriginal(); });
        previewOriginal();

        auto capture = new QWidget(this); auto captureForm = new QFormLayout(capture);
        m_method = new QComboBox(this); m_method->addItem(QStringLiteral("Fotogrametría"), "photogrammetry"); m_method->addItem("RTI", "rti");
        selectCombo(m_method, data.value("method", "photogrammetry").toString());
        captureForm->addRow(QStringLiteral("Método"), m_method);
        m_software = new QLineEdit(data.value("software").toString(), this); captureForm->addRow(QStringLiteral("Software y versión"), m_software);
        m_scale = new QLineEdit(data.value("scaleValue").toString(), this);
        m_scaleUnit = new QComboBox(this); m_scaleUnit->addItems({"mm", "cm", "m"}); m_scaleUnit->setCurrentText(data.value("scaleUnit", "cm").toString());
        auto scaleRow = new QWidget(this); auto scaleLayout = new QHBoxLayout(scaleRow); scaleLayout->setContentsMargins(0,0,0,0); scaleLayout->addWidget(m_scale); scaleLayout->addWidget(m_scaleUnit);
        captureForm->addRow(QStringLiteral("Escala conocida"), scaleRow);
        m_inputs = new QListWidget(this); m_inputs->setMaximumHeight(120);
        const auto inputIds = data.value("inputs").toStringList();
        for (const auto &value : store.records("medium")) {
            const auto medium = value.toMap(); auto item = new QListWidgetItem(recordLabel(medium), m_inputs);
            item->setData(Qt::UserRole, medium.value("id")); item->setFlags(item->flags() | Qt::ItemIsUserCheckable);
            item->setCheckState(inputIds.contains(medium.value("id").toString()) ? Qt::Checked : Qt::Unchecked);
        }
        captureForm->addRow(QStringLiteral("Archivos de entrada"), m_inputs);
        m_parameters = new QPlainTextEdit(pretty(data.value("parameters").toMap()), this); m_parameters->setMaximumHeight(100);
        captureForm->addRow(QStringLiteral("Parámetros (objeto JSON)"), m_parameters);
        m_stages = new QPlainTextEdit(pretty(data.value("stages").toList()), this); m_stages->setMaximumHeight(100);
        captureForm->addRow(QStringLiteral("Etapas (lista JSON)"), m_stages);
        m_quality = new QPlainTextEdit(pretty(data.value("qualityChecks").toMap()), this); m_quality->setMaximumHeight(100);
        captureForm->addRow(QStringLiteral("Controles de calidad (objeto JSON)"), m_quality);
        auto captureHint = new QLabel(QStringLiteral("Esta ficha gestiona y documenta la captura. Guardarla no ejecuta reconstrucción ni RTI. Adjunta modelos e informes desde Medios o Entregables."), this);
        captureHint->setWordWrap(true); captureForm->addRow(captureHint);
        tabs->addTab(capture, QStringLiteral("Captura / RTI"));
        auto advanced = new QWidget(this); auto advancedLayout = new QVBoxLayout(advanced);
        advancedLayout->addWidget(new QLabel(QStringLiteral("Datos adicionales (objeto JSON). Los campos de la ficha tienen prioridad. Las claves sin editar se conservan."), this));
        m_extra = new QPlainTextEdit(pretty(data), this); advancedLayout->addWidget(m_extra);
        tabs->addTab(advanced, QStringLiteral("Datos adicionales"));
        auto updateTabs = [this,tabs] {
            const auto kind = m_kind->currentData().toString(); tabs->setTabEnabled(1, kind == "transcript"); tabs->setTabEnabled(2, kind == "capture");
        };
        connect(m_kind, &QComboBox::currentIndexChanged, this, updateTabs); updateTabs();
        if (m_record.value("kind") == "transcript") tabs->setCurrentIndex(1);
        if (m_record.value("kind") == "capture") tabs->setCurrentIndex(2);
        m_error = new QLabel(this); m_error->setWordWrap(true); m_error->setAccessibleName(QStringLiteral("Resultado de validación")); root->addWidget(m_error);
        auto buttons = new QDialogButtonBox(QDialogButtonBox::Save | QDialogButtonBox::Cancel, this);
        buttons->button(QDialogButtonBox::Save)->setText(QStringLiteral("&Guardar"));
        buttons->button(QDialogButtonBox::Cancel)->setText(QStringLiteral("&Cancelar")); root->addWidget(buttons);
        connect(buttons, &QDialogButtonBox::accepted, this, [this] { save(); }); connect(buttons, &QDialogButtonBox::rejected, this, &QDialog::reject);
        auto saveShortcut = new QShortcut(QKeySequence::Save, this); connect(saveShortcut, &QShortcut::activated, this, [this] { save(); });
    }
    QString savedId() const { return m_saved; }
private:
    void previewOriginal() {
        m_sourcePath.clear(); m_originalText->clear(); m_originalImage->clear(); m_originalPreview->setCurrentIndex(0);
        const auto id = m_medium->currentData().toString();
        if (id.isEmpty()) { m_originalText->setPlainText(QStringLiteral("Selecciona un medio del proyecto para revisar el original.")); return; }
        for (const auto &value : m_store.mediaLinks()) {
            const auto medium = value.toMap();
            if (medium.value("id").toString() != id) continue;
            const auto data = medium.value("data").toMap();
            m_sourcePath = medium.value("resolvedPath", medium.value("path", data.value("path"))).toString();
            if (m_sourcePath.isEmpty()) m_sourcePath = data.value("externalPath", data.value("relativePath")).toString();
            if (QDir::isRelativePath(m_sourcePath)) m_sourcePath = QDir(m_store.directory()).filePath(m_sourcePath);
            break;
        }
        const QFileInfo info(m_sourcePath);
        if (!info.isFile()) { m_originalText->setPlainText(QStringLiteral("Enlace no disponible. Usa «Revisar medios» para localizar el archivo.\n%1").arg(m_sourcePath)); return; }
        const QString suffix = info.suffix().toLower();
        if (QStringList{"png","jpg","jpeg","bmp","gif","webp"}.contains(suffix)) {
            QImageReader reader(m_sourcePath);reader.setAutoTransform(true);
            const auto size=reader.size();if(size.isValid()&&(size.width()>1200||size.height()>1200))reader.setScaledSize(size.scaled(1200,1200,Qt::KeepAspectRatio));
            const auto image=QPixmap::fromImage(reader.read());
            if (!image.isNull()) { m_originalImage->setPixmap(image.scaled(1200,1200,Qt::KeepAspectRatio,Qt::SmoothTransformation)); m_originalPreview->setCurrentIndex(1); return; }
        }
        if (QStringList{"txt","md","csv","json","log"}.contains(suffix)) {
            QFile file(m_sourcePath); if (file.open(QIODevice::ReadOnly)) { m_originalText->setPlainText(QString::fromUtf8(file.read(2*1024*1024))); return; }
        }
        m_originalText->setPlainText(QStringLiteral("Original: %1\nTamaño: %2 bytes\n\nAbre este archivo en su aplicación para revisar audio, video, PDF u otros documentos.").arg(m_sourcePath).arg(info.size()));
    }
    double number(const QString &text, const QString &field) const {
        bool ok = false; auto normalized = text.trimmed();
        if (normalized.contains(',') && !normalized.contains('.')) normalized.replace(',', '.');
        const double value = QLocale::c().toDouble(normalized, &ok);
        if (!ok || !std::isfinite(value)) throw std::runtime_error(QStringLiteral("%1: introduce un número finito sin separadores de miles.").arg(field).toStdString());
        return value;
    }
    void save() {
        try {
            if (m_actor->text().trimmed().isEmpty() || m_reason->text().trimmed().isEmpty()) throw std::runtime_error("Escribe el responsable y el motivo antes de guardar.");
            auto data = objectFromText(m_extra->toPlainText());
            data.insert("humanReviewed", m_humanReviewed->isChecked());
            const QStringList numeric{"longitude","latitude","height","depthTop","depthBottom","quantity"};
            for (auto it = m_fields.cbegin(); it != m_fields.cend(); ++it) {
                const auto text = it.value()->text().trimmed();
                if (text.isEmpty()) data.remove(it.key());
                else data.insert(it.key(), numeric.contains(it.key()) ? QVariant(number(text, it.key())) : QVariant(text));
            }
            if (data.contains("longitude") != data.contains("latitude")) throw std::runtime_error("Introduce longitud y latitud juntas o deja ambas sin dato.");
            if (data.contains("longitude")) {
                if (qAbs(data.value("longitude").toDouble()) > 180 || qAbs(data.value("latitude").toDouble()) > 90) throw std::runtime_error("Las coordenadas exceden el rango de grados de WGS84.");
                data.insert("sourceCrs", "EPSG:4326");
            }
            if (data.contains("depthTop") || data.contains("depthBottom")) data.insert("depthUnit", m_unit->currentText());
            m_record.insert("kind", m_kind->currentData()); m_record.insert("originalId", m_original->text());
            m_record.insert("title", m_title->text()); m_record.insert("parentId", m_parent->currentData());
            m_record.insert("workState", m_work->currentData()); m_record.insert("reviewState", m_review->currentData());
            const auto kind = m_kind->currentData().toString();
            if (kind == "transcript") {
                data.insert("mediumId", m_medium->currentData()); data.insert("text", m_transcript->toPlainText());
                for (const auto &key : {"page","startSeconds","endSeconds"}) data.remove(key);
                if (!m_page->text().trimmed().isEmpty()) data.insert("page", number(m_page->text(), QStringLiteral("Página")));
                if (!m_start->text().trimmed().isEmpty()) data.insert("startSeconds", number(m_start->text(), QStringLiteral("Inicio")));
                if (!m_end->text().trimmed().isEmpty()) data.insert("endSeconds", number(m_end->text(), QStringLiteral("Fin")));
                // La propuesta automática permanece en su campo y no sustituye el texto revisado.
            }
            if (kind == "capture") {
                data.insert("method", m_method->currentData()); data.insert("software", m_software->text());
                data.insert("parameters", objectFromText(m_parameters->toPlainText())); data.insert("stages", arrayFromText(m_stages->toPlainText()));
                data.insert("qualityChecks", objectFromText(m_quality->toPlainText()));
                QStringList inputs;
                for (int i=0; i<m_inputs->count(); ++i) if (m_inputs->item(i)->checkState() == Qt::Checked) inputs << m_inputs->item(i)->data(Qt::UserRole).toString();
                data.insert("inputs", inputs);
                if (m_scale->text().trimmed().isEmpty()) { data.remove("scaleValue"); data.remove("scaleUnit"); }
                else { data.insert("scaleValue", number(m_scale->text(), QStringLiteral("Escala"))); data.insert("scaleUnit", m_scaleUnit->currentText()); }
            }
            m_record.insert("data", data);
            MediaService media(m_store);
            if (kind == "transcript") m_saved = media.saveTranscript(m_record, m_actor->text(), m_reason->text());
            else if (kind == "capture") m_saved = media.saveCapture(m_record, m_actor->text(), m_reason->text());
            else m_saved = m_store.saveRecord(m_record, m_actor->text(), m_reason->text());
            QSettings().setValue("workspace/responsible", m_actor->text()); accept();
        } catch (const std::exception &error) { m_error->setText(QStringLiteral("No se guardó: %1").arg(QString::fromUtf8(error.what()))); }
    }
    ProjectStore &m_store;
    QVariantMap m_record;
    QComboBox *m_kind{}, *m_parent{}, *m_work{}, *m_review{}, *m_unit{}, *m_medium{}, *m_method{}, *m_scaleUnit{};
    QLineEdit *m_original{}, *m_title{}, *m_actor{}, *m_reason{}, *m_page{}, *m_start{}, *m_end{}, *m_software{}, *m_scale{};
    QMap<QString,QLineEdit*> m_fields;
    QPlainTextEdit *m_extra{}, *m_transcript{}, *m_originalText{}, *m_proposal{}, *m_parameters{}, *m_stages{}, *m_quality{};
    QStackedWidget *m_originalPreview{};
    QLabel *m_originalImage{}, *m_error{};
    QListWidget *m_inputs{};
    QCheckBox *m_humanReviewed{};
    QString m_saved, m_sourcePath;
};
}

WorkspaceWindow::WorkspaceWindow(QWidget *parent) : QMainWindow(parent) {
    setObjectName("archaeologyWorkspace");
    setWindowTitle(QStringLiteral("ArchaeoHub — Espacio arqueológico %1").arg(QApplication::applicationVersion()));
    resize(1220, 800); setMinimumSize(820, 560);
    auto root = new QWidget(this); auto layout = new QHBoxLayout(root); layout->setContentsMargins(0,0,0,0);
    auto sidebar = new QWidget(this); sidebar->setObjectName("workspaceSidebar"); sidebar->setMinimumWidth(180); sidebar->setMaximumWidth(245);
    auto sidebarLayout = new QVBoxLayout(sidebar); sidebarLayout->setContentsMargins(16,24,16,16);
    auto title = new QLabel(QStringLiteral("ArchaeoHub"), this); auto titleFont = title->font(); titleFont.setPointSize(17); titleFont.setWeight(QFont::DemiBold); title->setFont(titleFont); sidebarLayout->addWidget(title);
    m_projectLabel = new QLabel(QStringLiteral("Abre o crea un proyecto\npara comenzar."), this); m_projectLabel->setWordWrap(true); sidebarLayout->addWidget(m_projectLabel);
    m_navigation = new QListWidget(this); m_navigation->setObjectName("workspaceNavigation");
    m_navigation->addItems({QStringLiteral("Resumen del proyecto"), QStringLiteral("Pozos y catálogo"), QStringLiteral("Mapa local"), QStringLiteral("Centro de tareas")}); sidebarLayout->addWidget(m_navigation);
    auto offline = new QLabel(QStringLiteral("Trabajo local sin conexión\n\nDiarios, medios y capturas se gestionan desde Pozos y catálogo."), this); offline->setWordWrap(true); sidebarLayout->addWidget(offline);
    auto version = new QLabel(QStringLiteral("Versión %1").arg(QApplication::applicationVersion()), this); sidebarLayout->addWidget(version);
    layout->addWidget(sidebar);
    m_pages = new QStackedWidget(this); m_pages->addWidget(buildDashboard()); m_pages->addWidget(buildRecords()); m_pages->addWidget(buildMap()); m_pages->addWidget(buildTasks()); layout->addWidget(m_pages,1);
    setCentralWidget(root); buildMenus();
    connect(m_navigation, &QListWidget::currentRowChanged, m_pages, &QStackedWidget::setCurrentIndex); m_navigation->setCurrentRow(0);
    statusBar()->showMessage(QStringLiteral("Listo. Los proyectos se guardan fuera del directorio de instalación."));
    new QShortcut(QKeySequence::Find, this, [this] { m_navigation->setCurrentRow(1); m_search->setFocus(); m_search->selectAll(); });
    new QShortcut(QKeySequence::Save, this, [this] { editRecord(selectedRecordId()); });
}
WorkspaceWindow::~WorkspaceWindow() = default;
void WorkspaceWindow::showError(const QString &context, const std::exception &error) {
    QMessageBox::warning(this, context, QString::fromUtf8(error.what()));
    statusBar()->showMessage(QStringLiteral("%1: %2").arg(context, QString::fromUtf8(error.what())), 12000);
}
bool WorkspaceWindow::requireProject() {
    if (m_store) return true;
    QMessageBox::information(this, QStringLiteral("Proyecto requerido"), QStringLiteral("Crea o abre un proyecto desde el menú Proyecto.")); return false;
}
void WorkspaceWindow::buildMenus() {
    auto project = menuBar()->addMenu(QStringLiteral("&Proyecto"));
    project->addAction(QStringLiteral("&Nuevo proyecto…"), QKeySequence::New, this, [this] { createProject(); });
    project->addAction(QStringLiteral("&Abrir proyecto…"), QKeySequence::Open, this, [this] {
        const auto path = QFileDialog::getExistingDirectory(this, QStringLiteral("Carpeta que contiene project.sqlite")); if (path.isEmpty()) return;
        try { openProject(path); } catch (const std::exception &error) { showError(QStringLiteral("No se abrió el proyecto"), error); }
    });
    project->addSeparator();
    project->addAction(QStringLiteral("Copia de &seguridad…"), this, [this] {
        if (!requireProject()) return;
        const auto parent = QFileDialog::getExistingDirectory(this, QStringLiteral("Carpeta para guardar la copia")); if (parent.isEmpty()) return;
        const auto destination = QDir(parent).filePath(QStringLiteral("ArchaeoHub-respaldo-%1").arg(QDateTime::currentDateTimeUtc().toString("yyyyMMdd-HHmmss")));
        try {
            for(const auto &value:m_tasks->tasks())if(value.toMap().value("state")=="running") {
                QMessageBox::information(this,QStringLiteral("Hay tareas en ejecución"),QStringLiteral("Espera a que terminen o solicita su cancelación antes de crear la copia."));return;
            }
            const auto directory=m_store->directory();m_tasks.reset();m_store.reset();setEnabled(false);
            auto progress=new QProgressDialog(QStringLiteral("Creando y comprobando la copia en segundo plano…"),QString(),0,0,this);progress->setMinimumDuration(0);progress->setAutoClose(false);
            auto watcher=new QFutureWatcher<QString>(this);
            connect(watcher,&QFutureWatcher<QString>::finished,this,[this,watcher,progress,directory,destination]{
                const auto error=watcher->result();watcher->deleteLater();progress->close();progress->deleteLater();setEnabled(true);
                try{openProject(directory);}catch(const std::exception &restoreError){showError(QStringLiteral("No se reabrió el proyecto"),restoreError);}
                if(error.isEmpty())statusBar()->showMessage(QStringLiteral("Copia creada y comprobada en %1").arg(destination),15000);
                else QMessageBox::warning(this,QStringLiteral("No se creó la copia"),error);
            });
            watcher->setFuture(QtConcurrent::run([directory,destination]{try{ProjectStore store(directory);store.backup(destination);return QString();}catch(const std::exception &error){return QString::fromUtf8(error.what());}}));
        }catch(const std::exception &error){showError(QStringLiteral("No se preparó la copia"),error);}
    });
    project->addAction(QStringLiteral("&Restaurar copia en otra carpeta…"), this, [this] { restoreProject(); });
    project->addAction(QStringLiteral("Zona &horaria…"), this, [this] {
        if (!requireProject()) { return; } bool ok=false;
        const auto current=m_store->project().value("timeZone",DefaultTimeZone).toString();
        const auto zone=QInputDialog::getText(this,QStringLiteral("Zona horaria del proyecto"),QStringLiteral("Identificador IANA, por ejemplo America/Costa_Rica"),QLineEdit::Normal,current,&ok);
        if (!ok) return;
        if (!QTimeZone::isTimeZoneIdAvailable(zone.toUtf8())) { QMessageBox::warning(this,QStringLiteral("Zona no reconocida"),QStringLiteral("El identificador de zona horaria no está disponible en este sistema.")); return; }
        const auto actor=QInputDialog::getText(this,QStringLiteral("Responsable"),QStringLiteral("Responsable del cambio"),QLineEdit::Normal,QSettings().value("workspace/responsible").toString(),&ok); if (!ok) return;
        try { m_store->updateProject({{"timeZone",zone},{"revision",m_store->project().value("revision")}},actor,QStringLiteral("Cambio de zona horaria desde preferencias del proyecto")); refresh(); }
        catch (const std::exception &error) { showError(QStringLiteral("No se cambió la zona"),error); }
    });
    project->addSeparator(); project->addAction(QStringLiteral("&Salir"), QKeySequence::Quit, this, &QWidget::close);
    auto records=menuBar()->addMenu(QStringLiteral("&Registros"));
    for(int i=0;i<RecordKinds.size();++i) {
        const auto kind=RecordKinds[i];
        records->addAction(QStringLiteral("Nuevo: %1…").arg(kindLabels[i]),this,[this,kind]{editRecord({},kind);});
    }
    records->addSeparator(); records->addAction(QStringLiteral("Adjuntar &archivo…"),this,[this]{attachFile();});
    records->addAction(QStringLiteral("Revisar &medios y enlaces…"),this,[this]{reviewMedia();});
    records->addAction(QStringLiteral("Ejecutar &herramienta local…"),this,[this]{runLocalTool();});
    auto exchange=menuBar()->addMenu(QStringLiteral("&Intercambio"));
    exchange->addAction(QStringLiteral("&Importar CSV / XLSX…"),this,[this]{importData();});
    exchange->addAction(QStringLiteral("&Exportar entregable…"),QKeySequence("Ctrl+E"),this,[this]{exportData();});
    exchange->addAction(QStringLiteral("Transformar pozo seleccionado a CRTM05…"),this,[this]{transformSelected();});
    auto help=menuBar()->addMenu(QStringLiteral("&Ayuda"));
    help->addAction(QStringLiteral("Guía de uso"),this,[this]{
        const auto path=QDir(QApplication::applicationDirPath()).filePath("docs/GUIA_ARQUEOLOGICA.md");
        if(QFileInfo::exists(path)) QDesktopServices::openUrl(QUrl::fromLocalFile(path));
        else QMessageBox::information(this,QStringLiteral("Guía"),QStringLiteral("La guía se encuentra en docs/GUIA_ARQUEOLOGICA.md del código fuente o del paquete de distribución."));
    });
    help->addAction(QStringLiteral("Acerca de ArchaeoHub"),this,[this]{QMessageBox::about(this,QStringLiteral("ArchaeoHub"),QStringLiteral("Espacio arqueológico %1\nC++20 · Qt Widgets · SQLite\nFunciones principales locales sin cuenta en línea.\nEl Hub conserva sus módulos adicionales.\nCompatibilidad e integraciones: consulta el informe de pruebas de esta entrega.").arg(QApplication::applicationVersion()));});
}
QWidget *WorkspaceWindow::buildDashboard() {
    auto page=new QWidget(this); auto layout=new QVBoxLayout(page); layout->setContentsMargins(24,24,24,24);
    auto heading=new QLabel(QStringLiteral("Resumen del proyecto"),this); auto font=heading->font();font.setPointSize(20);font.setWeight(QFont::DemiBold);heading->setFont(font);layout->addWidget(heading);
    m_dashboardSummary=new QLabel(QStringLiteral("Crea o abre un proyecto para registrar pozos, niveles, materiales y medios. Cada indicador permite consultar sus registros."),this);m_dashboardSummary->setWordWrap(true);layout->addWidget(m_dashboardSummary);
    auto actions=new QHBoxLayout;addButton(actions,QStringLiteral("Nuevo proyecto"),this,[this]{createProject();});addButton(actions,QStringLiteral("Registrar pozo"),this,[this]{editRecord({},"pit");});actions->addStretch();layout->addLayout(actions);
    m_indicators=new QListWidget(this);m_indicators->setObjectName("projectIndicators");layout->addWidget(m_indicators);
    connect(m_indicators,&QListWidget::itemActivated,this,[this](QListWidgetItem *item){
        const auto filter=item->data(Qt::UserRole).toMap();selectCombo(m_kindFilter,QString());selectCombo(m_workFilter,filter.value("workState").toString());selectCombo(m_reviewFilter,filter.value("reviewState").toString());m_search->clear();m_navigation->setCurrentRow(1);refreshRecords();
    });
    layout->addWidget(new QLabel(QStringLiteral("Doble clic o Intro en un indicador para abrir los registros que lo justifican."),this));
    return page;
}
QWidget *WorkspaceWindow::buildRecords() {
    auto page=new QWidget(this);auto layout=new QVBoxLayout(page);layout->setContentsMargins(24,24,24,24);
    auto heading=new QLabel(QStringLiteral("Pozos y catálogo"),this);auto font=heading->font();font.setPointSize(20);font.setWeight(QFont::DemiBold);heading->setFont(font);layout->addWidget(heading);
    auto filters=new QHBoxLayout;
    m_search=new QLineEdit(this);m_search->setObjectName("recordSearch");m_search->setPlaceholderText(QStringLiteral("Buscar identificador, descripción o datos… (Ctrl+F)"));m_search->setAccessibleName(QStringLiteral("Buscar registros"));filters->addWidget(m_search,1);
    m_kindFilter=new QComboBox(this);fillCombo(m_kindFilter,RecordKinds,kindLabels,true);m_kindFilter->setAccessibleName(QStringLiteral("Filtrar por tipo"));filters->addWidget(m_kindFilter);
    m_workFilter=new QComboBox(this);fillCombo(m_workFilter,WorkStates,workLabels,true);m_workFilter->setAccessibleName(QStringLiteral("Filtrar avance arqueológico"));filters->addWidget(m_workFilter);
    m_reviewFilter=new QComboBox(this);fillCombo(m_reviewFilter,ReviewStates,reviewLabels,true);m_reviewFilter->setAccessibleName(QStringLiteral("Filtrar revisión"));filters->addWidget(m_reviewFilter);layout->addLayout(filters);
    auto actions=new QHBoxLayout;
    addButton(actions,QStringLiteral("Nuevo"),this,[this]{editRecord({},m_kindFilter->currentData().toString());});
    addButton(actions,QStringLiteral("Editar"),this,[this]{const auto id=selectedRecordId();if(!id.isEmpty())editRecord(id);});
    addButton(actions,QStringLiteral("Historial"),this,[this]{showHistory();});
    addButton(actions,QStringLiteral("Adjuntar"),this,[this]{attachFile();});
    addButton(actions,QStringLiteral("Importar"),this,[this]{importData();});
    addButton(actions,QStringLiteral("Exportar"),this,[this]{exportData();});actions->addStretch();layout->addLayout(actions);
    auto splitter=new QSplitter(Qt::Vertical,this);
    m_records=makeTable({QStringLiteral("ID original"),QStringLiteral("Tipo"),QStringLiteral("Descripción"),QStringLiteral("Pozo / contexto"),QStringLiteral("Trabajo"),QStringLiteral("Revisión"),QStringLiteral("Actualización")},this);m_records->setObjectName("archaeologyRecords");splitter->addWidget(m_records);
    m_records->setColumnWidth(0,115);m_records->setColumnWidth(1,150);m_records->setColumnWidth(2,210);
    m_recordPreview=new QPlainTextEdit(this);m_recordPreview->setReadOnly(true);m_recordPreview->setAccessibleName(QStringLiteral("Datos completos del registro seleccionado"));splitter->addWidget(m_recordPreview);splitter->setStretchFactor(0,4);splitter->setStretchFactor(1,1);layout->addWidget(splitter);
    connect(m_search,&QLineEdit::textChanged,this,[this]{refreshRecords();});
    for(auto combo:{m_kindFilter,m_workFilter,m_reviewFilter})connect(combo,&QComboBox::currentIndexChanged,this,[this]{refreshRecords();});
    connect(m_records,&QTableWidget::cellDoubleClicked,this,[this](int,int){editRecord(selectedRecordId());});
    connect(m_records,&QTableWidget::itemSelectionChanged,this,[this]{if(m_store){try{m_recordPreview->setPlainText(pretty(m_store->record(selectedRecordId())));}catch(...){m_recordPreview->clear();}}});
    return page;
}
QWidget *WorkspaceWindow::buildMap() {
    auto page=new QWidget(this);auto layout=new QVBoxLayout(page);layout->setContentsMargins(24,24,24,24);
    auto title=new QLabel(QStringLiteral("Mapa local de puntos — WGS84"),this);auto font=title->font();font.setPointSize(20);title->setFont(font);layout->addWidget(title);
    auto actions=new QHBoxLayout;
    addButton(actions,QStringLiteral("Cargar capa local…"),this,[this]{
        const auto path=QFileDialog::getOpenFileName(this,QStringLiteral("Capa de puntos con sistema de referencia"),{},QStringLiteral("Capas geográficas (*.gpkg *.geojson *.json *.shp);;Todos los archivos (*)"));if(path.isEmpty())return;
        auto progress=new QProgressDialog(QStringLiteral("Leyendo la capa local en segundo plano…"),QString(),0,0,this);progress->setMinimumDuration(0);progress->setAutoClose(false);
        auto watcher=new QFutureWatcher<QVariantMap>(this);
        connect(watcher,&QFutureWatcher<QVariantMap>::finished,this,[this,watcher,progress]{const auto result=watcher->result();watcher->deleteLater();progress->close();progress->deleteLater();if(result.contains("error")){QMessageBox::warning(this,QStringLiteral("No se leyó la capa"),result.value("error").toString());return;}m_localLayer=result.value("rows").toList();refreshMap();});
        watcher->setFuture(QtConcurrent::run([path]{try{return QVariantMap{{"rows",GisService::readLayer(path)}};}catch(const std::exception &error){return QVariantMap{{"error",QString::fromUtf8(error.what())}};}}));
    });
    addButton(actions,QStringLiteral("Ajustar extensión"),this,[this]{if(m_map->scene())m_map->fitInView(m_map->scene()->itemsBoundingRect().adjusted(-10,-10,10,10),Qt::KeepAspectRatio);});
    addButton(actions,QStringLiteral("Quitar capa adicional"),this,[this]{m_localLayer.clear();refreshMap();});actions->addStretch();layout->addLayout(actions);
    auto view=new MapView(this);m_map=view;view->setObjectName("localPitMap");view->setScene(new QGraphicsScene(view));view->setDragMode(QGraphicsView::ScrollHandDrag);view->setRenderHint(QPainter::Antialiasing);view->selected=[this](const QString&id){selectRecord(id);};layout->addWidget(view,1);
    m_mapSummary=new QLabel(this);m_mapSummary->setWordWrap(true);layout->addWidget(m_mapSummary);
    layout->addWidget(new QLabel(QStringLiteral("X: longitud (°) · Y: latitud (°). Plano de localización, sin mediciones métricas. Rueda: zoom; arrastrar: desplazar; doble clic: ficha. Sin mapas base de internet."),this));return page;
}
QWidget *WorkspaceWindow::buildTasks() {
    auto page=new QWidget(this);auto layout=new QVBoxLayout(page);layout->setContentsMargins(24,24,24,24);
    auto heading=new QLabel(QStringLiteral("Centro de tareas"),this);auto font=heading->font();font.setPointSize(20);heading->setFont(font);layout->addWidget(heading);
    auto actions=new QHBoxLayout;addButton(actions,QStringLiteral("Nuevo lote…"),this,[this]{enqueueTask();});
    for(const auto &entry:QList<QPair<QString,QString>>{{QStringLiteral("Iniciar"),"start"},{QStringLiteral("Cancelar"),"cancel"},{QStringLiteral("Reintentar fallidos"),"retry"},{QStringLiteral("Recuperar pendientes"),"recover"},{QStringLiteral("Finalizar manual"),"complete"}}){addButton(actions,entry.first,this,[this,code=entry.second]{runTaskAction(code);});}actions->addStretch();layout->addLayout(actions);
    auto splitter=new QSplitter(Qt::Vertical,this);
    m_taskTable=makeTable({QStringLiteral("Tarea"),QStringLiteral("Estado"),QStringLiteral("Progreso"),QStringLiteral("Responsable"),QStringLiteral("Prioridad"),QStringLiteral("Fecha")},this);m_taskTable->setObjectName("archaeologyTasks");splitter->addWidget(m_taskTable);
    m_taskItems=makeTable({QStringLiteral("Elemento"),QStringLiteral("Estado"),QStringLiteral("Resultado / error")},this);splitter->addWidget(m_taskItems);layout->addWidget(splitter,1);
    connect(m_taskTable,&QTableWidget::itemSelectionChanged,this,[this]{
        m_taskItems->setRowCount(0);if(!m_tasks)return;
        try{for(const auto &value:m_tasks->items(selectedTaskId())){const auto item=value.toMap();const int row=m_taskItems->rowCount();m_taskItems->insertRow(row);setCell(m_taskItems,row,0,item.value("path",item.value("input").toMap().value("path")).toString());setCell(m_taskItems,row,1,label(item.value("state").toString(),ProcessingStates,processLabels));const auto result=item.value("result");setCell(m_taskItems,row,2,item.value("error").toString().isEmpty()?(result.metaType().id()==QMetaType::QVariantMap?pretty(result):result.toString()):item.value("error").toString());}}
        catch(const std::exception &error){statusBar()->showMessage(QString::fromUtf8(error.what()),8000);}
    });
    auto note=new QLabel(QStringLiteral("Los lotes de huellas SHA-256 y copia se ejecutan con un trabajador en segundo plano. La cancelación conserva elementos terminados. La recuperación retoma los pendientes; el reintento procesa los fallidos. No ejecuta reconstrucciones fotogramétricas ni RTI."),this);note->setWordWrap(true);layout->addWidget(note);return page;
}
void WorkspaceWindow::openProject(const QString &directory) {
    // Se comprueba el nuevo proyecto antes de liberar el proyecto abierto.
    if(m_store&&QFileInfo(m_store->directory()).canonicalFilePath()==QFileInfo(directory).canonicalFilePath()){refresh();return;}
    auto store=std::make_unique<ProjectStore>(directory);
    auto tasks=std::make_unique<TaskService>(directory);
    m_tasks.reset();m_store=std::move(store);m_tasks=std::move(tasks);
    connect(m_tasks.get(),&TaskService::changed,this,[this]{refreshTasks();});
    QSettings().setValue("workspace/lastProject",directory);refresh();
    statusBar()->showMessage(QStringLiteral("Proyecto abierto: %1").arg(directory),10000);
}
void WorkspaceWindow::createProject() {
    bool ok=false;const auto name=QInputDialog::getText(this,QStringLiteral("Nuevo proyecto"),QStringLiteral("Nombre del proyecto"),QLineEdit::Normal,{},&ok);if(!ok||name.trimmed().isEmpty())return;
    const auto actor=QInputDialog::getText(this,QStringLiteral("Responsable"),QStringLiteral("Responsable del proyecto"),QLineEdit::Normal,QSettings().value("workspace/responsible").toString(),&ok);if(!ok||actor.trimmed().isEmpty())return;
    const auto parent=QFileDialog::getExistingDirectory(this,QStringLiteral("Carpeta donde crear el proyecto"));if(parent.isEmpty())return;
    const auto folder=QInputDialog::getText(this,QStringLiteral("Carpeta del proyecto"),QStringLiteral("Nombre de una carpeta nueva, sin separadores"),QLineEdit::Normal,name,&ok);if(!ok||folder.trimmed().isEmpty())return;
    if(folder.contains('/')||folder.contains('\\')||folder=="."||folder==".."){QMessageBox::warning(this,QStringLiteral("Carpeta no válida"),QStringLiteral("Escribe un nombre de carpeta simple, sin separadores."));return;}
    const auto path=QDir(parent).filePath(folder);
    try{{ProjectStore created(path,true,name,actor);}QSettings().setValue("workspace/responsible",actor);openProject(path);}
    catch(const std::exception &error){showError(QStringLiteral("No se creó el proyecto"),error);}
}
void WorkspaceWindow::restoreProject() {
    const auto source=QFileDialog::getExistingDirectory(this,QStringLiteral("Copia de seguridad que deseas restaurar"));if(source.isEmpty())return;
    const auto parent=QFileDialog::getExistingDirectory(this,QStringLiteral("Carpeta para el proyecto restaurado"));if(parent.isEmpty())return;
    bool ok=false;const auto folder=QInputDialog::getText(this,QStringLiteral("Carpeta de restauración"),QStringLiteral("Nombre de una carpeta nueva"),QLineEdit::Normal,QStringLiteral("Proyecto-restaurado"),&ok);if(!ok||folder.isEmpty())return;
    if(folder.contains('/')||folder.contains('\\')||folder=="."||folder==".."){QMessageBox::warning(this,QStringLiteral("Carpeta no válida"),QStringLiteral("Utiliza un nombre de carpeta simple."));return;}
    const auto destination=QDir(parent).filePath(folder);
    try{ProjectStore::restore(source,destination);openProject(destination);statusBar()->showMessage(QStringLiteral("Copia restaurada y proyecto abierto."),12000);}
    catch(const std::exception &error){showError(QStringLiteral("No se restauró la copia"),error);}
}
void WorkspaceWindow::refresh() {
    if(!m_store)return;
    const auto project=m_store->project();
    const QString demo=project.value("demo").toBool()?QStringLiteral("\nDATOS DE DEMOSTRACIÓN"):QString();
    m_projectLabel->setText(project.value("name").toString()+demo+"\n"+project.value("timeZone",DefaultTimeZone).toString());
    setWindowTitle(QStringLiteral("%1 — ArchaeoHub %2").arg(project.value("name").toString(),QApplication::applicationVersion()));
    const auto rows=m_store->records();int planned=0,executed=0,verified=0,pending=0,flagged=0,validated=0,rejected=0;
    for(const auto &value:rows){const auto r=value.toMap();const auto work=r.value("workState").toString();const auto review=r.value("reviewState").toString();planned+=work=="planned";executed+=work=="executed";verified+=work=="verified";pending+=review=="pending";flagged+=review=="flagged";validated+=review=="validated";rejected+=review=="rejected";}
    m_dashboardSummary->setText(QStringLiteral("%1 registros · %2 planificados · %3 ejecutados · %4 verificados\nRevisión: %5 pendientes, %6 observados, %7 validados, %8 rechazados.\nCada registro se cuenta una vez en su estado de trabajo y una vez en su estado de revisión.").arg(rows.size()).arg(planned).arg(executed).arg(verified).arg(pending).arg(flagged).arg(validated).arg(rejected));
    m_indicators->clear();
    auto indicator=[this](const QString &caption,int count,const QVariantMap &filter){auto item=new QListWidgetItem(QStringLiteral("%1   %2 registros").arg(caption).arg(count),m_indicators);item->setData(Qt::UserRole,filter);};
    indicator(QStringLiteral("Todos los registros"),rows.size(),{});
    for(int i=0;i<WorkStates.size();++i)indicator(workLabels[i],QList<int>{planned,executed,verified}[i],{{"workState",WorkStates[i]}});
    for(int i=0;i<ReviewStates.size();++i)indicator(reviewLabels[i],QList<int>{pending,flagged,validated,rejected}[i],{{"reviewState",ReviewStates[i]}});
    refreshRecords();refreshTasks();refreshMap();
}
QString WorkspaceWindow::selectedRecordId() const {return m_records->currentRow()>=0&&m_records->item(m_records->currentRow(),0)?m_records->item(m_records->currentRow(),0)->data(Qt::UserRole).toString():QString();}
QString WorkspaceWindow::selectedTaskId() const {return m_taskTable->currentRow()>=0&&m_taskTable->item(m_taskTable->currentRow(),0)?m_taskTable->item(m_taskTable->currentRow(),0)->data(Qt::UserRole).toString():QString();}
void WorkspaceWindow::refreshRecords() {
    const auto selected=selectedRecordId();m_records->setRowCount(0);if(!m_store)return;
    try{
        const auto all=m_store->records();QMap<QString,QString> names;for(const auto &v:all){const auto r=v.toMap();names.insert(r.value("id").toString(),r.value("originalId").toString());}
        const auto query=m_search->text().trimmed();const auto zone=m_store->project().value("timeZone",DefaultTimeZone).toString();
        for(const auto &value:all){const auto r=value.toMap();
            if(!m_kindFilter->currentData().toString().isEmpty()&&r.value("kind")!=m_kindFilter->currentData())continue;
            if(!m_workFilter->currentData().toString().isEmpty()&&r.value("workState")!=m_workFilter->currentData())continue;
            if(!m_reviewFilter->currentData().toString().isEmpty()&&r.value("reviewState")!=m_reviewFilter->currentData())continue;
            if(!query.isEmpty()&&!pretty(r).contains(query,Qt::CaseInsensitive))continue;
            const int row=m_records->rowCount();m_records->insertRow(row);const auto id=r.value("id").toString();
            setCell(m_records,row,0,r.value("originalId").toString(),id);setCell(m_records,row,1,label(r.value("kind").toString(),RecordKinds,kindLabels));setCell(m_records,row,2,r.value("title").toString());setCell(m_records,row,3,names.value(r.value("parentId").toString(),QStringLiteral("Proyecto")));setCell(m_records,row,4,label(r.value("workState").toString(),WorkStates,workLabels));setCell(m_records,row,5,label(r.value("reviewState").toString(),ReviewStates,reviewLabels));setCell(m_records,row,6,displayDate(r.value("updatedAt"),zone));
            if(id==selected)m_records->selectRow(row);
        }
    }catch(const std::exception &error){statusBar()->showMessage(QString::fromUtf8(error.what()),10000);}
}
void WorkspaceWindow::editRecord(const QString &id,const QString &kind) {
    if(!requireProject())return;
    try{
        auto record=id.isEmpty()?QVariantMap{{"kind",kind.isEmpty()?"pit":kind},{"workState","planned"},{"reviewState","pending"}}:m_store->record(id);
        if(id.isEmpty()&&record.value("kind")!="pit"&&!selectedRecordId().isEmpty())record.insert("parentId",selectedRecordId());
        RecordEditor dialog(*m_store,record,this);
        if(dialog.exec()==QDialog::Accepted){refresh();selectRecord(dialog.savedId());statusBar()->showMessage(QStringLiteral("Registro guardado. El cambio y su motivo constan en el historial."),10000);}
    }catch(const std::exception &error){showError(QStringLiteral("No se abrió la ficha"),error);}
}
void WorkspaceWindow::selectRecord(const QString &id) {
    m_search->clear();selectCombo(m_kindFilter,{});selectCombo(m_workFilter,{});selectCombo(m_reviewFilter,{});m_navigation->setCurrentRow(1);refreshRecords();
    for(int row=0;row<m_records->rowCount();++row)if(m_records->item(row,0)->data(Qt::UserRole).toString()==id){m_records->selectRow(row);m_records->scrollToItem(m_records->item(row,0));break;}
}
void WorkspaceWindow::showHistory() {
    if(!requireProject()){return;}const auto id=selectedRecordId();if(id.isEmpty())return;
    try{QDialog dialog(this);dialog.setWindowTitle(QStringLiteral("Historial y procedencia"));dialog.resize(850,600);auto layout=new QVBoxLayout(&dialog);auto text=new QPlainTextEdit(pretty(m_store->history(id)),&dialog);text->setReadOnly(true);layout->addWidget(text);auto close=new QDialogButtonBox(QDialogButtonBox::Close,&dialog);connect(close,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);layout->addWidget(close);dialog.exec();}
    catch(const std::exception &error){showError(QStringLiteral("No se consultó el historial"),error);}
}
void WorkspaceWindow::attachFile() {
    if(!requireProject()){return;}const auto path=QFileDialog::getOpenFileName(this,QStringLiteral("Adjuntar documento, foto, audio, video o resultado"));if(path.isEmpty())return;
    const auto choice=QMessageBox::question(this,QStringLiteral("Ubicación del archivo"),QStringLiteral("¿Copiar el archivo al proyecto?\nSí: archivo administrado incluido en las copias.\nNo: referencia externa que necesita conservar su ubicación."),QMessageBox::Yes|QMessageBox::No|QMessageBox::Cancel,QMessageBox::Yes);if(choice==QMessageBox::Cancel)return;
    bool ok=false;const auto actor=QInputDialog::getText(this,QStringLiteral("Responsable"),QStringLiteral("Responsable del archivo"),QLineEdit::Normal,QSettings().value("workspace/responsible").toString(),&ok);if(!ok)return;
    const auto parentId=selectedRecordId();const bool managed=choice==QMessageBox::Yes;
    runStoreJob(QStringLiteral("Adjuntando y verificando archivo…"),[parentId,path,managed,actor](ProjectStore &store){return QVariantMap{{"id",store.attachFile(parentId,path,managed,actor)}};},[this](const QVariantMap &result){selectRecord(result.value("id").toString());statusBar()->showMessage(QStringLiteral("Archivo vinculado al proyecto."),10000);});
}
void WorkspaceWindow::reviewMedia() {
    if(!requireProject())return;
    try{
        QDialog dialog(this);dialog.setWindowTitle(QStringLiteral("Medios y enlaces externos"));dialog.resize(900,520);auto layout=new QVBoxLayout(&dialog);auto table=makeTable({QStringLiteral("Identificador"),QStringLiteral("Estado"),QStringLiteral("Ubicación")},&dialog);layout->addWidget(table);
        auto load=[this,table]{table->setRowCount(0);for(const auto &v:m_store->mediaLinks()){const auto r=v.toMap();const auto data=r.value("data").toMap();const auto path=r.value("resolvedPath",r.value("path",data.value("path"))).toString();const int row=table->rowCount();table->insertRow(row);setCell(table,row,0,r.value("originalId",r.value("id")).toString(),r.value("id").toString());setCell(table,row,1,r.value("exists").toBool()?QStringLiteral("Disponible"):QStringLiteral("No localizado"));setCell(table,row,2,path);}};load();
        auto actions=new QHBoxLayout;addButton(actions,QStringLiteral("Localizar archivo…"),&dialog,[this,table,load,&dialog]{const int row=table->currentRow();if(row<0)return;const auto path=QFileDialog::getOpenFileName(&dialog,QStringLiteral("Nueva ubicación del mismo archivo"));if(path.isEmpty())return;bool ok=false;const auto actor=QInputDialog::getText(&dialog,QStringLiteral("Responsable"),QStringLiteral("Responsable de la relocalización"),QLineEdit::Normal,QSettings().value("workspace/responsible").toString(),&ok);if(!ok)return;try{m_store->relocateMedia(table->item(row,0)->data(Qt::UserRole).toString(),path,actor);load();refresh();}catch(const std::exception &error){showError(QStringLiteral("No se relocalizó el archivo"),error);}});actions->addStretch();layout->addLayout(actions);dialog.exec();
    }catch(const std::exception &error){showError(QStringLiteral("No se revisaron los enlaces"),error);}
}
void WorkspaceWindow::runLocalTool() {
    if (!requireProject()) return;
    const auto recordId = selectedRecordId();
    try {
        const auto record = m_store->record(recordId);
        const auto kind = record.value("kind").toString();
        if (kind != "transcript" && kind != "capture") {
            QMessageBox::information(this, QStringLiteral("Herramienta local"),
                QStringLiteral("Selecciona un fragmento de diario o una captura de fotogrametría o RTI."));
            return;
        }
        const auto directory = m_store->directory();
        const auto values = record.value("data").toMap();
        const auto inputIds = kind == "transcript" ? QStringList{values.value("mediumId").toString()}
                                                    : values.value("inputs").toStringList();
        QStringList inputPaths;
        for (const auto &medium : m_store->mediaLinks()) {
            const auto item = medium.toMap();
            if (item.value("exists").toBool() && inputIds.contains(item.value("id").toString()))
                inputPaths << QDir::toNativeSeparators(item.value("resolvedPath").toString());
        }

        QDialog dialog(this);
        dialog.setWindowTitle(QStringLiteral("Ejecutar herramienta local"));
        dialog.resize(720, 380);
        auto *form = new QFormLayout(&dialog);
        auto *description = new QLabel(QStringLiteral("Usa una herramienta de línea de comandos. Se ejecutará en la carpeta del proyecto y tendrá hasta 60 segundos. Para transcribir, la salida debe ser texto UTF-8."), &dialog);
        description->setWordWrap(true);
        form->addRow(description);
        auto *programRow = new QHBoxLayout;
        auto *program = new QLineEdit(QSettings().value("workspace/localToolProgram").toString(), &dialog);
        programRow->addWidget(program, 1);
        addButton(programRow, QStringLiteral("Buscar…"), &dialog, [&dialog, program] {
            const auto path = QFileDialog::getOpenFileName(&dialog, QStringLiteral("Ejecutable de la herramienta"),
                program->text(), QStringLiteral("Aplicaciones (*.exe);;Todos los archivos (*)"));
            if (!path.isEmpty()) program->setText(path);
        });
        form->addRow(QStringLiteral("&Ejecutable"), programRow);
        auto *arguments = new QPlainTextEdit(&dialog);
        arguments->setPlaceholderText(QStringLiteral("Un argumento por línea. Escribe las rutas con espacios en una sola línea, sin comillas."));
        form->addRow(QStringLiteral("&Argumentos"), arguments);
        if (!inputPaths.isEmpty()) {
            auto *insert = new QPushButton(QStringLiteral("Añadir rutas de medios vinculados"), &dialog);
            connect(insert, &QPushButton::clicked, &dialog, [arguments, inputPaths] {
                arguments->appendPlainText(inputPaths.join('\n'));
            });
            form->addRow(insert);
        }
        auto *responsible = new QLineEdit(QSettings().value("workspace/responsible").toString(), &dialog);
        form->addRow(QStringLiteral("&Responsable"), responsible);
        auto *buttons = new QDialogButtonBox(QDialogButtonBox::Ok | QDialogButtonBox::Cancel, &dialog);
        buttons->button(QDialogButtonBox::Ok)->setText(QStringLiteral("Ejecutar"));
        form->addRow(buttons);
        connect(buttons, &QDialogButtonBox::rejected, &dialog, &QDialog::reject);
        connect(buttons, &QDialogButtonBox::accepted, &dialog, [&dialog, program, responsible] {
            const QFileInfo file(program->text().trimmed());
            if (!file.isAbsolute() || !file.isFile() || responsible->text().trimmed().isEmpty()) {
                QMessageBox::warning(&dialog, QStringLiteral("Datos requeridos"),
                    QStringLiteral("Selecciona un ejecutable con ruta absoluta e indica un responsable."));
                return;
            }
            dialog.accept();
        });
        if (dialog.exec() != QDialog::Accepted) return;
        const auto executable = QFileInfo(program->text().trimmed()).absoluteFilePath();
        const auto args = arguments->toPlainText().split('\n', Qt::SkipEmptyParts);
        const auto actor = responsible->text().trimmed();
        QSettings().setValue("workspace/localToolProgram", executable);

        auto *progress = new QProgressDialog(QStringLiteral("Ejecutando herramienta local…"), QString(), 0, 0, this);
        progress->setWindowModality(Qt::WindowModal);
        progress->setWindowFlag(Qt::WindowCloseButtonHint, false);
        progress->setMinimumDuration(0);
        progress->setAutoClose(false);
        auto *watcher = new QFutureWatcher<QVariantMap>(this);
        connect(watcher, &QFutureWatcher<QVariantMap>::finished, this, [this, watcher, progress, recordId, directory, actor] {
            const auto result = watcher->result();
            watcher->deleteLater();
            progress->close();
            progress->deleteLater();
            finishLocalTool(recordId, directory, actor, result);
        });
        progress->show();
        watcher->setFuture(QtConcurrent::run([executable, args, directory] {
            const auto started = QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs);
            try { return MediaService::runLocalTool(executable, args, directory); }
            catch (const std::exception &error) {
                return QVariantMap{{"program", executable}, {"state", "failed"}, {"startedAt", started},
                    {"finishedAt", QDateTime::currentDateTimeUtc().toString(Qt::ISODateWithMs)},
                    {"error", QString::fromUtf8(error.what())}};
            }
        }));
    } catch (const std::exception &error) { showError(QStringLiteral("No se preparó la herramienta local"), error); }
}

void WorkspaceWindow::finishLocalTool(const QString &recordId, const QString &directory, const QString &actor,
                                      const QVariantMap &result) {
    try {
        if (!m_store || m_store->directory() != directory) return;
        auto record = m_store->record(recordId);
        auto values = record.value("data").toMap();
        auto metadata = result;
        metadata.remove("stdout");
        metadata.remove("stderr");
        if (record.value("kind") == "capture") {
            auto runs = values.value("toolRuns").toList();
            metadata.insert("inputIds", values.value("inputs"));
            runs.append(metadata);
            values.insert("toolRuns", runs);
            record.insert("data", values);
            MediaService(*m_store).saveCapture(record, actor, QStringLiteral("Ejecución de herramienta local"));
            refreshRecords();
        }

        const auto output = result.value("stdout").toString();
        const auto state = result.value("state").toString();
        const bool canSaveProposal = record.value("kind") == "transcript" && state == "completed"
            && result.value("stdoutUtf8").toBool() && !result.value("outputTruncated").toBool() && !output.trimmed().isEmpty();
        QDialog dialog(this);
        dialog.setWindowTitle(QStringLiteral("Resultado de la herramienta local"));
        dialog.resize(740, 480);
        auto *layout = new QVBoxLayout(&dialog);
        auto summary = label(state, ProcessingStates, processLabels);
        if (result.contains("exitCode")) summary += QStringLiteral(". Código de salida: %1").arg(result.value("exitCode").toInt());
        if (result.value("outputTruncated").toBool()) summary += QStringLiteral(". Salida recortada al límite de 1 MiB por canal.");
        if (!result.value("error").toString().isEmpty()) summary += QStringLiteral("\n") + result.value("error").toString();
        if (canSaveProposal) summary += QStringLiteral("\nPuedes guardar esta salida como propuesta en un fragmento nuevo vinculado al original.");
        auto *heading = new QLabel(summary, &dialog);
        heading->setTextFormat(Qt::PlainText);
        heading->setWordWrap(true);
        layout->addWidget(heading);
        auto *tabs = new QTabWidget(&dialog);
        auto *stdoutText = new QPlainTextEdit(output, tabs);
        auto *stderrText = new QPlainTextEdit(result.value("stderr").toString(), tabs);
        stdoutText->setReadOnly(true);
        stderrText->setReadOnly(true);
        tabs->addTab(stdoutText, QStringLiteral("Salida"));
        tabs->addTab(stderrText, QStringLiteral("Mensajes"));
        if (state == "failed" && !stderrText->toPlainText().isEmpty()) tabs->setCurrentIndex(1);
        layout->addWidget(tabs);
        auto *buttons = new QDialogButtonBox(QDialogButtonBox::Close, &dialog);
        connect(buttons, &QDialogButtonBox::rejected, &dialog, &QDialog::reject);
        if (canSaveProposal) {
            buttons->addButton(QStringLiteral("Guardar como propuesta"), QDialogButtonBox::AcceptRole);
            connect(buttons, &QDialogButtonBox::accepted, &dialog, &QDialog::accept);
        }
        layout->addWidget(buttons);
        if (dialog.exec() != QDialog::Accepted || !canSaveProposal) return;

        QVariantMap proposal{{"origin", "automatic"}, {"source", QFileInfo(result.value("program").toString()).fileName()},
                             {"proposal", output}, {"toolRun", metadata}};
        for (const auto &anchor : QStringList{"mediumId", "page", "startSeconds", "endSeconds"})
            if (values.contains(anchor)) proposal.insert(anchor, values.value(anchor));
        const auto original = record.value("originalId").toString();
        const auto proposalId = original.left(160) + "-propuesta-" + QUuid::createUuid().toString(QUuid::WithoutBraces).left(8);
        const auto saved = MediaService(*m_store).saveTranscript(
            {{"kind", "transcript"}, {"originalId", proposalId}, {"title", QStringLiteral("Propuesta para %1").arg(original)},
             {"parentId", record.value("parentId")}, {"links", QStringList{recordId}},
             {"reviewState", "pending"}, {"data", proposal}}, actor, QStringLiteral("Incorporación explícita de propuesta automática"));
        refresh();
        selectRecord(saved);
        statusBar()->showMessage(QStringLiteral("Propuesta guardada para revisión humana."), 12000);
    } catch (const std::exception &error) { showError(QStringLiteral("No se guardó el resultado de la herramienta"), error); }
}

void WorkspaceWindow::importData() {
    if(!requireProject())return;
    const auto path=QFileDialog::getOpenFileName(this,QStringLiteral("Vista previa de importación"),{},QStringLiteral("Tablas CSV / XLSX (*.csv *.xlsx)"));if(path.isEmpty())return;
    auto progress=new QProgressDialog(QStringLiteral("Leyendo la tabla en segundo plano…"),QString(),0,0,this);progress->setWindowTitle(QStringLiteral("Importación"));progress->setMinimumDuration(0);progress->setAutoClose(false);
    auto watcher=new QFutureWatcher<QVariantMap>(this);
    const auto projectDirectory=m_store->directory();
    connect(watcher,&QFutureWatcher<QVariantMap>::finished,this,[this,watcher,progress,projectDirectory]{
        progress->close();progress->deleteLater();const auto result=watcher->result();watcher->deleteLater();
        if(result.contains("error")){QMessageBox::warning(this,QStringLiteral("No se leyó la tabla"),result.value("error").toString());return;}
        if(!m_store||m_store->directory()!=projectDirectory){QMessageBox::information(this,QStringLiteral("Importación detenida"),QStringLiteral("El proyecto abierto cambió. Vuelve a importar en el proyecto correcto."));return;}
        const auto columns=result.value("columns").toStringList();const auto sourceRows=result.value("rows").toList();
        QDialog dialog(this);dialog.setWindowTitle(QStringLiteral("Vista previa y asignación de columnas"));dialog.resize(1100,750);auto layout=new QVBoxLayout(&dialog);
        auto instructions=new QLabel(QStringLiteral("%1 filas leídas. Asigna el identificador original como texto y revisa los tipos antes de confirmar. Las filas rechazadas conservarán su motivo en el informe.").arg(sourceRows.size()),&dialog);instructions->setWordWrap(true);layout->addWidget(instructions);
        auto preview=makeTable(columns,&dialog);const int visibleRows=qMin<qsizetype>(sourceRows.size(),100);preview->setRowCount(visibleRows);
        for(int i=0;i<visibleRows;++i){const auto row=sourceRows[i].toMap();for(int j=0;j<columns.size();++j)setCell(preview,i,j,row.value(columns[j]).toString());}layout->addWidget(preview,1);
        auto form=new QFormLayout;auto kind=new QComboBox(&dialog);fillCombo(kind,RecordKinds,kindLabels);selectCombo(kind,m_kindFilter->currentData().toString());form->addRow(QStringLiteral("Tipo de registros"),kind);
        auto parent=new QComboBox(&dialog);parent->addItem(QStringLiteral("Proyecto (pozos sin padre)"),QString());for(const auto &v:m_store->records()){const auto r=v.toMap();if(r.value("kind")=="pit"||r.value("kind")=="context")parent->addItem(recordLabel(r),r.value("id"));}form->addRow(QStringLiteral("Pozo / contexto para estas filas"),parent);
        auto mapping=new QTableWidget(0,2,&dialog);mapping->setHorizontalHeaderLabels({QStringLiteral("Campo de destino"),QStringLiteral("Columna fuente")});mapping->horizontalHeader()->setStretchLastSection(true);mapping->verticalHeader()->setVisible(false);mapping->setMaximumHeight(205);
        const QList<QPair<QString,QString>> fields{{"originalId",QStringLiteral("Identificador original (texto)")},{"title",QStringLiteral("Descripción")},{"longitude",QStringLiteral("Longitud WGS84")},{"latitude",QStringLiteral("Latitud WGS84")},{"sourceCrs",QStringLiteral("Sistema de referencia original")},{"depthTop",QStringLiteral("Profundidad inicial")},{"depthBottom",QStringLiteral("Profundidad final")},{"depthUnit",QStringLiteral("Unidad profundidad")},{"quantity",QStringLiteral("Cantidad")},{"category",QStringLiteral("Categoría")},{"uncertainty",QStringLiteral("Incertidumbre")}};
        QList<QComboBox*> mappings;
        for(const auto &field:fields){const int row=mapping->rowCount();mapping->insertRow(row);setCell(mapping,row,0,field.second,field.first);auto combo=new QComboBox(&dialog);combo->addItem(QStringLiteral("Sin asignar"),QString());for(const auto &column:columns)combo->addItem(column,column);selectCombo(combo,field.first);mapping->setCellWidget(row,1,combo);mappings<<combo;}
        form->addRow(QStringLiteral("Asignación de columnas"),mapping);
        auto declareWgs84=new QCheckBox(QStringLiteral("Declaro que las columnas longitud/latitud están en WGS84 EPSG:4326 (grados decimales)"),&dialog);
        form->addRow(declareWgs84);
        auto conflict=new QComboBox(&dialog);conflict->addItem(QStringLiteral("Rechazar duplicados y registrar motivo"),"reject");conflict->addItem(QStringLiteral("Omitir registros existentes"),"skip");conflict->addItem(QStringLiteral("Actualizar existentes (decisión explícita)"),"update");form->addRow(QStringLiteral("Conflictos de identificador"),conflict);
        auto actor=new QLineEdit(QSettings().value("workspace/responsible").toString(),&dialog);form->addRow(QStringLiteral("Responsable de importación"),actor);layout->addLayout(form);
        auto buttons=new QDialogButtonBox(QDialogButtonBox::Ok|QDialogButtonBox::Cancel,&dialog);buttons->button(QDialogButtonBox::Ok)->setText(QStringLiteral("Validar e importar"));buttons->button(QDialogButtonBox::Cancel)->setText(QStringLiteral("Cancelar"));layout->addWidget(buttons);connect(buttons,&QDialogButtonBox::accepted,&dialog,&QDialog::accept);connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);
        if(dialog.exec()!=QDialog::Accepted)return;
        if(conflict->currentData()=="update"&&QMessageBox::question(this,QStringLiteral("Actualizar registros existentes"),QStringLiteral("Los identificadores duplicados actualizarán sus registros y dejarán una nueva entrada de historial. ¿Confirmas esta resolución de conflictos?"),QMessageBox::Yes|QMessageBox::No,QMessageBox::No)!=QMessageBox::Yes)return;
        QVariantMap assignment;for(int i=0;i<fields.size();++i)if(!mappings[i]->currentData().toString().isEmpty())assignment.insert(fields[i].first,mappings[i]->currentData());
        if(!assignment.contains("originalId")){QMessageBox::warning(this,QStringLiteral("Asignación incompleta"),QStringLiteral("Asigna una columna al identificador original para importar y detectar reintentos."));return;}
        try{
            auto rows=ImportService::mapRows(sourceRows,assignment,kind->currentData().toString(),parent->currentData().toString());
            if((assignment.contains("longitude")||assignment.contains("latitude"))&&!assignment.contains("sourceCrs")&&!declareWgs84->isChecked()){QMessageBox::warning(this,QStringLiteral("Referencia de coordenadas requerida"),QStringLiteral("Asigna la columna del sistema de referencia o confirma explícitamente que las coordenadas originales están en WGS84."));return;}
            if(declareWgs84->isChecked())for(auto &value:rows){auto r=value.toMap();auto data=r.value("data").toMap();if((data.contains("longitude")||data.contains("latitude"))&&!data.contains("sourceCrs")){data.insert("sourceCrs","EPSG:4326");r.insert("data",data);value=r;}}
            const auto importedKind=kind->currentData().toString(),policy=conflict->currentData().toString(),responsible=actor->text();
            runStoreJob(QStringLiteral("Validando y guardando filas…"),[rows,importedKind,policy,responsible](ProjectStore &store){return store.importRows(importedKind,rows,policy,responsible);},[this](const QVariantMap &report){
            QDialog reportDialog(this);reportDialog.setWindowTitle(QStringLiteral("Informe de importación"));reportDialog.resize(900,600);auto reportLayout=new QVBoxLayout(&reportDialog);
            reportLayout->addWidget(new QLabel(QStringLiteral("Aceptadas: %1 · Rechazadas: %2 · Pendientes: %3").arg(report.value("acceptedCount",report.value("accepted").toList().size()).toInt()).arg(report.value("rejectedCount",report.value("rejected").toList().size()).toInt()).arg(report.value("pendingCount",report.value("pending").toList().size()).toInt()),&reportDialog));
            auto text=new QPlainTextEdit(pretty(report),&reportDialog);text->setReadOnly(true);reportLayout->addWidget(text);
            auto save=new QPushButton(QStringLiteral("Guardar informe…"),&reportDialog);reportLayout->addWidget(save);connect(save,&QPushButton::clicked,&reportDialog,[this,text]{const auto target=QFileDialog::getSaveFileName(this,QStringLiteral("Guardar informe"),QStringLiteral("Informe-importacion.json"),QStringLiteral("JSON (*.json)"));if(target.isEmpty())return;QFile file(target);if(file.open(QIODevice::WriteOnly))file.write(text->toPlainText().toUtf8());else QMessageBox::warning(this,QStringLiteral("No se guardó el informe"),file.errorString());});reportDialog.exec();});
        }catch(const std::exception &error){showError(QStringLiteral("No se completó la importación"),error);}
    });
    watcher->setFuture(QtConcurrent::run([path]{try{return ImportService::preview(path);}catch(const std::exception &error){return QVariantMap{{"error",QString::fromUtf8(error.what())}};}}));
}
void WorkspaceWindow::exportData() {
    if(!requireProject())return;
    QString selectedFilter;const auto path=QFileDialog::getSaveFileName(this,QStringLiteral("Exportar registros visibles"),QStringLiteral("Pozos.csv"),QStringLiteral("CSV UTF-8 (*.csv);;GeoJSON WGS84 (*.geojson);;GeoPackage (*.gpkg)"),&selectedFilter);if(path.isEmpty())return;
    const auto format=selectedFilter.startsWith("GeoPackage")?QString("gpkg"):selectedFilter.startsWith("GeoJSON")?QString("geojson"):QString("csv");
    QVariantList rows;
    for(int i=0;i<m_records->rowCount();++i){const auto id=m_records->item(i,0)->data(Qt::UserRole).toString();rows<<m_store->record(id);}
    if(rows.isEmpty()){QMessageBox::information(this,QStringLiteral("Sin registros"),QStringLiteral("No hay registros visibles para exportar. Revisa los filtros."));return;}
    auto progress=new QProgressDialog(QStringLiteral("Exportando %1 registros…").arg(rows.size()),QString(),0,0,this);progress->setMinimumDuration(0);progress->setAutoClose(false);
    auto watcher=new QFutureWatcher<QString>(this);connect(watcher,&QFutureWatcher<QString>::finished,this,[this,watcher,progress,path]{const auto error=watcher->result();watcher->deleteLater();progress->close();progress->deleteLater();if(error.isEmpty())statusBar()->showMessage(QStringLiteral("Exportación completada: %1").arg(path),15000);else QMessageBox::warning(this,QStringLiteral("No se completó la exportación"),error);});
    watcher->setFuture(QtConcurrent::run([rows,path,format]{try{GisService::exportRecords(rows,path,format);return QString();}catch(const std::exception &error){return QString::fromUtf8(error.what());}}));
}
void WorkspaceWindow::transformSelected() {
    if(!requireProject()){return;}const auto id=selectedRecordId();if(id.isEmpty())return;
    const auto record=m_store->record(id);const auto data=record.value("data").toMap();
    if(!data.contains("longitude")||data.value("longitude").isNull()||!data.contains("latitude")||data.value("latitude").isNull()){QMessageBox::information(this,QStringLiteral("Faltan coordenadas"),QStringLiteral("El registro necesita longitud y latitud originales en WGS84."));return;}
    if(data.value("sourceCrs","EPSG:4326")!="EPSG:4326"){QMessageBox::warning(this,QStringLiteral("Referencia no compatible"),QStringLiteral("Esta acción requiere coordenadas originales EPSG:4326. Usa el convertidor del Hub para otros sistemas."));return;}
    try{
        const auto transformed=GisService::transform(data.value("longitude").toDouble(),data.value("latitude").toDouble());
        QDialog dialog(this);dialog.setWindowTitle(QStringLiteral("WGS84 → CR05 / CRTM05"));dialog.resize(800,550);auto layout=new QVBoxLayout(&dialog);auto text=new QPlainTextEdit(pretty(transformed),&dialog);text->setReadOnly(true);layout->addWidget(text);auto note=new QLabel(QStringLiteral("Orden: longitud, latitud (grados) → este, norte (metros). Las alturas se conservan por separado. Guardar añade la operación al registro y conserva las coordenadas originales."),&dialog);note->setWordWrap(true);layout->addWidget(note);
        auto buttons=new QDialogButtonBox(QDialogButtonBox::Save|QDialogButtonBox::Cancel,&dialog);buttons->button(QDialogButtonBox::Save)->setText(QStringLiteral("Guardar transformación"));layout->addWidget(buttons);connect(buttons,&QDialogButtonBox::accepted,&dialog,&QDialog::accept);connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);if(dialog.exec()!=QDialog::Accepted)return;
        bool ok=false;const auto actor=QInputDialog::getText(this,QStringLiteral("Responsable"),QStringLiteral("Responsable del resultado"),QLineEdit::Normal,QSettings().value("workspace/responsible").toString(),&ok);if(!ok)return;
        auto updated=record;auto updatedData=data;updatedData.insert("coordinateTransformation",transformed);updated.insert("data",updatedData);m_store->saveRecord(updated,actor,QStringLiteral("Transformación horizontal documentada EPSG:4326 a EPSG:5367 mediante PROJ"));refresh();statusBar()->showMessage(QStringLiteral("Transformación y operación guardadas."),10000);
    }catch(const std::exception &error){showError(QStringLiteral("No se transformaron las coordenadas"),error);}
}
void WorkspaceWindow::refreshMap() {
    auto scene=m_map->scene();scene->clear();QVariantList rows;if(m_store)rows=m_store->records("pit");
    int displayed=0,missing=0;QVariantList points=rows;points.append(m_localLayer);
    for(const auto &value:points){const auto record=value.toMap();auto data=record.value("data").toMap();if(data.isEmpty())data=record;
        if(!data.contains("longitude")||data.value("longitude").isNull()||!data.contains("latitude")||data.value("latitude").isNull()||data.value("sourceCrs","EPSG:4326")!="EPSG:4326"){++missing;continue;}
        bool xok=false,yok=false;const auto longitude=data.value("longitude").toDouble(&xok),latitude=data.value("latitude").toDouble(&yok);if(!xok||!yok||!std::isfinite(longitude)||!std::isfinite(latitude)||qAbs(longitude)>180||qAbs(latitude)>90){++missing;continue;}
        if(!m_workFilter->currentData().toString().isEmpty()&&record.value("kind")=="pit"&&record.value("workState")!=m_workFilter->currentData())continue;
        if(!m_reviewFilter->currentData().toString().isEmpty()&&record.value("kind")=="pit"&&record.value("reviewState")!=m_reviewFilter->currentData())continue;
        const QPointF position(longitude*10000.0,-latitude*10000.0);
        const auto state=record.value("workState").toString();const QColor color=state=="verified"?QColor("#2E9B66"):state=="executed"?QColor("#0B7F6F"):QColor("#B97812");
        auto marker=scene->addEllipse(-5,-5,10,10,QPen(Qt::white,1),QBrush(color));marker->setPos(position);marker->setFlag(QGraphicsItem::ItemIgnoresTransformations);marker->setData(0,record.value("kind")=="pit"?record.value("id"):QString());
        marker->setToolTip(QStringLiteral("%1\nLongitud: %2°\nLatitud: %3°\n%4").arg(record.value("originalId",record.value("title")).toString()).arg(longitude,0,'f',7).arg(latitude,0,'f',7).arg(label(state,WorkStates,workLabels)));
        auto text=scene->addSimpleText(record.value("originalId",record.value("title")).toString());text->setPos(position);text->setFlag(QGraphicsItem::ItemIgnoresTransformations);text->setData(0,marker->data(0));++displayed;
    }
    const auto extent=scene->itemsBoundingRect();scene->setSceneRect(extent.adjusted(-15,-15,15,15));if(displayed)m_map->fitInView(scene->sceneRect(),Qt::KeepAspectRatio);
    m_mapSummary->setText(QStringLiteral("%1 puntos visibles · %2 sin coordenadas utilizables. Los filtros de avance y revisión del catálogo se aplican a los pozos del proyecto; la capa adicional se conserva como referencia.").arg(displayed).arg(missing));
}
void WorkspaceWindow::refreshTasks() {
    const auto selected=selectedTaskId();m_taskTable->setRowCount(0);if(!m_tasks)return;
    try{for(const auto &value:m_tasks->tasks()){const auto task=value.toMap();const auto options=task.value("options").toMap();const int row=m_taskTable->rowCount();m_taskTable->insertRow(row);const auto id=task.value("id").toString();setCell(m_taskTable,row,0,task.value("name").toString(),id);setCell(m_taskTable,row,1,label(task.value("state").toString(),ProcessingStates,processLabels)+(task.value("recoveryRequired").toBool()?QStringLiteral(" · recuperación pendiente"):QString()));setCell(m_taskTable,row,2,QStringLiteral("%1 % · %2 / %3").arg(qRound(task.value("progress").toDouble()*100)).arg(task.value("completed").toInt()).arg(task.value("total").toInt()));setCell(m_taskTable,row,3,task.value("responsible",options.value("responsible")).toString());setCell(m_taskTable,row,4,task.value("priority",options.value("priority")).toString());setCell(m_taskTable,row,5,task.value("dueDate",options.value("dueDate")).toString());if(id==selected)m_taskTable->selectRow(row);}}
    catch(const std::exception &error){statusBar()->showMessage(QString::fromUtf8(error.what()),8000);}
}
void WorkspaceWindow::enqueueTask() {
    if(!requireProject())return;
    QDialog dialog(this);dialog.setWindowTitle(QStringLiteral("Nuevo lote o tarea manual"));dialog.resize(600,480);auto layout=new QVBoxLayout(&dialog);auto form=new QFormLayout;
    auto name=new QLineEdit(&dialog);form->addRow(QStringLiteral("Nombre de la tarea"),name);
    auto operation=new QComboBox(&dialog);operation->addItem(QStringLiteral("Calcular huellas SHA-256 de archivos"),"hash");operation->addItem(QStringLiteral("Copiar archivos a una carpeta"),"copy");operation->addItem(QStringLiteral("Trabajo manual con confirmación humana"),"manual");form->addRow(QStringLiteral("Operación"),operation);
    auto files=new QPlainTextEdit(&dialog);files->setPlaceholderText(QStringLiteral("Una ruta de archivo por línea. Para tarea manual: una descripción por línea."));form->addRow(QStringLiteral("Elementos"),files);
    auto browse=new QPushButton(QStringLiteral("Seleccionar archivos…"),&dialog);form->addRow(browse);connect(browse,&QPushButton::clicked,&dialog,[files,&dialog]{const auto paths=QFileDialog::getOpenFileNames(&dialog,QStringLiteral("Archivos del lote"));if(!paths.isEmpty())files->setPlainText(paths.join('\n'));});
    auto destination=new QLineEdit(&dialog);form->addRow(QStringLiteral("Destino (sólo para copiar)"),destination);
    auto responsible=new QLineEdit(QSettings().value("workspace/responsible").toString(),&dialog);form->addRow(QStringLiteral("Responsable"),responsible);
    auto priority=new QComboBox(&dialog);for(int i=0;i<10;++i)priority->addItem(QStringLiteral("%1").arg(i),i);form->addRow(QStringLiteral("Prioridad (0 a 9)"),priority);
    auto due=new QLineEdit(&dialog);due->setPlaceholderText(QStringLiteral("Fecha ISO 8601, opcional"));form->addRow(QStringLiteral("Fecha límite"),due);
    auto dependencies=new QListWidget(&dialog);dependencies->setMaximumHeight(90);for(const auto &v:m_tasks->tasks()){const auto task=v.toMap();auto item=new QListWidgetItem(task.value("name").toString(),dependencies);item->setData(Qt::UserRole,task.value("id"));item->setFlags(item->flags()|Qt::ItemIsUserCheckable);item->setCheckState(Qt::Unchecked);}form->addRow(QStringLiteral("Dependencias"),dependencies);layout->addLayout(form);
    auto buttons=new QDialogButtonBox(QDialogButtonBox::Ok|QDialogButtonBox::Cancel,&dialog);buttons->button(QDialogButtonBox::Ok)->setText(QStringLiteral("Añadir a la cola"));layout->addWidget(buttons);connect(buttons,&QDialogButtonBox::accepted,&dialog,&QDialog::accept);connect(buttons,&QDialogButtonBox::rejected,&dialog,&QDialog::reject);if(dialog.exec()!=QDialog::Accepted)return;
    QVariantList items;const auto lines=files->toPlainText().split('\n',Qt::SkipEmptyParts);const auto op=operation->currentData().toString();for(const auto &line:lines){QVariantMap item{{"path",line.trimmed()}};if(op=="copy")item.insert("destination",QDir(destination->text()).filePath(QFileInfo(line.trimmed()).fileName()));if(op=="manual")item.insert("title",line.trimmed());items<<item;}
    if(op=="copy"&&(destination->text().trimmed().isEmpty()||!QDir::isAbsolutePath(destination->text()))){QMessageBox::warning(this,QStringLiteral("Destino requerido"),QStringLiteral("Indica una carpeta de destino absoluta antes de encolar una copia."));return;}
    QStringList dependencyIds;for(int i=0;i<dependencies->count();++i)if(dependencies->item(i)->checkState()==Qt::Checked)dependencyIds<<dependencies->item(i)->data(Qt::UserRole).toString();
    try{QVariantMap options{{"responsible",responsible->text()},{"priority",priority->currentData()},{"dueDate",due->text()},{"dependencies",dependencyIds}};const auto selected=selectedRecordId();if(!selected.isEmpty()&&!m_store->record(selected).isEmpty())options.insert("recordIds",QStringList{selected});m_tasks->enqueue(name->text(),items,op,options);refreshTasks();statusBar()->showMessage(QStringLiteral("Tarea guardada en la cola. Selecciónala y pulsa Iniciar."),10000);}
    catch(const std::exception &error){showError(QStringLiteral("No se creó la tarea"),error);}
}
void WorkspaceWindow::runTaskAction(const QString &action) {
    if(!m_tasks){return;}const auto id=selectedTaskId();if(id.isEmpty())return;
    try{if(action=="start")m_tasks->start(id);else if(action=="cancel")m_tasks->cancel(id);else if(action=="retry")m_tasks->retryFailed(id);else if(action=="recover")m_tasks->recover(id);else if(action=="complete") {bool ok=false;const auto note=QInputDialog::getMultiLineText(this,QStringLiteral("Finalizar tarea manual"),QStringLiteral("Describe lo ejecutado y cómo lo verificaste"),{},&ok);if(!ok)return;m_tasks->completeManual(id,true,note);}refreshTasks();}
    catch(const std::exception &error){showError(QStringLiteral("No se cambió la tarea"),error);}
}
void WorkspaceWindow::runStoreJob(const QString &title,const std::function<QVariantMap(ProjectStore &)> &job,const std::function<void(const QVariantMap &)> &finished) {
    if(!m_store)return;
    try{
        for(const auto &value:m_tasks->tasks())if(value.toMap().value("state")=="running"){QMessageBox::information(this,QStringLiteral("Hay tareas en ejecución"),QStringLiteral("Espera a que terminen o cancélalas antes de esta operación de archivos."));return;}
        const auto directory=m_store->directory();m_tasks.reset();m_store.reset();setEnabled(false);
        auto progress=new QProgressDialog(title,QString(),0,0,this);progress->setMinimumDuration(0);progress->setAutoClose(false);
        auto watcher=new QFutureWatcher<QVariantMap>(this);
        connect(watcher,&QFutureWatcher<QVariantMap>::finished,this,[this,watcher,progress,directory,finished]{
            const auto result=watcher->result();watcher->deleteLater();progress->close();progress->deleteLater();setEnabled(true);
            try{openProject(directory);}catch(const std::exception &error){showError(QStringLiteral("No se reabrió el proyecto"),error);return;}
            if(result.contains("workerError")){QMessageBox::warning(this,QStringLiteral("No se completó la operación"),result.value("workerError").toString());return;}
            finished(result);
        });
        watcher->setFuture(QtConcurrent::run([directory,job]{try{ProjectStore store(directory);return job(store);}catch(const std::exception &error){return QVariantMap{{"workerError",QString::fromUtf8(error.what())}};}}));
    }catch(const std::exception &error){showError(QStringLiteral("No se preparó la operación"),error);}
}
QVariantMap WorkspaceWindow::uiCheck() const {
    return {{"pages",m_pages->count()},{"navigationEntries",m_navigation->count()},{"recordColumns",m_records->columnCount()},{"taskColumns",m_taskTable->columnCount()},{"projectOpen",bool(m_store)},{"visibleRecords",m_records->rowCount()},{"visibleTasks",m_taskTable->rowCount()},{"timeZone",m_store?m_store->project().value("timeZone"):QVariant(DefaultTimeZone)}};
}
}
