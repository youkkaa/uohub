// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

Kirigami.ApplicationWindow {
    id: root
    title: Qt.application.displayName
    width: Kirigami.Units.gridUnit * 28
    height: Kirigami.Units.gridUnit * 40
    minimumWidth: Kirigami.Units.gridUnit * 23
    minimumHeight: Kirigami.Units.gridUnit * 20

    property alias tab: tabs.currentIndex
    readonly property var device: tab === 3 ? camera : tab === 2 ? headset : mouse

    onClosing: { mouseTab.flush(); headsetTab.flush() }

    pageStack.initialPage: Kirigami.ScrollablePage {
        title: root.tab === 3 ? (camera.state.name ?? qsTr("Camera")) : root.tab === 2 ? "PRO X 2 LIGHTSPEED" : "X2 SUPERSTRIKE"
        actions: [
            Kirigami.Action {
                visible: root.device.ready && root.tab !== 3
                text: qsTr("Battery %1%").arg(root.device.state.battery ?? 0)
                icon.name: "battery-symbolic"
                enabled: false
            },
            Kirigami.Action {
                text: qsTr("Refresh"); icon.name: "view-refresh"
                displayHint: Kirigami.DisplayHint.IconOnly
                enabled: !root.device.busy
                onTriggered: root.device.refresh()
            }
        ]
        header: ColumnLayout {
            spacing: 0
            QQC2.TabBar {
                id: tabs
                Layout.fillWidth: true
                QQC2.TabButton { width: tabs.width / 4; text: qsTr("Mouse"); icon.name: "input-mouse" }
                QQC2.TabButton { width: tabs.width / 4; text: qsTr("Profiles"); icon.name: "user-identity" }
                QQC2.TabButton { width: tabs.width / 4; text: qsTr("Headset"); icon.name: "audio-headphones" }
                QQC2.TabButton { width: tabs.width / 4; text: qsTr("Camera"); icon.name: "camera-web" }
            }
            PreviewPane {
                id: previewPane
                Layout.fillWidth: true
                visible: root.tab === 3 && camera.ready
                shown: root.tab === 3 && root.visible && root.visibility !== Window.Minimized
                maxHeight: root.height * 0.42
            }
        }

        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing

            // Shown only when the udev rule is missing; packages install it by themselves
            Kirigami.InlineMessage {
                Layout.fillWidth: true
                type: access.error ? Kirigami.MessageType.Error : Kirigami.MessageType.Warning
                visible: root.device.denied
                text: (access.error ? access.error + " " : "")
                    + qsTr("The app needs permission to talk to your Logitech devices. Press the button and enter your password, this is done only once.")
                actions: Kirigami.Action {
                    text: access.busy ? qsTr("Waiting for the password…") : qsTr("Allow access")
                    icon.name: "dialog-password"
                    enabled: !access.busy
                    onTriggered: access.allow()
                }
            }
            Kirigami.InlineMessage {
                Layout.fillWidth: true
                type: Kirigami.MessageType.Error
                text: root.device.error
                visible: text !== "" && !root.device.denied
                actions: Kirigami.Action { text: qsTr("Try again"); icon.name: "view-refresh"; onTriggered: root.device.refresh() }
            }
            Kirigami.InlineMessage {
                Layout.fillWidth: true
                type: Kirigami.MessageType.Information
                visible: root.device.solaar && root.device.error === ""
                text: qsTr("Solaar may bring the old settings back. Quit Solaar once, then press Done here.")
                actions: Kirigami.Action {
                    text: qsTr("Done"); icon.name: "dialog-ok"
                    onTriggered: { mouse.refresh(); headset.refresh() }
                }
            }

            MouseTab { id: mouseTab; visible: root.tab === 0; enabled: mouse.ready; Layout.fillWidth: true }
            ProfilesTab {
                visible: root.tab === 1; enabled: mouse.ready && !mouse.busy; Layout.fillWidth: true
                onAboutToSwitch: mouseTab.flush()
            }
            HeadsetTab { id: headsetTab; visible: root.tab === 2; enabled: headset.ready; Layout.fillWidth: true }
            CameraTab { visible: root.tab === 3 && camera.ready; size: previewPane.mode; Layout.fillWidth: true }

            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                Layout.preferredHeight: Kirigami.Units.gridUnit
                opacity: 0.7
                QQC2.BusyIndicator {
                    running: root.device.busy && root.tab !== 3; visible: running
                    Layout.preferredHeight: Kirigami.Units.iconSizes.small
                    Layout.preferredWidth: Kirigami.Units.iconSizes.small
                }
                QQC2.Label {
                    text: root.tab === 3 ? (camera.ready && !camera.error ? qsTr("Saved on this computer") : "")
                        : root.device.busy ? (root.device.ready ? qsTr("One moment…") : qsTr("Reading the device…"))
                        : root.device.error || !root.device.ready ? ""
                        : root.tab === 2 ? qsTr("Saved in the headset") : qsTr("Saved in the mouse")
                }
            }
        }
    }
}
