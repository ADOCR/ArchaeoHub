import QtQuick
import QtQuick.Controls.Basic as Basic
import "../../themes"
// Estilo de aplicación (QQuickStyle::setStyle en app/main.cpp). Añade a todo
// Dialog la entrada/salida modal de DESIGN.md §22 -opacidad y escala sutil,
// sin rebote- sin que cada página tenga que declararla por separado. Los
// controles que este estilo no redefine (Button, ComboBox, TextField…) caen
// solos al estilo Basic; esta vista no cambia nada más de Dialog.
Basic.Dialog {
    enter: Transition {
        NumberAnimation { properties: "opacity"; from: 0; to: 1; duration: Theme.motionModal; easing.type: Easing.OutCubic }
        NumberAnimation { properties: "scale"; from: .96; to: 1; duration: Theme.motionModal; easing.type: Easing.OutCubic }
    }
    exit: Transition {
        NumberAnimation { properties: "opacity"; from: 1; to: 0; duration: Theme.motionMicro; easing.type: Easing.InCubic }
        NumberAnimation { properties: "scale"; from: 1; to: .96; duration: Theme.motionMicro; easing.type: Easing.InCubic }
    }
}
