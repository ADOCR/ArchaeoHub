import QtQuick
import QtQuick.Controls
import "../themes"

Flow {
    id: options
    objectName: "documentReadingOptions"
    required property var controller
    spacing: 8
    enabled: !controller.busy
    ComboBox {
        width: Math.min(310,options.width)
        model: [qsTr("Automática · OCR si falta texto"),qsTr("Sólo texto del PDF"),qsTr("OCR de todas las páginas")]
        currentIndex: Math.max(0,["auto","off","force"].indexOf(options.controller.ocrMode))
        Accessible.name: qsTr("Modo de lectura de páginas PDF")
        onActivated: options.controller.ocrMode=["auto","off","force"][currentIndex]
    }
    ComboBox {
        width: Math.min(200,options.width)
        enabled: options.controller.ocrMode!=="off"
        model: [qsTr("Español e inglés"),qsTr("Español"),qsTr("Inglés")]
        currentIndex: Math.max(0,["spa+eng","spa","eng"].indexOf(options.controller.ocrLanguage))
        Accessible.name: qsTr("Idioma de reconocimiento OCR")
        onActivated: options.controller.ocrLanguage=["spa+eng","spa","eng"][currentIndex]
    }
}
