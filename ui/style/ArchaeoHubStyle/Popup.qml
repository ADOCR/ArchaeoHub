import QtQuick
import QtQuick.Controls.Basic as Basic
import "../../themes"
// Ídem para todo Popup que no sea un Dialog (por ejemplo CommandPalette).
Basic.Popup {
    enter: Transition {
        NumberAnimation { properties: "opacity"; from: 0; to: 1; duration: Theme.motionModal; easing.type: Easing.OutCubic }
        NumberAnimation { properties: "scale"; from: .96; to: 1; duration: Theme.motionModal; easing.type: Easing.OutCubic }
    }
    exit: Transition {
        NumberAnimation { properties: "opacity"; from: 1; to: 0; duration: Theme.motionMicro; easing.type: Easing.InCubic }
        NumberAnimation { properties: "scale"; from: 1; to: .96; duration: Theme.motionMicro; easing.type: Easing.InCubic }
    }
}
