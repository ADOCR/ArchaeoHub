import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "../themes"

ColumnLayout {
    id: root
    objectName: "qrAppearance"
    property color foregroundColor: "#102724"
    property color backgroundColor: "#ffffff"
    property bool choosingBackground: false
    readonly property var inkColors: [
        {name:qsTr("Negro"),value:"#111111"}, {name:qsTr("Verde mineral"),value:"#102724"},
        {name:qsTr("Azul marino"),value:"#17365d"}, {name:qsTr("Azul"),value:"#183f7a"},
        {name:qsTr("Morado"),value:"#49305f"}, {name:qsTr("Terracota"),value:"#693d2c"},
        {name:qsTr("Granate"),value:"#702b3b"}, {name:qsTr("Grafito"),value:"#343a40"}]
    readonly property var paperColors: [
        {name:qsTr("Blanco"),value:"#ffffff"}, {name:qsTr("Marfil"),value:"#fff8e7"},
        {name:qsTr("Gris claro"),value:"#f2f5f7"}, {name:qsTr("Verde muy claro"),value:"#edf7f1"}]
    readonly property real inkLuminance: luminance(foregroundColor)
    readonly property real paperLuminance: luminance(backgroundColor)
    readonly property bool contrastValid: inkLuminance < paperLuminance && (paperLuminance+.05)/(inkLuminance+.05)>=4.5
    signal appearanceChanged()
    onForegroundColorChanged: appearanceChanged()
    onBackgroundColorChanged: appearanceChanged()

    function luminance(color) {
        function linear(value) { return value<=.04045?value/12.92:Math.pow((value+.055)/1.055,2.4) }
        return .2126*linear(color.r)+.7152*linear(color.g)+.0722*linear(color.b)
    }
    function openPalette(background) { choosingBackground=background;colorPalette.open() }
    function openCustomPicker() { picker.selectedColor=choosingBackground?backgroundColor:foregroundColor;picker.open() }
    function applyColor(color) {
        let opaque=Qt.rgba(color.r,color.g,color.b,1)
        if(choosingBackground)backgroundColor=opaque;else foregroundColor=opaque
    }

    Label { text: qsTr("Colores del QR"); color: Theme.body }
    Flow { Layout.fillWidth: true; spacing: 8
        Button { id: inkButton; objectName: "qrInkColorButton"; text: qsTr("Color del código"); implicitHeight: Theme.controlHeight; implicitWidth: inkContent.implicitWidth+28; activeFocusOnTab: true
            Accessible.name: qsTr("Elegir color del código")
            contentItem: RowLayout { id: inkContent; spacing: 8
                Rectangle { Layout.preferredWidth: 20; Layout.preferredHeight: 20; radius: 5; color: root.foregroundColor; border.color: Theme.strongLine }
                Label { text: inkButton.text; color: Theme.ink }
            }
            background: Rectangle { radius: 8; color: inkButton.hovered?Theme.surface2:Theme.content; border.width: inkButton.activeFocus?2:1; border.color: inkButton.activeFocus?Theme.accent:Theme.line }
            onClicked: root.openPalette(false)
        }
        Button { id: paperButton; objectName: "qrPaperColorButton"; text: qsTr("Color del fondo"); implicitHeight: Theme.controlHeight; implicitWidth: paperContent.implicitWidth+28; activeFocusOnTab: true
            Accessible.name: qsTr("Elegir color del fondo")
            contentItem: RowLayout { id: paperContent; spacing: 8
                Rectangle { Layout.preferredWidth: 20; Layout.preferredHeight: 20; radius: 5; color: root.backgroundColor; border.color: Theme.strongLine }
                Label { text: paperButton.text; color: Theme.ink }
            }
            background: Rectangle { radius: 8; color: paperButton.hovered?Theme.surface2:Theme.content; border.width: paperButton.activeFocus?2:1; border.color: paperButton.activeFocus?Theme.accent:Theme.line }
            onClicked: root.openPalette(true)
        }
        ActionButton { text: qsTr("Restablecer"); onClicked: {root.foregroundColor="#102724";root.backgroundColor="#ffffff"} }
    }
    Label { text: root.contrastValid?qsTr("Código oscuro sobre fondo claro para facilitar la lectura."):qsTr("Esta combinación tiene poco contraste. Elige un código más oscuro o un fondo más claro."); color: root.contrastValid?Theme.muted:Theme.error; wrapMode: Text.Wrap; Layout.fillWidth: true; font.pixelSize: Theme.caption }

    Dialog { id: colorPalette; objectName: "qrPaletteDialog"; title: root.choosingBackground?qsTr("Color del fondo"):qsTr("Color del código"); modal: true; anchors.centerIn: Overlay.overlay; width: Math.max(280,Math.min(440,(Overlay.overlay?Overlay.overlay.width:root.width)-32))
        contentItem: ColumnLayout { spacing: 14
            Label { text: qsTr("Elige una muestra o selecciona un color personalizado."); color: Theme.body; wrapMode: Text.Wrap; Layout.fillWidth: true }
            Flow { Layout.fillWidth: true; spacing: 8
                Repeater { model: root.choosingBackground?root.paperColors:root.inkColors
                    delegate: Button { id: swatch; required property var modelData; required property int index; objectName: "qrPaletteSwatch"+index; width: 44; height: 44; activeFocusOnTab: true
                        readonly property bool selected: (root.choosingBackground?root.backgroundColor:root.foregroundColor).toString()===modelData.value
                        Accessible.name: modelData.name+(selected?qsTr(" · seleccionado"):"")
                        ToolTip.visible: hovered; ToolTip.text: modelData.name
                        contentItem: Label { text: swatch.selected?"✓":""; color: root.choosingBackground?"#102724":"#ffffff"; font.pixelSize: 22; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        background: Rectangle { radius: 9; color: swatch.modelData.value; border.width: swatch.activeFocus||swatch.selected?3:1; border.color: swatch.activeFocus||swatch.selected?Theme.accent:Theme.strongLine }
                        onClicked: {root.applyColor(Qt.color(modelData.value));colorPalette.close()}
                    }
                }
            }
            RowLayout { Layout.fillWidth: true
                ActionButton { text: qsTr("Elegir otro color…"); onClicked: {colorPalette.close();root.openCustomPicker()} }
                Item { Layout.fillWidth: true }
                ActionButton { text: qsTr("Cerrar"); onClicked: colorPalette.close() }
            }
        }
    }
    ColorDialog { id: picker; objectName: "qrCustomColorDialog"; title: root.choosingBackground?qsTr("Elegir color del fondo"):qsTr("Elegir color del código"); options: ColorDialog.DontUseNativeDialog
        onAccepted: root.applyColor(selectedColor)
    }
}
