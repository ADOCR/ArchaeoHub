import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../themes"
import "../components"

// Fotogrametrías y RTI del material abierto en el explorador.
ColumnLayout {
    id: root
    objectName: "inventoryCaptures"
    spacing: 8
    property var record: null
    property var thumbs: ({})
    property var checked: ({})
    property string notice: ""
    readonly property var store: record&&record.captureSets?record.captureSets:({sets: [], root: "", available: true})
    readonly property var sets: store.sets
    readonly property var current: sets.filter(s=>!s.voided)
    readonly property var retired: sets.filter(s=>!!s.voided)
    readonly property string owner: record?record.id:""
    onOwnerChanged: {notice="";showRetired.checked=false}

    function size(bytes) {
        if(bytes<1024*1024)return qsTr("%1 KB").arg(Math.max(1,Math.round(bytes/1024)))
        if(bytes<1024*1024*1024)return qsTr("%1 MB").arg((bytes/1048576).toFixed(1))
        return qsTr("%1 GB").arg((bytes/1073741824).toFixed(2))
    }
    function stateText(file) { return file.voided?qsTr("Retirado"):file.state==="missing"?qsTr("Falta"):file.state==="changed"?qsTr("Cambió"):"" }
    function open(relative) { notice=inventory.openCapture(store.root+"/"+relative)?"":qsTr("No se pudo abrir. Revisa que el archivo exista y que tengas un programa para ese formato; también puedes usar «Abrir carpeta».") }
    function main(capture) {
        let usable=capture.files.filter(f=>!f.voided&&f.state==="ok")
        return usable.find(f=>f.kind==="model"&&!f.name.toLowerCase().endsWith(".ply"))||usable.find(f=>f.kind==="model"||f.kind==="rti")||null
    }
    function create(method) { editor.begin(null,method) }
    function checkText(id) {
        let r=checked[id];if(!r)return ""
        if(r.missingCount===0&&r.changedCount===0)return qsTr("Comprobados %1 archivos: todos iguales a como se guardaron.").arg(r.checked)
        return [r.missingCount?qsTr("Faltan %1: %2").arg(r.missingCount).arg(r.missing.slice(0,5).join(", ")):"",r.changedCount?qsTr("Cambiaron %1: %2").arg(r.changedCount).arg(r.changed.slice(0,5).join(", ")):""].filter(t=>t).join(". ")
    }

    Connections { target: inventory
        function onCompleted(ok) {
            if(inventory.operation.indexOf("captures.")!==0)return
            let result=inventory.formResult.captures||{}
            if(editor.saving){editor.saving=false;if(ok){editor.close();root.notice=result.repeated>0?qsTr("%1 archivos ya estaban guardados y no se repitieron.").arg(result.repeated):""}else editor.problem=inventory.message}
            else if(!ok)root.notice=inventory.message
            if(ok&&inventory.operation==="captures.verify"){let copy=Object.assign({},root.checked);copy[result.capture]=result;root.checked=copy}
        }
    }

    component Caption: Label { textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true }
    component Field: ColumnLayout {
        property string name: ""
        property string key: ""
        property string hint: ""
        property bool shown: true
        visible: shown; spacing: 2; Layout.fillWidth: true; Layout.preferredWidth: 200; Layout.alignment: Qt.AlignTop
        Caption { text: parent.name }
        AppField { Layout.fillWidth: true; text: editor.text(parent.key); placeholderText: parent.hint; Accessible.name: parent.name; enabled: !editor.saving; onTextEdited: editor.put(parent.key,text) }
    }

    Label { text: qsTr("Fotogrametría y RTI"); color: Theme.ink; font.weight: Font.DemiBold }
    Caption { visible: root.current.length===0; text: qsTr("Sin capturas. Al agregar una, sus archivos se copian a una carpeta junto al inventario.") }
    Label { visible: root.current.length>0&&!root.store.available&&root.current.some(s=>s.fileCount>0); text: qsTr("No se encuentra la carpeta «%1». Colócala junto al archivo del inventario.").arg(root.store.root); color: Theme.warning; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: Theme.caption }
    Label { objectName: "captureNotice"; visible: text.length>0; text: root.notice; textFormat: Text.PlainText; color: Theme.warning; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: Theme.caption }
    Flow { visible: inventory.busy&&inventory.operation.indexOf("captures.")===0&&!editor.opened; Layout.fillWidth: true; spacing: 6
        Label { text: inventory.message; color: Theme.body; height: Theme.controlHeight; verticalAlignment: Text.AlignVCenter }
        ActionButton { text: qsTr("Cancelar"); onClicked: inventory.cancel() }
    }
    Repeater { model: showRetired.checked?root.sets:root.current
        delegate: Rectangle { id: card; required property var modelData
            readonly property var main: root.main(modelData)
            property bool open: false
            Layout.fillWidth: true; implicitHeight: body.implicitHeight+20; radius: 8; color: Theme.content; border.color: modelData.problems>0?Theme.warning:Theme.line
            ColumnLayout { id: body; anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10; spacing: 6
                RowLayout { Layout.fillWidth: true; spacing: 10
                    Rectangle { visible: card.modelData.cover.length>0; Layout.preferredWidth: 92; Layout.preferredHeight: 72; radius: 6; clip: true; color: Theme.surface2
                        readonly property var thumb: root.thumbs["capture:"+card.modelData.cover]
                        Image { anchors.fill: parent; asynchronous: true; cache: false; fillMode: Image.PreserveAspectFit; sourceSize: Qt.size(320,320); source: parent.thumb&&parent.thumb.url?parent.thumb.url:"" }
                        Symbol { anchors.centerIn: parent; visible: !!parent.thumb&&!!parent.thumb.error; name: "warning"; tint: Theme.warning }
                    }
                    ColumnLayout { Layout.fillWidth: true; spacing: 1
                        Label { text: card.modelData.title===card.modelData.methodName?card.modelData.methodName:card.modelData.methodName+" · "+card.modelData.title; textFormat: Text.PlainText; color: Theme.ink; font.weight: Font.DemiBold; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Caption { text: card.modelData.fileCount===0?qsTr("Sin archivos"):card.modelData.kinds.map(k=>k.name+": "+k.count).join(" · ")+" · "+root.size(card.modelData.bytes) }
                        Label { visible: card.modelData.problems>0; text: qsTr("%1 archivos faltan o cambiaron").arg(card.modelData.problems); color: Theme.warning; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Label { visible: !!card.modelData.voided; text: card.modelData.voided?qsTr("Retirada: %1").arg(card.modelData.voided.reason):""; textFormat: Text.PlainText; color: Theme.warning; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    }
                }
                Caption { visible: text.length>0; text: card.modelData.facts.map(f=>f.label+": "+f.value).join(" · ") }
                Caption { visible: text.length>0; text: root.checkText(card.modelData.id); color: (root.checked[card.modelData.id]||{}).missingCount||(root.checked[card.modelData.id]||{}).changedCount?Theme.error:Theme.success }
                Flow { Layout.fillWidth: true; spacing: 6
                    ActionButton { visible: !!card.main; variant: "primary"; text: card.main&&card.main.kind==="rti"?qsTr("Abrir RTI"):qsTr("Abrir modelo"); onClicked: root.open(card.main.path) }
                    ActionButton { visible: card.modelData.folder.length>0&&root.store.available; text: qsTr("Abrir carpeta"); onClicked: root.open(card.modelData.folder) }
                    ActionButton { visible: !card.modelData.voided; text: qsTr("Editar o agregar archivos…"); enabled: !inventory.busy; onClicked: editor.begin(card.modelData,card.modelData.method) }
                    ActionButton { visible: card.modelData.fileCount>0; text: qsTr("Comprobar archivos"); enabled: !inventory.busy; onClicked: inventory.executeForm("captures.verify",{capture:card.modelData.id}) }
                    ActionButton { visible: card.modelData.files.length>0; text: card.open?qsTr("Ocultar archivos"):qsTr("Ver archivos"); onClicked: card.open=!card.open }
                    ActionButton { visible: !card.modelData.voided; text: qsTr("Retirar…"); enabled: !inventory.busy; onClicked: retire.begin(card.modelData,null) }
                    ActionButton { visible: !!card.modelData.voided; text: qsTr("Recuperar"); enabled: !inventory.busy; onClicked: inventory.executeForm("captures.retire",{capture:card.modelData.id,restore:true}) }
                }
                Repeater { model: card.open?card.modelData.files:[]
                    delegate: ColumnLayout { id: fileRow; required property var modelData; Layout.fillWidth: true; spacing: 2
                        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.line }
                        Caption { text: [fileRow.modelData.name,fileRow.modelData.kindName,root.size(fileRow.modelData.bytes),root.stateText(fileRow.modelData)].filter(t=>t).join(" · "); wrapMode: Text.WrapAnywhere; color: fileRow.modelData.state!=="ok"&&!fileRow.modelData.voided?Theme.warning:Theme.muted }
                        Flow { visible: !card.modelData.voided; Layout.fillWidth: true; spacing: 4
                            ActionButton { variant: "quiet"; visible: !fileRow.modelData.voided&&fileRow.modelData.state!=="missing"&&fileRow.modelData.kind!=="other"; text: qsTr("Abrir"); onClicked: root.open(fileRow.modelData.path) }
                            ActionButton { variant: "quiet"; visible: !fileRow.modelData.voided&&fileRow.modelData.image&&fileRow.modelData.state==="ok"; enabled: !inventory.busy&&card.modelData.cover!==fileRow.modelData.id; text: enabled?qsTr("Usar como miniatura"):qsTr("Miniatura"); onClicked: inventory.executeForm("captures.cover",{capture:card.modelData.id,file:fileRow.modelData.id}) }
                            ActionButton { variant: "quiet"; visible: !fileRow.modelData.voided; text: qsTr("Retirar…"); enabled: !inventory.busy; onClicked: retire.begin(card.modelData,fileRow.modelData) }
                            ActionButton { variant: "quiet"; visible: !!fileRow.modelData.voided; text: qsTr("Recuperar"); enabled: !inventory.busy; onClicked: inventory.executeForm("captures.retire",{capture:card.modelData.id,file:fileRow.modelData.id,restore:true}) }
                        }
                    }
                }
                Caption { visible: card.open&&card.modelData.hidden>0; text: qsTr("Y %1 archivos más. Usa «Abrir carpeta» para verlos todos.").arg(card.modelData.hidden) }
            }
        }
    }
    Flow { Layout.fillWidth: true; spacing: 6
        ActionButton { text: qsTr("Agregar fotogrametría…"); enabled: !inventory.busy&&!!root.record; onClicked: root.create("photogrammetry") }
        ActionButton { text: qsTr("Agregar RTI…"); enabled: !inventory.busy&&!!root.record; onClicked: root.create("rti") }
    }
    CheckBox { id: showRetired; visible: root.retired.length>0; text: qsTr("Mostrar retiradas (%1)").arg(root.retired.length) }

    Dialog { id: editor; objectName: "captureEditor"; modal: true; parent: Overlay.overlay; anchors.centerIn: parent; closePolicy: saving?Popup.NoAutoClose:Popup.CloseOnEscape
        width: Math.min(760,parent.width-32); height: Math.min(680,parent.height-32)
        property var entry: null
        property string material: ""
        property string method: "photogrammetry"
        property var values: ({})
        property var sources: []
        property string folder: ""
        property string problem: ""
        property bool saving: false
        // Cambia sólo al abrir: evita que escribir reescriba el propio campo.
        property int opening: 0
        readonly property bool rti: method==="rti"
        title: (entry?qsTr("Editar %1"):qsTr("Agregar %1")).arg(rti?"RTI":qsTr("fotogrametría"))
        function text(key) { opening;let value=values[key];return value===null||value===undefined?"":String(value) }
        function put(key, value) { values[key]=value }
        function begin(capture, kind) {
            entry=capture;method=kind;material=root.owner;values=Object.assign({},capture?capture.data:{});sources=[];folder="";problem="";saving=false;opening++
            unit.currentIndex=Math.max(0,unit.ids.indexOf(values.scaleUnit||""));light.currentIndex=Math.max(0,light.ids.indexOf(values.lightMethod||""));open()
        }
        function save() {
            let parameters=Object.assign({},values,{scaleUnit:unit.ids[unit.currentIndex],lightMethod:light.ids[light.currentIndex],sources:sources,folder:folder})
            if(entry)parameters.capture=entry.id;else{parameters.record=material;parameters.method=method}
            problem="";saving=true;inventory.executeForm("captures.save",parameters)
            if(!inventory.busy){saving=false;problem=qsTr("El inventario está ocupado. Vuelve a intentarlo.")}
        }
        contentItem: ScrollView { id: scroll; clip: true; contentWidth: availableWidth
            ColumnLayout { width: scroll.availableWidth-8; spacing: 10
                Caption { text: qsTr("%1. Nada es obligatorio: completa lo que sepas.").arg(root.record?root.record.title:"") }
                GridLayout { Layout.fillWidth: true; columns: width>=520?2:1; columnSpacing: 12; rowSpacing: 8
                    Field { name: qsTr("Nombre de la captura"); key: "title"; hint: qsTr("Por ejemplo: cara dorsal") }
                    Field { name: qsTr("Fecha"); key: "date"; hint: qsTr("AAAA-MM-DD") }
                    Field { name: qsTr("Quién la hizo"); key: "author" }
                    Field { name: qsTr("Equipo"); key: "equipment"; hint: qsTr("Cámara, lente, mesa…") }
                    Field { name: qsTr("Programa y versión"); key: "software" }
                    Field { name: qsTr("Número de fotografías"); key: "photos" }
                    Field { name: qsTr("Longitud de la escala"); key: "scale"; shown: !editor.rti }
                    ColumnLayout { visible: !editor.rti; spacing: 2; Layout.fillWidth: true; Layout.preferredWidth: 200
                        Caption { text: qsTr("Unidad de la escala") }
                        ComboBox { id: unit; readonly property var ids: ["","mm","cm","m"]; Layout.fillWidth: true; enabled: !editor.saving; model: [qsTr("Sin escala"),"mm","cm","m"]; Accessible.name: qsTr("Unidad de la escala") }
                    }
                    Field { name: qsTr("Error del modelo (mm), si se conoce"); key: "error"; shown: !editor.rti }
                    ColumnLayout { visible: editor.rti; spacing: 2; Layout.fillWidth: true; Layout.preferredWidth: 200
                        Caption { text: qsTr("Cómo se iluminó") }
                        ComboBox { id: light; readonly property var ids: ["","dome","spheres","other"]; Layout.fillWidth: true; enabled: !editor.saving; model: [qsTr("Sin registrar"),qsTr("Domo de luces"),qsTr("Esferas reflectantes"),qsTr("Otro método")]; Accessible.name: qsTr("Cómo se iluminó") }
                    }
                    Field { name: qsTr("Luces o posiciones"); key: "lights"; hint: qsTr("Por ejemplo: 48 posiciones"); shown: editor.rti }
                    Field { name: qsTr("Cara registrada"); key: "face"; shown: editor.rti }
                }
                Field { name: qsTr("Observaciones"); key: "notes" }
                Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.line }
                Label { text: editor.entry?qsTr("Agregar archivos"):qsTr("Archivos"); color: Theme.ink; font.weight: Font.DemiBold }
                Caption { text: editor.rti?qsTr("Elige la carpeta del RTI (PTM, RTI y sus fotografías) o archivos sueltos. Se copian y se comprueban; los originales no se tocan."):qsTr("Elige la carpeta del modelo, para que vaya con sus texturas (por ejemplo OBJ, MTL e imágenes), o archivos sueltos. Se copian y se comprueban; los originales no se tocan.") }
                Flow { Layout.fillWidth: true; spacing: 6
                    ActionButton { text: qsTr("Elegir carpeta…"); enabled: !editor.saving; onClicked: folderDialog.open() }
                    ActionButton { text: qsTr("Elegir archivos…"); enabled: !editor.saving; onClicked: filesDialog.open() }
                    ActionButton { visible: editor.folder.length>0||editor.sources.length>0; text: qsTr("Quitar selección"); enabled: !editor.saving; onClicked: {editor.folder="";editor.sources=[]} }
                }
                Caption { objectName: "captureSelection"; visible: text.length>0; color: Theme.body; wrapMode: Text.WrapAnywhere; text: editor.folder?qsTr("Carpeta completa: %1").arg(editor.folder):editor.sources.length?qsTr("%1 archivos: %2").arg(editor.sources.length).arg(editor.sources.slice(0,6).map(p=>p.replace(/^.*[\\/]/,"")).join(", ")+(editor.sources.length>6?"…":"")):"" }
                Label { visible: editor.saving; text: inventory.message; textFormat: Text.PlainText; color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
                ProgressBar { visible: editor.saving; indeterminate: true; Layout.fillWidth: true }
                Label { objectName: "captureError"; visible: text.length>0; text: editor.problem; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.Wrap; Layout.fillWidth: true }
            }
        }
        footer: Item { implicitHeight: Theme.controlHeight+24
            RowLayout { anchors.fill: parent; anchors.margins: 12; spacing: 8
                Item { Layout.fillWidth: true }
                ActionButton { text: editor.saving?qsTr("Cancelar copia"):qsTr("Cerrar sin guardar"); onClicked: if(editor.saving)inventory.cancel();else editor.close() }
                ActionButton { objectName: "captureSave"; variant: "primary"; text: qsTr("Guardar"); enabled: !editor.saving&&!inventory.busy; onClicked: editor.save() }
            }
        }
    }
    Dialog { id: retire; modal: true; parent: Overlay.overlay; anchors.centerIn: parent; width: Math.min(460,parent.width-32)
        property var entry: ({})
        property var file: null
        title: file?qsTr("Retirar archivo"):qsTr("Retirar captura")
        function begin(capture, item) { entry=capture;file=item;reason.text="";open();reason.forceActiveFocus() }
        contentItem: ColumnLayout { spacing: 8
            Caption { text: qsTr("No se borra nada del disco y puedes recuperarla después. Escribe el motivo:") }
            AppField { id: reason; Layout.fillWidth: true; Accessible.name: qsTr("Motivo") }
        }
        footer: Item { implicitHeight: Theme.controlHeight+24
            RowLayout { anchors.fill: parent; anchors.margins: 12; spacing: 8
                Item { Layout.fillWidth: true }
                ActionButton { text: qsTr("Cancelar"); onClicked: retire.close() }
                ActionButton { variant: "primary"; text: qsTr("Retirar"); enabled: reason.text.trim().length>0&&!inventory.busy
                    onClicked: {let values={capture:retire.entry.id,reason:reason.text};if(retire.file)values.file=retire.file.id;inventory.executeForm("captures.retire",values);retire.close()} }
            }
        }
    }
    FolderDialog { id: folderDialog; title: qsTr("Carpeta de la captura"); onAccepted: {editor.sources=[];editor.folder=inventory.localPath(selectedFolder)} }
    FileDialog { id: filesDialog; title: qsTr("Archivos de la captura"); fileMode: FileDialog.OpenFiles; onAccepted: {editor.folder="";editor.sources=selectedFiles.map(f=>inventory.localPath(f)).filter(f=>f)} }
}
