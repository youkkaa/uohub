// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// Shows everything that is in the report; the app itself sends nothing
Kirigami.Dialog {
    id: dialog
    title: qsTr("Report or idea")
    padding: Kirigami.Units.largeSpacing
    preferredWidth: Kirigami.Units.gridUnit * 34
    standardButtons: Kirigami.Dialog.NoButton
    onOpened: report.collect()

    readonly property var pages: ["device", "bug", "idea"]
    customFooterActions: [
        Kirigami.Action {
            text: qsTr("Copy and open GitHub"); icon.name: "edit-copy"
            enabled: !report.busy && report.text !== ""
            onTriggered: { report.copy(); report.open(dialog.pages[kind.currentIndex]); done.text = qsTr("The report is copied. Paste it into the Report field on the page.") }
        },
        Kirigami.Action {
            text: qsTr("Save to a file"); icon.name: "document-save"
            enabled: !report.busy && report.text !== ""
            onTriggered: {
                const path = report.save()
                done.text = path ? qsTr("Saved: %1. You can send this file to the author.").arg(path) : qsTr("Could not save the file.")
            }
        },
        Kirigami.Action { text: qsTr("Close"); icon.name: "dialog-close"; onTriggered: dialog.close() }
    ]
    onClosed: done.text = ""

    ColumnLayout {
        spacing: Kirigami.Units.largeSpacing
        QQC2.Label {
            Layout.fillWidth: true; wrapMode: Text.WordWrap
            text: qsTr("Reports help to add new devices and fix mistakes. Nothing is sent by itself: read the text below, then decide.")
        }
        RowLayout {
            Layout.fillWidth: true
            QQC2.Label { text: qsTr("What is it about?") }
            QQC2.ComboBox {
                id: kind
                Layout.fillWidth: true
                wheelEnabled: false
                Accessible.name: qsTr("What is it about?")
                model: [qsTr("My Logitech device is not supported"), qsTr("Something works wrong"), qsTr("Idea or impression")]
            }
        }
        QQC2.ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: Kirigami.Units.gridUnit * 13
            QQC2.TextArea {
                objectName: "reportText"
                readOnly: true
                wrapMode: TextEdit.WrapAnywhere
                textFormat: TextEdit.PlainText
                font: Kirigami.Theme.smallFont
                text: report.busy ? qsTr("Reading the devices…") : report.text
                Accessible.name: qsTr("Report")
            }
        }
        Kirigami.InlineMessage {
            Layout.fillWidth: true
            visible: !report.busy && report.closed !== "" && report.canAsk
            type: Kirigami.MessageType.Information
            text: qsTr("Linux does not let programs talk to: %1. With your password UOhub will read the list of its functions once. Nothing in the device or the system is changed.").arg(report.closed)
            actions: Kirigami.Action { text: qsTr("Read with the password"); icon.name: "dialog-password"; onTriggered: report.askPassword() }
        }
        QQC2.Label {
            Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7; font: Kirigami.Theme.smallFont
            text: qsTr("There are no serial numbers or passwords in it. If a wireless device is asleep, move it and open this window again.")
        }
        QQC2.Label { id: done; objectName: "reportDone"; visible: text !== ""; Layout.fillWidth: true; wrapMode: Text.WrapAtWordBoundaryOrAnywhere; textFormat: Text.PlainText; color: Kirigami.Theme.positiveTextColor }
    }
}
