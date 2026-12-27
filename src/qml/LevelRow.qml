// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// A slider with whole levels and the number on the right
RowLayout {
    id: row
    property string label
    property string name
    property alias from: slider.from
    property alias to: slider.to
    property int value
    readonly property bool pressed: slider.pressed
    signal edited(int value)
    signal released()

    spacing: Kirigami.Units.largeSpacing
    onValueChanged: slider.value = value
    Component.onCompleted: slider.value = value

    QQC2.Label { text: row.label; visible: text !== ""; Layout.preferredWidth: Kirigami.Units.gridUnit * 4 }
    SafeSlider {
        id: slider
        Layout.fillWidth: true
        stepSize: 1; snapMode: QQC2.Slider.SnapAlways
        Accessible.name: row.name + " " + row.label
        onMoved: row.edited(Math.round(value))
        onPressedChanged: if (!pressed) row.released()
    }
    QQC2.Label {
        text: row.value; font.bold: true; horizontalAlignment: Text.AlignRight
        Layout.preferredWidth: Kirigami.Units.gridUnit * (row.to > 99 ? 2 : 1.2)
    }
}
