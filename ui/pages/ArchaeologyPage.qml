import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../themes"
import "../components"

ColumnLayout {
    id: page
    objectName: "archaeologyPage"
    required property var controller
    spacing: 12

    readonly property bool opened: Boolean(controller.project.id)
    // Página visible de registros: el filtro y la paginación se resuelven en el almacén.
    readonly property var recordRows: controller.records
    readonly property var workCounts: controller.recordCounts.workState || ({})
    readonly property int recordTotal: controller.recordPage.total || 0
    readonly property int recordOffset: controller.recordPage.offset || 0
    readonly property int recordLimit: controller.recordPage.limit || 200
    property string selectedId: ""
    property string action: ""
    property url sourceFolder
    property var previewColumns: []
    property var previewRows: []
    property var importMapping: ({})
    readonly property var importFields: [
        {key:"title",label:qsTr("Título")}, {key:"longitude",label:qsTr("Longitud WGS84")},
        {key:"latitude",label:qsTr("Latitud WGS84")}, {key:"sourceCrs",label:qsTr("CRS original")},
        {key:"depthTop",label:qsTr("Profundidad inicial")}, {key:"depthBottom",label:qsTr("Profundidad final")},
        {key:"depthUnit",label:qsTr("Unidad de profundidad")}, {key:"quantity",label:qsTr("Cantidad")},
        {key:"notes",label:qsTr("Notas")}, {key:"uncertainty",label:qsTr("Incertidumbre")}
    ]
    property string taskId: ""
    property string responsible: ""
    property url localProgram
    readonly property var kinds: ["pit","context","observation","material","sample","medium","transcript","capture","deliverable"]
    readonly property var kindNames: [qsTr("Pozo"),qsTr("Nivel / contexto"),qsTr("Observación"),qsTr("Material"),qsTr("Muestra"),qsTr("Medio"),qsTr("Transcripción"),qsTr("Captura"),qsTr("Entregable")]
    readonly property var workStates: ["planned","executed","verified"]
    readonly property var workNames: [qsTr("Planificado"),qsTr("Ejecutado"),qsTr("Verificado")]
    readonly property var reviewStates: ["pending","flagged","validated","rejected"]
    readonly property var reviewNames: [qsTr("Pendiente"),qsTr("Observado"),qsTr("Validado"),qsTr("Rechazado")]
    // La selección puede quedar fuera de la página visible; entonces se consulta su ficha.
    readonly property var selected: page.recordRows.find(row => row.id === selectedId)
        || (selectedId && controller.recordCounts ? controller.recordById(selectedId) : null) || ({})
    readonly property var actor: responsible || controller.project.responsible || ""
    component Field: ColumnLayout {
        property string label: ""
        property string hint: ""
        property alias text: field.text
        spacing: 4
        Label { text: parent.label; color: Theme.body; font.pixelSize: Theme.caption }
        AppField { id: field; Layout.fillWidth: true; placeholderText: parent.hint; Accessible.name: parent.label }
    }
    component Area: ColumnLayout {
        id: areaBox
        property string label: ""
        property alias text: area.text
        spacing: 4
        Label { text: parent.label; color: Theme.body; font.pixelSize: Theme.caption }
        ScrollView {
            Layout.fillWidth: true; Layout.preferredHeight: 92; clip: true
            AppTextArea { id: area; Accessible.name: areaBox.label }
        }
    }
    function showTab(index) { tabs.currentIndex = index }
    function setChoice(control, id) {
        const index = control.model.findIndex(row => row.id === id)
        control.currentIndex = Math.max(0, index)
    }
    function numberValue(field, key, target, integer) {
        if (!field.text.trim()) { delete target[key]; return }
        const value = Number(field.text.trim().replace(",", "."))
        if (!Number.isFinite(value) || (integer && !Number.isInteger(value))) throw Error(qsTr("Revisa el valor de %1.").arg(field.label))
        target[key] = value
    }
    function mediumPath(id) {
        const medium = controller.media.find(row => row.id === id)
        if (!medium || !medium.data || !medium.data.path) return ""
        return medium.data.managed ? String(controller.project.directory || "") + "/" + medium.data.path : medium.data.path
    }
    function applyRecordFilter() {
        controller.setRecordFilter({
            kind: kindFilter.currentIndex > 0 ? kinds[kindFilter.currentIndex - 1] : "",
            workState: stateFilter.currentIndex > 0 ? workStates[stateFilter.currentIndex - 1] : "",
            search: search.text
        })
    }
    // Opciones de padre buscadas en el almacén (máximo 200). El padre actual se
    // conserva en la lista aunque el texto de búsqueda no lo incluya.
    function parentChoices(text, excludeId, currentId, contexts, emptyLabel) {
        const counts = controller.recordCounts
        const rows = controller.parentOptions(text || "", excludeId || "", contexts)
        const options = [{id: "", label: emptyLabel}]
        if (currentId && !rows.some(row => row.id === currentId)) {
            const current = controller.recordById(currentId)
            if (current.id) options.push({id: current.id, label: current.originalId + " · " + (current.title || "")})
        }
        return options.concat(rows)
    }
    readonly property var points: {
        return controller.mapPoints
                   .concat(controller.layer.map(row => ({name: row.originalId || row.title || "", longitude: row.longitude, latitude: row.latitude})))
                   .filter(row => Number.isFinite(row.longitude) && Number.isFinite(row.latitude))
    }

    function edit(row) {
        editor.record = row || ({})
        kind.currentIndex = row ? Math.max(0, kinds.indexOf(row.kind)) : 0
        recordId.text = row ? row.originalId : ""
        title.text = row ? row.title || "" : ""
        parentId.text = row ? row.parentId || "" : ""
        setChoice(reference, parentId.text)
        progress.currentIndex = row ? Math.max(0, workStates.indexOf(row.workState)) : 0
        review.currentIndex = row ? Math.max(0, reviewStates.indexOf(row.reviewState)) : 0
        const data = row ? row.data || {} : {}
        longitude.text = data.longitude ?? ""
        latitude.text = data.latitude ?? ""
        body.text = data.text || data.notes || ""
        depthTop.text = data.depthTop ?? ""
        depthBottom.text = data.depthBottom ?? ""
        depthUnit.currentIndex = data.depthUnit === "m" ? 1 : 0
        quantity.text = data.quantity ?? ""
        uncertainty.text = data.uncertainty || ""
        setChoice(originalMedium, data.mediumId || "")
        sourcePage.text = data.page ?? ""
        sourceStart.text = data.startSeconds ?? ""
        sourceEnd.text = data.endSeconds ?? ""
        humanReviewed.checked = data.humanReviewed === true
        illegible.checked = data.illegible === true
        captureMethod.currentIndex = data.method === "rti" ? 1 : 0
        scaleValue.text = data.scaleValue ?? ""
        scaleUnit.currentIndex = Math.max(0,["mm","cm","m"].indexOf(data.scaleUnit || "cm"))
        software.text = data.software || ""
        quality.text = data.qualityChecks ? JSON.stringify(data.qualityChecks) : ""
        editor.qualityOriginal = quality.text
        editor.captureInputs = data.inputs || []
        attributes.text = JSON.stringify(data, null, 2)
        editor.extra = false
        editor.error = ""
        reason.text = row ? "" : qsTr("Registro inicial")
        parentSearch.text = ""
        editor.open()
    }

    function runInput(nextAction, label, initial) {
        action = nextAction
        inputDialog.title = label
        input.text = initial || ""
        inputDialog.open()
    }

    function showResult(heading) {
        details.title = heading
        detailText.text = JSON.stringify(controller.result, null, 2)
        details.open()
    }

    RowLayout {
        Layout.fillWidth: true
        Label { text: qsTr("Espacio arqueológico"); color: Theme.ink; font.pixelSize: Theme.h1; font.weight: Font.DemiBold; Layout.fillWidth: true }
        ActionButton { text: qsTr("Abrir"); symbol: "folder"; enabled: !controller.busy; onClicked: { page.action = "open"; folders.open() } }
        ActionButton { text: qsTr("Nuevo"); variant: "primary"; symbol: "plus"; enabled: !controller.busy; onClicked: { page.action = "create"; folders.open() } }
        ActionButton { text: qsTr("Más"); onClicked: more.open()
            Menu {
                id: more
                MenuItem { text: qsTr("Cambiar responsable"); onTriggered: page.runInput("actor", text, page.actor) }
                MenuItem { text: qsTr("Crear respaldo"); enabled: page.opened && !controller.busy; onTriggered: { page.action = "backup"; folders.open() } }
                MenuItem { text: qsTr("Restaurar respaldo"); enabled: !controller.busy; onTriggered: { page.action = "restoreSource"; folders.open() } }
                MenuItem { text: qsTr("Ejecutar herramienta local"); enabled: page.opened && !controller.busy; onTriggered: toolFile.open() }
                MenuItem {
                    text: qsTr("Abrir ficha avanzada en otra ventana"); enabled: !controller.busy
                    onTriggered: {
                        const path = controller.project.directory || ""
                        if (controller.close()) hub.openArchaeologyWorkspace(path)
                    }
                }
            }
        }
    }
    Label {
        Layout.fillWidth: true; textFormat: Text.PlainText; elide: Text.ElideRight
        text: page.opened ? String(controller.project.name || "") + "  ·  " + String(controller.project.timeZone || "America/Costa_Rica")
                          : qsTr("Abre una carpeta que contiene project.sqlite o crea un proyecto.")
        color: Theme.muted
    }
    Label { visible: controller.project.demo === true; text: qsTr("DATOS DE DEMOSTRACIÓN"); color: Theme.warning; font.weight: Font.DemiBold }
    RowLayout {
        Layout.fillWidth: true; visible: page.opened
        Repeater {
            model: page.workNames
            delegate: ActionButton {
                required property int index
                required property string modelData
                text: modelData + " · " + (page.workCounts[page.workStates[index]] || 0)
                onClicked: { tabs.currentIndex = 0; stateFilter.currentIndex = index + 1 }
            }
        }
        Item { Layout.fillWidth: true }
    }
    TabBar {
        id: tabs; Layout.fillWidth: true; visible: page.opened
        TabButton { text: qsTr("Registros") }
        TabButton { text: qsTr("Mapa") }
        TabButton { text: qsTr("Tareas") }
    }
    StackLayout {
        Layout.fillWidth: true; Layout.fillHeight: true; visible: page.opened
        currentIndex: tabs.currentIndex
        ColumnLayout {
            spacing: 8
            RowLayout {
                Layout.fillWidth: true
                AppField { id: search; Layout.fillWidth: true; placeholderText: qsTr("Buscar por identificador o título"); onTextChanged: searchDelay.restart() }
                Timer { id: searchDelay; interval: 250; onTriggered: page.applyRecordFilter() }
                ComboBox { id: kindFilter; model: [qsTr("Todos los tipos")].concat(page.kindNames); Layout.preferredWidth: 145; onCurrentIndexChanged: page.applyRecordFilter() }
                ComboBox { id: stateFilter; model: [qsTr("Todos los avances")].concat(page.workNames); Layout.preferredWidth: 145; onCurrentIndexChanged: page.applyRecordFilter() }
            }
            RowLayout {
                Layout.fillWidth: true
                ActionButton { text: qsTr("Registrar"); variant: "primary"; enabled: !controller.busy; onClicked: page.edit(null) }
                ActionButton { text: qsTr("Adjuntar"); enabled: !controller.busy; onClicked: { page.action = "attach"; files.open() } }
                ActionButton { text: qsTr("Historial"); enabled: !!page.selected.id && !controller.busy; onClicked: if (controller.execute("history", {id: page.selectedId})) page.showResult(text) }
                ActionButton { text: qsTr("Importar"); enabled: !controller.busy; onClicked: { page.action = "preview"; files.open() } }
                ActionButton { text: qsTr("Exportar"); enabled: !controller.busy; onClicked: exportDialog.open() }
            }
            ListView {
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                model: page.recordRows
                delegate: ItemDelegate {
                    required property var modelData
                    width: ListView.view.width
                    highlighted: modelData.id === page.selectedId
                    text: modelData.originalId + "  ·  " + page.kindNames[page.kinds.indexOf(modelData.kind)] +
                          "  ·  " + (modelData.title || "") + "  ·  " + page.reviewNames[page.reviewStates.indexOf(modelData.reviewState)]
                    onClicked: page.selectedId = modelData.id
                    onDoubleClicked: page.edit(modelData)
                }
                ScrollBar.vertical: ScrollBar {}
            }
            RowLayout {
                Layout.fillWidth: true
                Label {
                    Layout.fillWidth: true; color: Theme.muted
                    text: page.recordTotal === 0 ? qsTr("Sin registros con estos filtros")
                        : qsTr("%1–%2 de %3 registros").arg(page.recordOffset + 1).arg(page.recordOffset + page.recordRows.length).arg(page.recordTotal)
                }
                ActionButton {
                    text: qsTr("Anterior"); variant: "quiet"; enabled: page.recordOffset > 0
                    onClicked: controller.loadRecordPage(page.recordOffset - page.recordLimit)
                }
                ActionButton {
                    text: qsTr("Siguiente"); variant: "quiet"; enabled: page.recordOffset + page.recordLimit < page.recordTotal
                    onClicked: controller.loadRecordPage(page.recordOffset + page.recordLimit)
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Label { Layout.fillWidth: true; text: page.selected.originalId || qsTr("Selecciona un registro"); textFormat: Text.PlainText; elide: Text.ElideRight }
                ActionButton { text: qsTr("Editar"); enabled: !!page.selected.id && !controller.busy; onClicked: page.edit(page.selected) }
                ActionButton { text: qsTr("CRTM05"); enabled: !!page.selected.id && !controller.busy; onClicked: page.runInput("transform", qsTr("Responsable de la transformación"), page.actor) }
            }
        }
        ColumnLayout {
            RowLayout {
                Layout.fillWidth: true
                Label { Layout.fillWidth: true; text: qsTr("%1 puntos · WGS84").arg(page.points.length) }
                ActionButton { text: qsTr("Cargar capa"); enabled: !controller.busy; onClicked: { page.action = "layer"; files.open() } }
            }
            Rectangle {
                id: map
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                color: Theme.content; radius: Theme.radius; border.color: Theme.line
                readonly property var extent: {
                    if (!page.points.length) return [0, 0, 1, 1]
                    let x = page.points[0].longitude, y = page.points[0].latitude
                    let right = x, top = y
                    for (const point of page.points) {
                        x = Math.min(point.longitude, x); y = Math.min(point.latitude, y)
                        right = Math.max(point.longitude, right); top = Math.max(point.latitude, top)
                    }
                    return [x, y, right - x, top - y]
                }
                Label { anchors.centerIn: parent; visible: page.points.length === 0; text: qsTr("Agrega coordenadas a un pozo o carga una capa de puntos."); color: Theme.muted }
                Repeater {
                    model: page.points
                    delegate: Button {
                        required property var modelData
                        x: (map.extent[2] ? (modelData.longitude-map.extent[0])/map.extent[2] : .5) * Math.max(0,map.width-width-32)+16
                        y: (map.extent[3] ? 1-(modelData.latitude-map.extent[1])/map.extent[3] : .5) * Math.max(0,map.height-height-32)+16
                        text: modelData.name || "•"
                        onClicked: if (modelData.id) { page.selectedId = modelData.id; tabs.currentIndex = 0 }
                    }
                }
            }
        }
        ColumnLayout {
            Flow {
                Layout.fillWidth: true; spacing: 8
                ActionButton { text: qsTr("Nueva tarea"); enabled: !controller.busy; onClicked: taskEditor.open() }
                ActionButton { text: qsTr("Iniciar"); enabled: !!page.taskId && !controller.busy; onClicked: controller.execute("task", {action:"start",id:page.taskId}) }
                ActionButton { text: qsTr("Cancelar"); enabled: !!page.taskId && !controller.busy; onClicked: controller.execute("task", {action:"cancel",id:page.taskId}) }
                ActionButton { text: qsTr("Recuperar"); enabled: !!page.taskId && !controller.busy; onClicked: controller.execute("task", {action:"recover",id:page.taskId}) }
                ActionButton { text: qsTr("Reintentar fallidos"); enabled: !!page.taskId && !controller.busy; onClicked: controller.execute("task", {action:"retry",id:page.taskId}) }
                ActionButton { text: qsTr("Completar"); enabled: !!page.taskId && !controller.busy; onClicked: page.runInput("complete",qsTr("Resultado de la tarea"),"") }
            }
            ListView {
                Layout.fillWidth: true; Layout.fillHeight: true; clip: true
                model: controller.tasks
                delegate: ItemDelegate {
                    required property var modelData
                    width: ListView.view.width
                    highlighted: modelData.id === page.taskId
                    text: (modelData.name || "") + "  ·  " + hub.taskStateText(modelData.state === "completed" ? "succeeded" : modelData.state) +
                          "  ·  " + Math.round((modelData.progress || 0)*100) + "%"
                    onClicked: page.taskId = modelData.id
                    onDoubleClicked: if (controller.execute("task", {action:"items",id:modelData.id})) page.showResult(qsTr("Detalle de la tarea"))
                }
                ScrollBar.vertical: ScrollBar {}
            }
        }
    }
    EmptyState {
        Layout.fillWidth: true; Layout.fillHeight: true; visible: !page.opened
        title: qsTr("Tu proyecto, en el mismo Hub")
        description: qsTr("Registra pozos y niveles, revisa los puntos en el mapa y consulta las tareas del proyecto.")
    }
    Label { Layout.fillWidth: true; text: controller.status; textFormat: Text.PlainText; wrapMode: Text.Wrap; color: Theme.muted }

    FolderDialog {
        id: folders; title: qsTr("Selecciona una carpeta")
        onAccepted: {
            if (page.action === "restoreTarget") {
                page.restoreDestination = selectedFolder
                page.runInput("restore", qsTr("Nombre de la carpeta restaurada"), "")
                return
            }
            page.sourceFolder = selectedFolder
            if (page.action === "open") controller.open(selectedFolder, "", "")
            else if (page.action === "restoreSource") { page.action = "restoreTarget"; Qt.callLater(() => folders.open()) }
            else if (page.action === "create") page.runInput("create", qsTr("Nombre del proyecto"), "")
            else if (page.action === "backup") page.runInput("backup", qsTr("Nombre de la carpeta de respaldo"), "")
        }
    }
    property url restoreDestination
    FileDialog {
        id: files
        title: page.action === "attach" ? qsTr("Selecciona el archivo que quieres adjuntar") : qsTr("Selecciona un archivo local")
        nameFilters: page.action === "preview" ? [qsTr("Tablas (*.csv *.tsv *.xlsx)")] :
                     page.action === "layer" ? [qsTr("Capas de puntos (*.gpkg *.geojson *.shp)")] : [qsTr("Todos los archivos (*)")]
        onAccepted: {
            if (page.action === "attach") controller.execute("attach",{url:selectedFile,id:page.selectedId,actor:page.actor,managed:true})
            else {
                if (page.action === "preview") page.previewColumns = []
                controller.execute(page.action,{url:selectedFile})
            }
        }
    }
    Connections {
        target: controller
        function onChanged() {
            if (page.action === "preview" && !controller.busy && controller.result.columns && !importDialog.visible) {
                page.action = ""
                page.previewColumns = controller.result.columns
                page.previewRows = controller.result.rows || []
                page.importMapping = {}
                importDialog.error = ""
                importParentSearch.text = ""; importParent.chosen = ""
                importDialog.open()
            }
            if (page.action === "import" && !controller.busy && controller.result.acceptedCount !== undefined) {
                page.action = ""
                page.showResult(qsTr("Resultado de importación"))
            }
            if (page.action === "localTool" && !controller.busy) {
                page.action = ""
                page.showResult(qsTr("Resultado de herramienta local"))
            }
        }
    }
    Dialog {
        id: inputDialog; anchors.centerIn: parent; modal: true; width: 450
        standardButtons: Dialog.Ok | Dialog.Cancel
        AppField { id: input; width: parent.width; selectByMouse: true }
        onOpened: input.forceActiveFocus()
        onAccepted: {
            if (page.action === "actor") page.responsible = input.text.trim()
            else if (page.action === "create") {
                if (!input.text.trim()) return
                page.projectName = input.text.trim()
                Qt.callLater(() => page.runInput("createActor", qsTr("Responsable del proyecto"), page.actor))
            } else if (page.action === "createActor") {
                if (controller.open(page.sourceFolder,page.projectName,input.text)) page.responsible = input.text.trim()
            } else if (page.action === "backup") controller.execute("backup",{url:page.sourceFolder,name:input.text})
            else if (page.action === "restore") controller.execute("restore",{url:page.sourceFolder,destination:page.restoreDestination,name:input.text})
            else if (page.action === "transform") {
                if (controller.execute("transform",{id:page.selectedId,actor:input.text})) page.showResult(qsTr("Transformación guardada"))
            } else if (page.action === "complete") controller.execute("task",{action:"complete",id:page.taskId,reason:input.text})
        }
    }
    property string projectName: ""
    Dialog {
        id: editor; anchors.centerIn: parent; modal: true
        width: Math.min(630, page.width); height: Math.min(620,page.height)
        title: qsTr("Ficha arqueológica")
        property var record: ({})
        property string error: ""
        property bool extra: false
        property var captureInputs: []
        property string qualityOriginal: ""
        contentItem: ScrollView {
            id: editorScroll; clip: true; contentWidth: availableWidth
            ColumnLayout {
                width: editorScroll.availableWidth; spacing: 12
                Label { text: qsTr("Tipo de registro"); color: Theme.body; font.pixelSize: Theme.caption }
                ComboBox { id: kind; Layout.fillWidth: true; model: page.kindNames; enabled: !editor.record.id }
                Field { id: recordId; Layout.fillWidth: true; label: qsTr("Identificador original"); hint: qsTr("Por ejemplo, 0007") }
                Field { id: title; Layout.fillWidth: true; label: qsTr("Título") }
                Label { text: qsTr("Pozo o contexto padre"); color: Theme.body; font.pixelSize: Theme.caption; visible: kind.currentIndex !== 0 }
                RowLayout {
                    Layout.fillWidth: true; visible: kind.currentIndex !== 0
                    AppField { id: parentSearch; Layout.preferredWidth: 180; placeholderText: qsTr("Buscar padre") }
                    ComboBox {
                        id: reference; Layout.fillWidth: true
                        model: page.parentChoices(parentSearch.text, editor.record.id, parentId.text, true, qsTr("Sin registro padre"))
                        textRole: "label"; valueRole: "id"
                        onModelChanged: Qt.callLater(page.setChoice, reference, parentId.text)
                        onActivated: parentId.text = currentValue
                    }
                    AppField { id: parentId; visible: false }
                }
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true
                        Label { text: qsTr("Trabajo arqueológico"); color: Theme.body; font.pixelSize: Theme.caption }
                    ComboBox { id: progress; Layout.fillWidth: true; model: page.workNames }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Label { text: qsTr("Revisión del dato"); color: Theme.body; font.pixelSize: Theme.caption }
                    ComboBox { id: review; Layout.fillWidth: true; model: page.reviewNames }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true; visible: kind.currentIndex === 0
                    Field { id: longitude; Layout.fillWidth: true; label: qsTr("Longitud WGS84"); hint: "-84.1" }
                    Field { id: latitude; Layout.fillWidth: true; label: qsTr("Latitud WGS84"); hint: "9.95" }
                }
                RowLayout {
                    Layout.fillWidth: true; visible: kind.currentIndex <= 4
                    Field { id: depthTop; Layout.fillWidth: true; label: qsTr("Profundidad inicial") }
                    Field { id: depthBottom; Layout.fillWidth: true; label: qsTr("Profundidad final") }
                    ColumnLayout {
                        Label { text: qsTr("Unidad"); color: Theme.body; font.pixelSize: Theme.caption }
                        ComboBox { id: depthUnit; model: ["cm","m"] }
                    }
                }
                Field { id: quantity; visible: kind.currentIndex === 3 || kind.currentIndex === 4; Layout.fillWidth: true; label: qsTr("Cantidad") }
                ColumnLayout {
                    visible: kind.currentIndex === 6; Layout.fillWidth: true
                    Label { text: qsTr("Medio original"); color: Theme.body; font.pixelSize: Theme.caption }
                    ComboBox {
                        id: originalMedium; Layout.fillWidth: true; textRole: "label"; valueRole: "id"
                        model: [{id:"",label:qsTr("Selecciona el medio original")}].concat(controller.media.map(row => ({id:row.id,label:row.title || row.originalId})))
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { Layout.fillWidth: true; text: page.mediumPath(originalMedium.currentValue); textFormat: Text.PlainText; elide: Text.ElideMiddle; color: Theme.muted }
                        ActionButton { text: qsTr("Abrir original"); enabled: !!page.mediumPath(originalMedium.currentValue); onClicked: hub.openFile(hub.fileUrl(page.mediumPath(originalMedium.currentValue))) }
                    }
                    Image {
                        Layout.fillWidth: true; Layout.preferredHeight: visible ? 130 : 0
                        visible: /\.(jpg|jpeg|png|webp|bmp)$/i.test(page.mediumPath(originalMedium.currentValue))
                        source: visible ? hub.fileUrl(page.mediumPath(originalMedium.currentValue)) : ""
                        fillMode: Image.PreserveAspectFit; asynchronous: true
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Field { id: sourcePage; Layout.fillWidth: true; label: qsTr("Página") }
                        Field { id: sourceStart; Layout.fillWidth: true; label: qsTr("Inicio (s)") }
                        Field { id: sourceEnd; Layout.fillWidth: true; label: qsTr("Fin (s)") }
                    }
                    CheckBox { id: illegible; text: qsTr("Pasaje ilegible") }
                    CheckBox { id: humanReviewed; text: qsTr("Revisé personalmente el texto") }
                }
                ColumnLayout {
                    visible: kind.currentIndex === 7; Layout.fillWidth: true
                    Label { text: qsTr("Metodología"); color: Theme.body; font.pixelSize: Theme.caption }
                    ComboBox { id: captureMethod; Layout.fillWidth: true; model: [qsTr("Fotogrametría"),"RTI"] }
                    Field { id: software; Layout.fillWidth: true; label: qsTr("Software y versión") }
                    RowLayout {
                        Layout.fillWidth: true
                        Field { id: scaleValue; Layout.fillWidth: true; label: qsTr("Valor de la escala") }
                        ColumnLayout {
                            Label { text: qsTr("Unidad"); color: Theme.body; font.pixelSize: Theme.caption }
                            ComboBox { id: scaleUnit; model: ["mm","cm","m"] }
                        }
                    }
                    Label { text: qsTr("Archivos de entrada"); color: Theme.body; font.pixelSize: Theme.caption }
                    Repeater {
                        model: controller.media
                        delegate: CheckBox {
                            required property var modelData
                            text: modelData.title || modelData.originalId
                            checked: editor.captureInputs.includes(modelData.id)
                            onClicked: editor.captureInputs = checked ? editor.captureInputs.concat([modelData.id]) : editor.captureInputs.filter(id => id !== modelData.id)
                        }
                    }
                    Area { id: quality; Layout.fillWidth: true; label: qsTr("Controles de calidad") }
                }
                Area { id: body; Layout.fillWidth: true; label: kind.currentIndex === 6 ? qsTr("Texto revisado") : qsTr("Notas") }
                Area { id: uncertainty; Layout.fillWidth: true; label: qsTr("Incertidumbre o pasajes por revisar") }
                Field { id: reason; Layout.fillWidth: true; label: qsTr("Motivo del registro o del cambio") }
                Label { Layout.fillWidth: true; text: qsTr("Responsable: %1").arg(page.actor || qsTr("Pendiente de indicar en Más")); color: Theme.muted; wrapMode: Text.Wrap }
                ActionButton { text: qsTr("Atributos avanzados"); onClicked: editor.extra = !editor.extra }
                AppTextArea { id: attributes; Layout.fillWidth: true; Layout.minimumHeight: 105; visible: editor.extra; wrapMode: TextEdit.WrapAnywhere; Accessible.name: qsTr("Atributos avanzados") }
                Label { Layout.fillWidth: true; text: editor.error; wrapMode: Text.Wrap; color: Theme.error; textFormat: Text.PlainText }
            }
        }
        footer: DialogButtonBox {
            ActionButton { text: qsTr("Cancelar"); onClicked: editor.close() }
            ActionButton {
                text: qsTr("Guardar"); variant: "primary"
                onClicked: {
                    try {
                        const data = JSON.parse(attributes.text || "{}")
                        if (!data || Array.isArray(data) || typeof data !== "object") throw Error(qsTr("Los atributos deben ser un objeto JSON."))
                        if (kind.currentIndex === 0) {
                            if (longitude.text.trim() || latitude.text.trim()) {
                                const lon = Number(longitude.text.replace(",", ".")), lat = Number(latitude.text.replace(",", "."))
                                if (!longitude.text.trim() || !latitude.text.trim() || !Number.isFinite(lon) || !Number.isFinite(lat))
                                    throw Error(qsTr("Indica longitud y latitud numéricas."))
                                data.longitude = lon; data.latitude = lat; data.sourceCrs = "EPSG:4326"
                            } else { delete data.longitude; delete data.latitude; delete data.sourceCrs }
                        }
                        if (kind.currentIndex === 6) {
                            data.mediumId = originalMedium.currentValue || ""
                            data.text = body.text
                            page.numberValue(sourcePage,"page",data,true)
                            page.numberValue(sourceStart,"startSeconds",data,false)
                            page.numberValue(sourceEnd,"endSeconds",data,false)
                            data.humanReviewed = humanReviewed.checked
                            data.illegible = illegible.checked
                        } else data.notes = body.text
                        if (kind.currentIndex <= 4) {
                            page.numberValue(depthTop,"depthTop",data,false)
                            page.numberValue(depthBottom,"depthBottom",data,false)
                            if (data.depthTop !== undefined || data.depthBottom !== undefined) data.depthUnit = depthUnit.currentIndex ? "m" : "cm"
                            else delete data.depthUnit
                        }
                        if (kind.currentIndex === 3 || kind.currentIndex === 4) page.numberValue(quantity,"quantity",data,false)
                        if (uncertainty.text.trim()) data.uncertainty = uncertainty.text.trim()
                        else delete data.uncertainty
                        if (kind.currentIndex === 7) {
                            data.method = captureMethod.currentIndex ? "rti" : "photogrammetry"
                            data.inputs = editor.captureInputs
                            data.software = software.text
                            page.numberValue(scaleValue,"scaleValue",data,false)
                            if (scaleValue.text.trim()) data.scaleUnit = ["mm","cm","m"][scaleUnit.currentIndex]
                            else delete data.scaleUnit
                            if (quality.text !== editor.qualityOriginal) {
                                if (quality.text.trim()) data.qualityChecks = {review:quality.text}
                                else delete data.qualityChecks
                            }
                        }
                        const row = Object.assign({},editor.record,{kind:page.kinds[kind.currentIndex],originalId:recordId.text.trim(),
                            title:title.text, parentId:kind.currentIndex === 0 ? "" : parentId.text,workState:page.workStates[progress.currentIndex],
                            reviewState:page.reviewStates[review.currentIndex],data:data})
                        if (controller.execute("save",{record:row,actor:page.actor,reason:reason.text})) editor.close()
                        else editor.error = controller.status
                    } catch(e) { editor.error = String(e) }
                }
            }
        }
    }
    FileDialog {
        id: exportDialog; title: qsTr("Guardar exportación"); fileMode: FileDialog.SaveFile
        nameFilters: ["CSV (*.csv)", "GeoJSON (*.geojson)", "GeoPackage (*.gpkg)"]
        onAccepted: controller.execute("export",{url:selectedFile,format:["csv","geojson","gpkg"][selectedNameFilter.index],
            kind:kindFilter.currentIndex ? page.kinds[kindFilter.currentIndex-1] : (selectedNameFilter.index ? "pit" : "")})
    }
    Dialog {
        id: details; anchors.centerIn: parent; modal: true; width: Math.min(650,page.width); height: Math.min(500,page.height)
        standardButtons: Dialog.Close
        ScrollView { anchors.fill: parent; TextArea { id: detailText; readOnly: true; selectByMouse: true; wrapMode: TextEdit.WrapAnywhere } }
    }
    Dialog {
        id: importDialog; objectName: "archaeologyImportDialog"; anchors.centerIn: parent; modal: true
        width: Math.min(740,page.width); height: Math.min(700,page.height)
        title: qsTr("Revisar y asignar columnas")
        property string error: ""
        contentItem: ScrollView {
            id: importScroll; contentWidth: availableWidth; clip: true
            ColumnLayout {
                width: importScroll.availableWidth; spacing: 10
                Label { text: qsTr("%1 filas disponibles. Vista previa de las primeras 30.").arg(page.previewRows.length); color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
                ScrollView {
                    Layout.fillWidth: true; Layout.preferredHeight: 125; clip: true
                    TextArea {
                        readOnly: true; selectByMouse: true; font.family: Theme.mono
                        text: page.previewColumns.join("\t") + "\n" + page.previewRows.slice(0,30).map(row => page.previewColumns.map(column => String(row[column] ?? "")).join("\t")).join("\n")
                    }
                }
                Label { text: qsTr("Tipo de registros"); color: Theme.body }
                ComboBox { id: importKind; model: page.kindNames.slice(0,5); Layout.fillWidth: true }
                Label { text: qsTr("Pozo o contexto padre"); color: Theme.body; visible: importKind.currentIndex !== 0 }
                AppField { id: importParentSearch; Layout.fillWidth: true; visible: importKind.currentIndex !== 0; placeholderText: qsTr("Buscar pozo o contexto") }
                ComboBox {
                    id: importParent; Layout.fillWidth: true; visible: importKind.currentIndex !== 0
                    property string chosen: ""
                    model: page.parentChoices(importParentSearch.text, "", chosen, importKind.currentIndex > 1, qsTr("Selecciona el padre"))
                    textRole: "label"; valueRole: "id"
                    onModelChanged: Qt.callLater(page.setChoice, importParent, chosen)
                    onActivated: chosen = currentValue
                }
                Label { text: qsTr("Columna del identificador original"); color: Theme.body }
                ComboBox { id: idColumn; Layout.fillWidth: true; model: page.previewColumns }
                Repeater {
                    model: page.importFields
                    delegate: RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        Label { text: modelData.label; Layout.preferredWidth: Math.min(210,page.width*0.4); color: Theme.body; wrapMode: Text.Wrap }
                        ComboBox {
                            Layout.fillWidth: true; model: [qsTr("Sin asignar")].concat(page.previewColumns)
                            onActivated: {
                                const mapping = Object.assign({},page.importMapping)
                                if (currentIndex > 0) mapping[modelData.key] = currentText
                                else delete mapping[modelData.key]
                                page.importMapping = mapping
                            }
                        }
                    }
                }
                CheckBox { id: importWgs84; text: qsTr("Confirmo que las coordenadas sin columna CRS son WGS84") }
                Label { text: qsTr("Conflictos de identificador"); color: Theme.body }
                ComboBox { id: importPolicy; Layout.fillWidth: true; model: [qsTr("Rechazar"),qsTr("Omitir"),qsTr("Actualizar")] }
                CheckBox { id: confirmUpdate; visible: importPolicy.currentIndex === 2; text: qsTr("Confirmo actualizar los registros existentes") }
                Label { text: importDialog.error; color: Theme.error; wrapMode: Text.Wrap; Layout.fillWidth: true }
            }
        }
        footer: DialogButtonBox {
            ActionButton { text: qsTr("Cancelar"); onClicked: importDialog.close() }
            ActionButton {
                text: qsTr("Importar"); variant: "primary"
                onClicked: {
                    if (importPolicy.currentIndex === 2 && !confirmUpdate.checked) { importDialog.error = qsTr("Confirma la actualización o elige otra política."); return }
                    const mapping = Object.assign({},page.importMapping,{originalId:idColumn.currentText})
                    page.action = "import"
                    if (controller.execute("import",{kind:page.kinds[importKind.currentIndex],parentId:importKind.currentIndex ? importParent.currentValue : "",
                        mapping:mapping,coordinateCrs:importWgs84.checked ? "EPSG:4326" : "",policy:["reject","skip","update"][importPolicy.currentIndex],actor:page.actor})) importDialog.close()
                    else importDialog.error = controller.status
                }
            }
        }
    }
    Dialog {
        id: taskEditor; anchors.centerIn: parent; modal: true; width: Math.min(500,page.width)
        title: qsTr("Nueva tarea o lote")
        property var dependencies: []
        property string error: ""
        onOpened: { taskResponsible.text = page.actor; taskEditor.dependencies = []; taskEditor.error = "" }
        contentItem: ScrollView {
            id: taskScroll; contentWidth: availableWidth; clip: true; implicitHeight: Math.min(470,page.height-140)
            ColumnLayout {
                width: taskScroll.availableWidth; spacing: 10
                Field { id: taskName; Layout.fillWidth: true; label: qsTr("Descripción del trabajo") }
                Field { id: taskResponsible; Layout.fillWidth: true; label: qsTr("Responsable") }
                Label { text: qsTr("Operación"); color: Theme.body }
                ComboBox { id: taskType; Layout.fillWidth: true; model: [qsTr("Trabajo manual"),qsTr("Huellas SHA-256"),qsTr("Copiar archivos")] }
                Area { id: taskPaths; Layout.fillWidth: true; visible: taskType.currentIndex > 0; label: qsTr("Archivos, una ruta absoluta por línea") }
                ActionButton { visible: taskType.currentIndex > 0; text: qsTr("Seleccionar archivos"); onClicked: taskFiles.open() }
                Field { id: taskDestination; Layout.fillWidth: true; visible: taskType.currentIndex === 2; label: qsTr("Carpeta de destino") }
                ActionButton { visible: taskType.currentIndex === 2; text: qsTr("Elegir destino"); onClicked: taskFolder.open() }
                Field { id: taskDue; Layout.fillWidth: true; label: qsTr("Fecha límite ISO 8601, opcional") }
                Label { text: qsTr("Prioridad"); color: Theme.body }
                SpinBox { id: taskPriority; from: 0; to: 9 }
                Label { text: qsTr("Dependencias"); color: Theme.body; visible: controller.tasks.length > 0 }
                Repeater {
                    model: controller.tasks
                    delegate: CheckBox {
                        required property var modelData
                        text: modelData.name; checked: taskEditor.dependencies.includes(modelData.id)
                        onClicked: taskEditor.dependencies = checked ? taskEditor.dependencies.concat([modelData.id]) : taskEditor.dependencies.filter(id => id !== modelData.id)
                    }
                }
                Label { Layout.fillWidth: true; visible: !!taskEditor.error; text: taskEditor.error; color: Theme.warning; wrapMode: Text.Wrap }
            }
        }
        function enqueue() {
            const operation = ["manual","hash","copy"][taskType.currentIndex]
            const paths = taskPaths.text.split("\n").map(path => path.trim()).filter(path => !!path)
            const absolutePath = /^(?:[A-Za-z]:[\\/]|\\\\[^\\/]+[\\/][^\\/]+)/
            if (!taskName.text.trim()) { error = qsTr("Escribe la descripción del trabajo."); return }
            if (operation !== "manual" && (!paths.length || paths.some(path => !absolutePath.test(path)))) {
                error = qsTr("Selecciona archivos o escribe una ruta absoluta de Windows por línea."); return
            }
            if (operation === "copy" && !absolutePath.test(taskDestination.text.trim())) {
                error = qsTr("Elige una carpeta de destino con una ruta absoluta de Windows."); return
            }
            const items = operation === "manual" ? [{title:taskName.text,path:taskName.text}] : paths.map(path => {
                const value = {path:path}
                if (operation === "copy") value.destination = taskDestination.text.trim().replace(/[\\\/]$/,"") + "/" + path.replace(/\\/g,"/").split("/").pop()
                return value
            })
            if (controller.execute("task",{action:"enqueue",name:taskName.text,type:operation,items:items,
                metadata:{responsible:taskResponsible.text,priority:taskPriority.value,dueDate:taskDue.text,dependencies:taskEditor.dependencies,recordIds:page.selectedId ? [page.selectedId] : []}})) close()
            else error = controller.status
        }
        footer: DialogButtonBox {
            Button { text: qsTr("Cancelar"); DialogButtonBox.buttonRole: DialogButtonBox.RejectRole; onClicked: taskEditor.close() }
            Button { text: qsTr("Crear tarea"); enabled: !controller.busy; DialogButtonBox.buttonRole: DialogButtonBox.ActionRole; onClicked: taskEditor.enqueue() }
        }
    }
    FileDialog {
        id: taskFiles; title: qsTr("Archivos del lote"); fileMode: FileDialog.OpenFiles
        onAccepted: taskPaths.text = selectedFiles.map(url => hub.localPath(url)).join("\n")
    }
    FolderDialog { id: taskFolder; title: qsTr("Carpeta de destino"); onAccepted: taskDestination.text = hub.localPath(selectedFolder) }
    FileDialog {
        id: toolFile; title: qsTr("Herramienta local de línea de comandos"); nameFilters: [qsTr("Ejecutables (*.exe)")]
        onAccepted: { page.localProgram = selectedFile; toolArguments.text = ""; toolDialog.open() }
    }
    Dialog {
        id: toolDialog; anchors.centerIn: parent; modal: true; width: Math.min(540,page.width)
        title: qsTr("Ejecutar herramienta local"); standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: ColumnLayout {
            Label { Layout.fillWidth: true; text: hub.localPath(page.localProgram); wrapMode: Text.Wrap; color: Theme.body }
            Label { Layout.fillWidth: true; text: qsTr("La herramienta debe funcionar sin interfaz. Cada línea se envía como un argumento, sin comillas adicionales."); wrapMode: Text.Wrap; color: Theme.body }
            Area { id: toolArguments; Layout.fillWidth: true; label: qsTr("Argumentos, uno por línea") }
        }
        onAccepted: {
            page.action = "localTool"
            controller.execute("localTool", {url:page.localProgram,arguments:toolArguments.text.split("\n").filter(value => value.length > 0)})
        }
    }
}
