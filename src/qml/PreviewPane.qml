// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import UOhub

// The part of the camera tab that stays in place while the settings scroll
ColumnLayout {
    id: pane
    property bool shown: false                  // the tab is open and the window is not minimized
    property real maxHeight: 300
    property real inset: Kirigami.Units.largeSpacing        // side margins of the controls under the picture
    readonly property var mode: view.modes.find(m => m.lines === view.lines) ?? null

    spacing: Kirigami.Units.smallSpacing
    onShownChanged: if (!shown) view.on = false

    Rectangle {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(width * 9 / 16, pane.maxHeight)
        color: "black"
        CameraView {
            id: view
            objectName: "cameraView"
            anchors.fill: parent
            node: camera.state.node ?? ""
        }
        ColumnLayout {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.gridUnit * 2
            visible: !view.on
            QQC2.Label {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap; color: "#ddd"
                text: view.error === "busy" ? qsTr("Another program is using the camera. Close it there and try again.")
                    : view.error !== "" ? qsTr("Could not turn the camera on. Plug it in again and press Refresh.") : qsTr("The camera is off")
            }
            QQC2.Button {
                Layout.alignment: Qt.AlignHCenter
                text: qsTr("Turn on preview"); icon.name: "camera-video"
                onClicked: view.on = true
            }
        }
        QQC2.Label {
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
            padding: Kirigami.Units.smallSpacing
            visible: view.on && view.stalled
            wrapMode: Text.WordWrap; color: "white"
            text: qsTr("The camera stopped sending the picture. Turn the preview off and on, or plug the camera in again.")
            background: Rectangle { color: "#c0800000" }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: pane.inset
        Layout.rightMargin: pane.inset
        QQC2.ComboBox {
            Layout.fillWidth: true
            wheelEnabled: false
            Accessible.name: qsTr("Resolution")
            model: view.modes.map(m => m.width + " × " + m.lines)
            currentIndex: view.modes.findIndex(m => m.lines === view.lines)
            onActivated: i => view.choose(view.modes[i].lines, view.rate)
        }
        QQC2.ComboBox {
            wheelEnabled: false
            Accessible.name: qsTr("Frames per second")
            model: (pane.mode?.rates ?? []).map(r => qsTr("%1 fps").arg(r))
            currentIndex: (pane.mode?.rates ?? []).indexOf(view.rate)
            onActivated: i => view.choose(view.lines, pane.mode.rates[i])
        }
        QQC2.ToolButton {
            checkable: true; checked: view.mirror
            icon.name: "object-flip-horizontal"; display: QQC2.AbstractButton.IconOnly
            text: qsTr("Mirror the preview")
            QQC2.ToolTip.text: text; QQC2.ToolTip.visible: hovered
            onToggled: view.mirror = checked
        }
        QQC2.Button {
            visible: view.on
            text: qsTr("Turn off"); icon.name: "camera-off"
            onClicked: view.on = false
        }
    }
    QQC2.Label {
        Layout.fillWidth: true
        Layout.leftMargin: pane.inset
        Layout.rightMargin: pane.inset
        Layout.bottomMargin: Kirigami.Units.smallSpacing
        wrapMode: Text.WordWrap; opacity: 0.7; font: Kirigami.Theme.smallFont
        text: view.on ? qsTr("Receiving %1 frames per second").arg(view.measured)
            : qsTr("Resolution and frame rate are for the preview. Other programs choose their own.")
    }
}
