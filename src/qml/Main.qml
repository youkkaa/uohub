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
    // A big window: the mouse next to its profiles, the preview next to the camera settings
    readonly property bool wide: width >= Kirigami.Units.gridUnit * 50
    onWideChanged: if (wide && tab === 1) tab = 0
    readonly property var device: tab === 3 ? camera : tab === 2 ? headset : mouse

    ReportDialog { id: reportDialog }
    onClosing: { mouseTab.flush(); headsetTab.flush() }

    pageStack.initialPage: Kirigami.ScrollablePage {
        id: page
        readonly property bool preview: root.tab === 3 && camera.ready
        readonly property bool beside: root.wide && preview
        readonly property real settingsWidth: Math.max(Kirigami.Units.gridUnit * 24, Math.min(Kirigami.Units.gridUnit * 36, width * 0.4))
        // lines and sliders longer than this are hard to use, so the rest of the window is left for margins
        readonly property real margin: Math.max(Kirigami.Units.gridUnit, (width - Kirigami.Units.gridUnit * (root.wide ? 72 : 40)) / 2)
        leftPadding: beside ? width - settingsWidth : margin
        rightPadding: beside ? Kirigami.Units.gridUnit : margin
        topPadding: root.wide && !beside ? Math.max(Kirigami.Units.gridUnit, (height - Kirigami.Units.gridUnit * 34) * 0.35) : Kirigami.Units.gridUnit

        title: root.tab === 3 ? (camera.state.name ?? qsTr("Camera")) : root.tab === 2 ? (headset.model || qsTr("Headset")) : "X2 SUPERSTRIKE"
        actions: [
            Kirigami.Action {
                visible: root.device.state.battery !== undefined
                text: qsTr("Battery %1%").arg(root.device.state.battery ?? 0)
                icon.name: "battery-symbolic"
                enabled: false
            },
            Kirigami.Action {
                text: qsTr("Refresh"); icon.name: "view-refresh"
                displayHint: Kirigami.DisplayHint.IconOnly
                enabled: !root.device.busy
                onTriggered: root.device.refresh()
            },
            Kirigami.Action {
                text: qsTr("Menu"); icon.name: "application-menu"
                displayHint: Kirigami.DisplayHint.IconOnly
                Kirigami.Action {
                    text: qsTr("Always keep in the tray"); visible: trayIcon.available
                    checkable: true; checked: trayIcon.tray
                    onTriggered: { trayIcon.setTray(checked); checked = Qt.binding(() => trayIcon.tray) }
                }
                Kirigami.Action {
                    text: qsTr("Start with the system"); visible: trayIcon.available && trayIcon.canStart
                    enabled: trayIcon.tray            // it starts in the tray
                    checkable: true; checked: trayIcon.tray && trayIcon.start
                    onTriggered: { trayIcon.setStart(checked); checked = Qt.binding(() => trayIcon.tray && trayIcon.start) }
                }
                Kirigami.Action { separator: true; visible: trayIcon.available }
                Kirigami.Action { text: qsTr("Report or idea…"); icon.name: "tools-report-bug"; onTriggered: reportDialog.open() }
                Kirigami.Action { text: qsTr("Project page"); icon.name: "internet-services"; onTriggered: report.open("home") }
                Kirigami.Action { text: qsTr("Support the author"); icon.name: "help-donate"; visible: report.support; onTriggered: report.open("support") }
                Kirigami.Action { text: qsTr("Version %1").arg(report.version); enabled: false }
            }
        ]
        header: ColumnLayout {
            spacing: 0
            QQC2.TabBar {
                id: tabs
                Layout.fillWidth: true
                Layout.maximumWidth: Kirigami.Units.gridUnit * (root.wide ? 48 : 40)
                Layout.alignment: Qt.AlignHCenter
                readonly property real one: width / (root.wide ? 3 : 4)
                QQC2.TabButton { width: tabs.one; text: qsTr("Mouse"); icon.name: "input-mouse" }
                QQC2.TabButton { width: root.wide ? 0 : tabs.one; visible: !root.wide; text: qsTr("Profiles"); icon.name: "user-identity" }
                QQC2.TabButton { width: tabs.one; text: qsTr("Headset"); icon.name: "audio-headphones" }
                QQC2.TabButton { width: tabs.one; text: qsTr("Camera"); icon.name: "camera-web" }
            }
            Item {
                id: above
                Layout.fillWidth: true
                visible: page.preview && !root.wide
                implicitHeight: previewPane.implicitHeight
            }
        }
        // the same preview is above the settings in a narrow window and to the left of them in a wide one
        Item {
            id: aside
            parent: page
            z: 1
            x: Kirigami.Units.gridUnit
            y: page.header.y + page.header.height + Kirigami.Units.gridUnit
            width: page.leftPadding - Kirigami.Units.gridUnit * 2
            height: page.height - y - Kirigami.Units.gridUnit
            visible: page.beside
        }
        PreviewPane {
            id: previewPane
            parent: root.wide ? aside : above
            width: parent.width
            visible: page.preview
            inset: root.wide ? 0 : Kirigami.Units.largeSpacing
            shown: root.tab === 3 && root.visible && root.visibility !== Window.Minimized
            maxHeight: root.wide ? aside.height - Kirigami.Units.gridUnit * 5 : root.height * 0.42
        }

        ColumnLayout {
            spacing: Kirigami.Units.largeSpacing

            // several headsets at once: choose one
            RowLayout {
                Layout.fillWidth: true
                visible: root.tab === 2 && headset.models.length > 1
                Repeater {
                    model: headset.models
                    QQC2.Button {
                        required property string modelData
                        text: modelData
                        icon.name: headset.model === modelData ? "checkmark" : "audio-headphones"
                        font.bold: headset.model === modelData
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        down: headset.model === modelData ? true : undefined
                        onClicked: if (headset.model !== modelData) { headsetTab.flush(); headset.select(modelData) }
                    }
                }
            }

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

            RowLayout {
                visible: root.tab < 2
                Layout.fillWidth: true
                spacing: Kirigami.Units.gridUnit
                MouseTab {
                    id: mouseTab
                    visible: root.wide || root.tab === 0; enabled: mouse.ready; wide: root.wide
                    Layout.fillWidth: true; Layout.preferredWidth: 4; Layout.alignment: Qt.AlignTop
                }
                ProfilesTab {
                    // next to the sliders it would blink at every change; actions are queued anyway
                    visible: root.wide || root.tab === 1; enabled: mouse.ready && (root.wide || !mouse.busy); wide: root.wide
                    Layout.fillWidth: true; Layout.preferredWidth: 3; Layout.fillHeight: root.wide; Layout.alignment: Qt.AlignTop
                    onAboutToSwitch: mouseTab.flush()
                }
            }
            HeadsetTab { id: headsetTab; visible: root.tab === 2; enabled: headset.ready; wide: root.wide; Layout.fillWidth: true }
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
