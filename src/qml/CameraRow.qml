// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// One camera setting: name, slider, value. Hidden when the camera does not have it
RowLayout {
    id: row
    required property var tab
    required property string key
    property string label
    property bool even: true                    // false: finer steps for small values, for exposure
    property var show: v => Math.round((v - info.min) / (info.max - info.min) * 100) + "%"
    property int limit: 0                       // a lower maximum than the camera reports, 0 for none
    readonly property var info: {
        const i = tab.controls[key] ?? { min: 0, max: 1, step: 1, value: 0 }
        return limit ? { min: i.min, max: Math.min(i.max, limit), step: i.step, value: i.value } : i
    }
    readonly property int value: Math.min(tab.value(key), info.max)
    readonly property bool pressed: slider.pressed

    visible: tab.controls[key] !== undefined
    spacing: Kirigami.Units.largeSpacing

    QQC2.Label { text: row.label; Layout.preferredWidth: Kirigami.Units.gridUnit * 7; elide: Text.ElideRight }
    SafeSlider {
        id: slider
        objectName: "camera-" + row.key
        Layout.fillWidth: true
        readonly property bool log: !row.even && row.info.min > 0
        from: log ? Math.log(row.info.min) : row.info.min
        to: log ? Math.log(row.info.max) : row.info.max
        // not a binding: the slider would cut the value to its old limits while the new ones are being set
        readonly property real target: log ? Math.log(Math.max(1, row.value)) : row.value
        function place() { if (!pressed) value = target }
        onTargetChanged: place()
        onFromChanged: place()
        onToChanged: place()
        Component.onCompleted: place()
        Accessible.name: row.label
        onMoved: {
            const i = row.info, raw = log ? Math.exp(value) : value
            row.tab.edit(row.key, Math.max(i.min, Math.min(i.max, i.min + Math.round((raw - i.min) / i.step) * i.step)))
        }
        onPressedChanged: { row.tab.pressed = pressed; place() }
    }
    QQC2.Label {
        text: row.show(row.value); font.bold: true; horizontalAlignment: Text.AlignRight
        Layout.preferredWidth: Kirigami.Units.gridUnit * 3
    }
}
