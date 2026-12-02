import QtQuick
import QtQuick.Controls
import "../themes"
TextArea {
    id: control
    implicitHeight: Math.max(90, contentHeight + topPadding + bottomPadding)
    font.pixelSize: Theme.bodySize
    color: Theme.ink
    placeholderTextColor: Theme.muted
    selectionColor: Theme.accentSoft
    selectedTextColor: Theme.ink
    leftPadding: 12; rightPadding: 12; topPadding: 10; bottomPadding: 10
    selectByMouse: true
    textFormat: TextEdit.PlainText
    wrapMode: TextEdit.Wrap
    background: Rectangle { color: Theme.content; radius: Theme.radiusSmall; border.color: control.activeFocus ? Theme.accent : Theme.dark ? Qt.rgba(1,1,1,.36) : Theme.strongLine; border.width: control.activeFocus ? 2 : 1 }
}
