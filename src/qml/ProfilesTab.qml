// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: tab
    spacing: Kirigami.Units.largeSpacing
    property bool wide: false
    readonly property var profiles: mouse.state.profiles ?? []
    readonly property int free: mouse.state.free ?? 0
    signal aboutToSwitch()

    function openCreate() { nameDialog.slot = 0; nameField.text = ""; nameDialog.open() }
    function pair(p, i) { const a = p.clicks[0][i], b = p.clicks[1][i]; return a === b ? a : a + "/" + b }

    Kirigami.Heading { visible: tab.wide; text: qsTr("Profiles"); level: 2; Layout.topMargin: Kirigami.Units.largeSpacing }
    QQC2.Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap; opacity: 0.8
        text: qsTr("Profiles are stored in the mouse and work on any computer. Each has its own DPI and button settings.")
    }

    Repeater {
        model: tab.profiles
        Kirigami.AbstractCard {
            id: card
            required property var modelData
            Layout.fillWidth: true
            Layout.fillHeight: tab.wide         // both columns end at the same line
            highlighted: modelData.active
            contentItem: RowLayout {
                spacing: Kirigami.Units.largeSpacing
                Kirigami.Icon {
                    source: card.modelData.active ? "checkmark" : "input-mouse"
                    color: card.modelData.active ? Kirigami.Theme.highlightColor : Kirigami.Theme.textColor
                    isMask: true
                    Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
                    Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0
                    Kirigami.Heading { text: card.modelData.name; textFormat: Text.PlainText; level: 3; elide: Text.ElideRight; Layout.fillWidth: true }
                    QQC2.Label {
                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                        font: Kirigami.Theme.smallFont; opacity: 0.7
                        text: qsTr("%1 DPI · actuation %2 · rapid trigger %3 · haptics %4").arg(card.modelData.dpi)
                            .arg(tab.pair(card.modelData, 0)).arg(tab.pair(card.modelData, 1)).arg(tab.pair(card.modelData, 2))
                    }
                }
                QQC2.Label { visible: card.modelData.active; text: qsTr("Active"); color: Kirigami.Theme.highlightColor }
                QQC2.Button {
                    visible: !card.modelData.active
                    text: qsTr("Turn on")
                    onClicked: { tab.aboutToSwitch(); mouse.select(card.modelData.slot) }
                }
                QQC2.ToolButton {
                    icon.name: "edit-rename"; display: QQC2.AbstractButton.IconOnly; text: qsTr("Rename")
                    QQC2.ToolTip.text: text; QQC2.ToolTip.visible: hovered
                    onClicked: { nameDialog.slot = card.modelData.slot; nameField.text = card.modelData.name; nameDialog.open() }
                }
                QQC2.ToolButton {
                    icon.name: "edit-delete"; display: QQC2.AbstractButton.IconOnly; text: qsTr("Delete")
                    enabled: tab.profiles.length > 1
                    QQC2.ToolTip.text: text; QQC2.ToolTip.visible: hovered
                    onClicked: { deleteDialog.slot = card.modelData.slot; deleteDialog.name = card.modelData.name; deleteDialog.open() }
                }
            }
        }
    }

    // a big window has room for the whole memory of the mouse
    Repeater {
        model: tab.wide ? tab.free : 0
        Kirigami.AbstractCard {
            id: empty
            required property int index
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentItem: RowLayout {
                spacing: Kirigami.Units.largeSpacing
                QQC2.Label { text: qsTr("Empty slot"); opacity: 0.5; Layout.fillWidth: true; Layout.minimumHeight: Kirigami.Units.gridUnit * 1.8; verticalAlignment: Text.AlignVCenter }
                QQC2.Button {
                    visible: empty.index === 0
                    text: qsTr("Create profile"); icon.name: "list-add"
                    onClicked: tab.openCreate()
                }
            }
        }
    }

    RowLayout {
        visible: !tab.wide
        Layout.fillWidth: true
        QQC2.Label { text: qsTr("%1 of 5 used").arg(tab.profiles.length); opacity: 0.7; Layout.fillWidth: true }
        QQC2.Button {
            text: qsTr("Create profile"); icon.name: "list-add"
            enabled: tab.free > 0
            onClicked: tab.openCreate()
        }
    }

    Kirigami.Dialog {
        id: nameDialog
        property int slot: 0                    // 0 means a new profile
        readonly property bool valid: nameField.text.trim() !== ""
        title: slot ? qsTr("Rename profile") : qsTr("New profile")
        padding: Kirigami.Units.largeSpacing
        preferredWidth: Kirigami.Units.gridUnit * 18
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action {
                text: nameDialog.slot ? qsTr("Save") : qsTr("Create"); icon.name: "dialog-ok"
                enabled: nameDialog.valid
                onTriggered: nameDialog.submit()
            },
            Kirigami.Action { text: qsTr("Cancel"); icon.name: "dialog-cancel"; onTriggered: nameDialog.close() }
        ]
        function submit() {
            if (!valid) return
            tab.aboutToSwitch()
            if (slot) mouse.rename(slot, nameField.text)
            else mouse.create(nameField.text)
            close()
        }
        onOpened: { nameField.forceActiveFocus(); nameField.selectAll() }
        ColumnLayout {
            QQC2.TextField {
                id: nameField
                Layout.fillWidth: true
                maximumLength: 24
                placeholderText: qsTr("For example, osu! or Work")
                Accessible.name: qsTr("Profile name")
                onAccepted: nameDialog.submit()
            }
            QQC2.Label {
                visible: nameDialog.slot === 0
                Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
                text: qsTr("Copies the current settings and turns on at once. Then change it in the Mouse tab.")
            }
        }
    }

    Kirigami.PromptDialog {
        id: deleteDialog
        property int slot: 0
        property string name
        title: qsTr("Delete the profile?")
        subtitle: qsTr("“%1” will be removed from the mouse with its settings.").arg(name)
        standardButtons: Kirigami.Dialog.NoButton
        customFooterActions: [
            Kirigami.Action {
                text: qsTr("Delete"); icon.name: "edit-delete"
                onTriggered: { tab.aboutToSwitch(); mouse.remove(deleteDialog.slot); deleteDialog.close() }
            },
            Kirigami.Action { text: qsTr("Cancel"); icon.name: "dialog-cancel"; onTriggered: deleteDialog.close() }
        ]
    }
}
