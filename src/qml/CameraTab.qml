// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: tab
    spacing: Kirigami.Units.largeSpacing
    readonly property var controls: camera.state.controls ?? ({})
    property var edits: ({})                    // moved on the screen but not yet confirmed by the camera
    property bool pressed: false
    property var size: null                     // resolution chosen in the preview: {width, lines}
    readonly property int zoomLimit: {
        const s = camera.state.sensor ?? []
        return s.length === 2 && size ? Math.floor(Math.min(s[0] / size.width, s[1] / size.lines) * 100) : 0
    }

    function value(key) { return edits[key] ?? controls[key]?.value ?? 0 }
    function edit(key, v) {
        if (v === value(key)) return
        edits = Object.assign({}, edits, { [key]: v })
        camera.setControl(key, v)
    }
    function has(...keys) { return keys.some(k => controls[k] !== undefined) }

    Connections {
        target: camera
        function onChanged() { if (!camera.busy && !tab.pressed) tab.edits = ({}) }
    }
    onPressedChanged: if (!pressed && !camera.busy) edits = ({})

    component Toggle: QQC2.Switch {
        required property string key
        property int onValue: 1
        property int offValue: 0
        visible: tab.controls[key] !== undefined
        checked: tab.value(key) === onValue
        onToggled: { tab.edit(key, checked ? onValue : offValue); checked = Qt.binding(() => tab.value(key) === onValue) }
    }

    RowLayout {
        Layout.fillWidth: true
        QQC2.Label { text: qsTr("Mode") }
        QQC2.ComboBox {
            id: modes
            Layout.fillWidth: true
            wheelEnabled: false
            Accessible.name: qsTr("Camera mode")
            readonly property var names: camera.state.modes ?? []
            readonly property bool changed: camera.state.changed ?? false
            model: [qsTr("Default"), ...names, ...(changed ? [qsTr("My settings, not saved as a mode")] : [])]
            currentIndex: changed ? names.length + 1 : names.indexOf(camera.state.mode ?? "") + 1
            onActivated: i => {
                if (i <= names.length) camera.select(i === 0 ? "" : names[i - 1])
                currentIndex = Qt.binding(() => changed ? names.length + 1 : names.indexOf(camera.state.mode ?? "") + 1)
            }
        }
        QQC2.ToolButton {
            icon.name: "list-add"; display: QQC2.AbstractButton.IconOnly; text: qsTr("Save as a new mode")
            QQC2.ToolTip.text: text; QQC2.ToolTip.visible: hovered
            onClicked: { modeName.text = ""; modeDialog.open() }
        }
        QQC2.ToolButton {
            icon.name: "edit-delete"; display: QQC2.AbstractButton.IconOnly; text: qsTr("Delete the mode")
            enabled: (camera.state.mode ?? "") !== ""
            QQC2.ToolTip.text: text; QQC2.ToolTip.visible: hovered
            onClicked: { deleteDialog.name = camera.state.mode; deleteDialog.open() }
        }
    }

    Kirigami.AbstractCard {
        Layout.fillWidth: true
        visible: tab.has("zoom", "pan", "tilt")
        contentItem: ColumnLayout {
            Kirigami.Heading { text: qsTr("Position"); level: 2 }
            CameraRow { tab: tab.self; key: "zoom"; limit: tab.zoomLimit; label: qsTr("Zoom"); show: v => (v / 100).toLocaleString(Qt.locale(), "f", 2) + "×"; Layout.fillWidth: true }
            CameraRow { tab: tab.self; key: "pan"; label: qsTr("Left and right"); show: v => Math.round(v / 3600); enabled: tab.value("zoom") > 100; Layout.fillWidth: true }
            CameraRow { tab: tab.self; key: "tilt"; label: qsTr("Up and down"); show: v => Math.round(v / 3600); enabled: tab.value("zoom") > 100; Layout.fillWidth: true }
            QQC2.Label {
                visible: tab.value("zoom") <= 100 && tab.has("pan", "tilt")
                Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7; font: Kirigami.Theme.smallFont
                text: qsTr("Zoom in to move the picture.")
            }
            QQC2.Label {
                visible: tab.zoomLimit > 0
                Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7; font: Kirigami.Theme.smallFont
                text: tab.size ? qsTr("At %1 × %2 this camera zooms up to %3×. A lower resolution allows more, in other programs too.").arg(tab.size.width).arg(tab.size.lines)
                    .arg((tab.zoomLimit / 100).toLocaleString(Qt.locale(), "f", 2)) : ""
            }
        }
    }

    Kirigami.AbstractCard {
        Layout.fillWidth: true
        visible: tab.has("focus", "exposure", "gain", "low_light", "backlight", "flicker")
        contentItem: ColumnLayout {
            Kirigami.Heading { text: qsTr("Focus and light"); level: 2 }
            Toggle { key: "focus_auto"; text: qsTr("Auto focus") }
            CameraRow { tab: tab.self; key: "focus"; label: qsTr("Focus"); enabled: tab.value("focus_auto") === 0; Layout.fillWidth: true }
            Toggle { key: "exposure_auto"; text: qsTr("Auto exposure"); onValue: 3; offValue: 1 }
            CameraRow {
                tab: tab.self; key: "exposure"; label: qsTr("Shutter speed"); even: false
                enabled: tab.value("exposure_auto") === 1; Layout.fillWidth: true
                show: v => qsTr("1/%1 s").arg(Math.max(1, Math.round(10000 / Math.max(1, v))))
            }
            CameraRow { tab: tab.self; key: "gain"; label: qsTr("Gain"); enabled: tab.value("exposure_auto") === 1; Layout.fillWidth: true }
            Toggle { key: "low_light"; text: qsTr("Brighter in the dark, fewer frames") }
            Toggle { key: "backlight"; text: qsTr("Bright window behind me") }
            RowLayout {
                visible: tab.has("flicker")
                QQC2.Label { text: qsTr("Lamp flicker"); Layout.preferredWidth: Kirigami.Units.gridUnit * 7 }
                QQC2.ComboBox {
                    Layout.fillWidth: true
                    wheelEnabled: false
                    Accessible.name: qsTr("Lamp flicker")
                    model: [qsTr("Do not correct"), qsTr("50 Hz, Europe and Asia"), qsTr("60 Hz, America")]
                    currentIndex: tab.value("flicker")
                    onActivated: i => { tab.edit("flicker", i); currentIndex = Qt.binding(() => tab.value("flicker")) }
                }
            }
        }
    }

    Kirigami.AbstractCard {
        Layout.fillWidth: true
        visible: tab.has("brightness", "contrast", "saturation", "sharpness", "white")
        contentItem: ColumnLayout {
            Kirigami.Heading { text: qsTr("Color"); level: 2 }
            Toggle { key: "white_auto"; text: qsTr("Auto white balance") }
            CameraRow { tab: tab.self; key: "white"; label: qsTr("Color temperature"); show: v => qsTr("%1 K").arg(v); enabled: tab.value("white_auto") === 0; Layout.fillWidth: true }
            CameraRow { tab: tab.self; key: "brightness"; label: qsTr("Brightness"); Layout.fillWidth: true }
            CameraRow { tab: tab.self; key: "contrast"; label: qsTr("Contrast"); Layout.fillWidth: true }
            CameraRow { tab: tab.self; key: "saturation"; label: qsTr("Saturation"); Layout.fillWidth: true }
            CameraRow { tab: tab.self; key: "sharpness"; label: qsTr("Sharpness"); Layout.fillWidth: true }
        }
    }
    readonly property var self: tab

    Kirigami.Dialog {
        id: modeDialog
        title: qsTr("New camera mode")
        padding: Kirigami.Units.largeSpacing
        preferredWidth: Kirigami.Units.gridUnit * 18
        standardButtons: Kirigami.Dialog.NoButton
        function submit() { if (modeName.text.trim() !== "") { camera.create(modeName.text); close() } }
        customFooterActions: [
            Kirigami.Action { text: qsTr("Create"); icon.name: "dialog-ok"; enabled: modeName.text.trim() !== ""; onTriggered: modeDialog.submit() },
            Kirigami.Action { text: qsTr("Cancel"); icon.name: "dialog-cancel"; onTriggered: modeDialog.close() }
        ]
        onOpened: modeName.forceActiveFocus()
        ColumnLayout {
            QQC2.TextField {
                id: modeName
                Layout.fillWidth: true
                maximumLength: 24
                placeholderText: qsTr("For example, Stream or Calls")
                Accessible.name: qsTr("Mode name")
                onAccepted: modeDialog.submit()
            }
            QQC2.Label {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
                text: qsTr("Remembers the current settings. Further changes are saved to this mode.")
            }
        }
    }
    Kirigami.PromptDialog {
        id: deleteDialog
        property string name
        title: qsTr("Delete the mode?")
        subtitle: qsTr("“%1” will be deleted. The camera keeps its current settings.").arg(name)
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action { text: qsTr("Delete"); icon.name: "edit-delete"; onTriggered: { camera.remove(deleteDialog.name); deleteDialog.close() } },
            Kirigami.Action { text: qsTr("Cancel"); icon.name: "dialog-cancel"; onTriggered: deleteDialog.close() }
        ]
    }
}
