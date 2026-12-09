import QtQuick
import QtQuick.Controls.Basic as Basic
import "../../themes"
// El TabButton de Basic usa palette.dark como fondo; ese color es el de los bordes de control y
// dejaba las pestañas sin elegir grises y con poco contraste. Mismo aspecto que las del inventario.
Basic.TabButton {
    id: control
    implicitHeight: Theme.controlHeight
    contentItem: Text { text: control.text; font: control.font; color: Theme.ink; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
    background: Rectangle { radius: 8; color: control.checked?Theme.accentSoft:Theme.surface2; border.width: control.visualFocus?2:1; border.color: control.visualFocus?Theme.accent:Theme.line }
}
