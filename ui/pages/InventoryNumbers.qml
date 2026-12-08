import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../themes"
import "../components"

// Serie de números de artefacto del sitio: número inicial y reajuste antes de una entrega.
ScrollView {
    id: root
    objectName: "inventoryNumbers"
    clip: true
    contentWidth: availableWidth
    property var numbering: ({})
    property var preview: null
    property string responsibleName: ""
    readonly property var series: numbering.series || null

    function load() { preview=null; reason.text=""; inventory.executeForm("numbers.open") }
    function text(change) { return qsTr("%1 → %2 · %3").arg(change.old).arg(change.new).arg(change.title) }

    Connections { target: inventory
        function onCompleted(ok) {
            if(inventory.operation.indexOf("numbers.")!==0)return
            if(!ok){if(inventory.operation==="numbers.shift")root.preview=null;return}
            let result=inventory.formResult
            root.numbering=result.numbering||{}
            root.responsibleName=result.responsible||""
            root.preview=result.preview||null
            if(root.series&&inventory.operation!=="numbers.preview"){first.text=String(root.series.first);reference.text=root.series.reference}
            if(inventory.operation==="numbers.shift"){newFirst.text="";reason.text=""}
        }
    }

    component Caption: Label { textFormat: Text.PlainText; color: Theme.muted; font.pixelSize: Theme.caption; wrapMode: Text.Wrap; Layout.fillWidth: true }
    component Body: Label { textFormat: Text.PlainText; color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }

    ColumnLayout {
        width: root.availableWidth
        spacing: 8
        Body { text: qsTr("El Museo entrega el número inicial y el equipo continúa la serie. Un artefacto hallado dentro de otro lleva letra (50a). Aplica sólo a la colección Artefactos; sin serie guardada todo funciona como antes.") }
        Label { visible: !!root.series; color: Theme.ink; font.weight: Font.DemiBold; text: qsTr("Siguiente número: %1").arg(root.numbering.next||"") }
        Caption { visible: root.numbering.numbered!==undefined; text: qsTr("Artefactos con número: %1 · sin número: %2 · con otro texto: %3").arg(root.numbering.numbered||0).arg(root.numbering.blank||0).arg(root.numbering.notInteger||0) }
        Caption { visible: (root.numbering.repeatedCount||0)>0; color: Theme.warning; text: qsTr("Números repetidos que conviene revisar: %1").arg((root.numbering.repeated||[]).join(", ")) }
        Caption { visible: (root.numbering.belowFirst||0)>0; color: Theme.warning; text: qsTr("%1 artefactos tienen un número anterior al inicio de la serie. No se cambian.").arg(root.numbering.belowFirst||0) }
        Caption { text: root.responsibleName?qsTr("Arqueólogo a cargo: %1").arg(root.responsibleName):qsTr("Arqueólogo a cargo (se escribe una sola vez)") }
        AppField { id: responsible; visible: !root.responsibleName; Layout.fillWidth: true; Accessible.name: qsTr("Arqueólogo a cargo") }
        Caption { text: qsTr("Número inicial que dio el Museo") }
        AppField { id: first; objectName: "numbersFirst"; Layout.fillWidth: true; inputMethodHints: Qt.ImhDigitsOnly; Accessible.name: qsTr("Número inicial") }
        Caption { text: qsTr("Cómo y cuándo se recibió (oficio, correo, fecha)") }
        AppField { id: reference; Layout.fillWidth: true; maximumLength: 300; Accessible.name: qsTr("Cómo y cuándo se recibió") }
        ActionButton { text: qsTr("Guardar serie"); variant: "primary"; enabled: !inventory.busy&&first.text.trim().length>0&&reference.text.trim().length>0
            onClicked: inventory.executeForm("numbers.series",{first:first.text,reference:reference.text,responsible:responsible.text}) }
        Rectangle { visible: !!root.series; Layout.fillWidth: true; implicitHeight: 1; color: Theme.line }
        Label { visible: !!root.series; text: qsTr("Reajuste antes de una entrega"); color: Theme.ink; font.weight: Font.DemiBold }
        Body { visible: !!root.series; text: qsTr("Corre toda la serie para que empiece en otro número, conservando los saltos. Lo entregado, descartado o importado no cambia.") }
        RowLayout { visible: !!root.series; Layout.fillWidth: true
            AppField { id: newFirst; objectName: "numbersNewFirst"; Layout.fillWidth: true; placeholderText: qsTr("Nuevo número inicial"); inputMethodHints: Qt.ImhDigitsOnly; Accessible.name: qsTr("Nuevo número inicial"); onTextChanged: root.preview=null }
            ActionButton { text: qsTr("Ver cambios"); enabled: !inventory.busy&&newFirst.text.trim().length>0; onClicked: inventory.executeForm("numbers.preview",{first:newFirst.text}) }
        }
        Body { visible: !!root.preview; text: root.preview?qsTr("Números que cambian: %1 · registros sin cambio: %2").arg(root.preview.changes.length).arg(root.preview.staying.length):"" }
        ListView { visible: !!root.preview; Layout.fillWidth: true; Layout.preferredHeight: Math.min(200,contentHeight); clip: true; ScrollBar.vertical: ScrollBar {}
            model: root.preview?root.preview.changes.map(c=>root.text(c)).concat(root.preview.staying.map(s=>qsTr("Sin cambio (%1): %2").arg(s.why).arg(s.title))):[]
            delegate: Caption { required property string modelData; width: ListView.view.width; color: Theme.body; text: modelData }
        }
        Body { visible: !!root.preview; color: Theme.warning; text: qsTr("Antes de aplicar: las piezas ya marcadas, las etiquetas impresas y las fotos o carpetas con el número anterior no cambian solas. Los códigos QR siguen sirviendo.") }
        AppField { id: reason; visible: !!root.preview; Layout.fillWidth: true; maximumLength: 300; placeholderText: qsTr("Motivo del reajuste (necesario)"); Accessible.name: qsTr("Motivo del reajuste") }
        ActionButton { visible: !!root.preview; text: qsTr("Aplicar reajuste"); variant: "primary"; enabled: !inventory.busy&&reason.text.trim().length>0
            onClicked: inventory.executeForm("numbers.shift",{first:newFirst.text,token:root.preview.token,reason:reason.text,responsible:responsible.text}) }
        Caption { visible: !!root.series; text: qsTr("Un reajuste se deshace desde Formularios y QR → Laboratorio → Bitácora.") }
        Label { visible: inventory.error; text: inventory.message; textFormat: Text.PlainText; color: Theme.error; wrapMode: Text.Wrap; Layout.fillWidth: true }
    }
}
