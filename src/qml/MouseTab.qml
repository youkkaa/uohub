// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: tab
    spacing: Kirigami.Units.largeSpacing

    property bool wide: false                   // the profiles are shown next to it
    property int dpi: 0
    // [actuation L, R, rapid trigger L, R, haptics L, R]
    property var clicks: [1, 1, 1, 1, 0, 0]
    property bool separate: false
    property int shownProfile: 0

    function sync() {
        const s = mouse.state
        dpi = s.dpi
        const l = s.clicks[0], r = s.clicks[1]
        clicks = [l[0], r[0], l[1], r[1], l[2], r[2]]
        const differ = l[0] !== r[0] || l[1] !== r[1] || l[2] !== r[2]
        if (differ) separate = true
        else if (shownProfile !== s.active) separate = false
        shownProfile = s.active
    }
    function setDpi(v) { dpi = mouse.snap(v); dpiTimer.restart() }
    function setClick(kind, side, v) {
        const c = clicks.slice()
        c[kind * 2 + side] = v
        if (!separate) c[kind * 2 + 1] = v
        clicks = c
        clickTimer.restart()
    }
    // write now, without waiting for the timer
    function flush() {
        if (dpiTimer.running) { dpiTimer.stop(); mouse.setDpi(dpi) }
        if (clickTimer.running) { clickTimer.stop(); mouse.setClicks(clicks) }
    }
    readonly property bool dragging: dpiSlider.pressed || kinds.count > 0 && [0, 1, 2].some(i => kinds.itemAt(i)?.pressed ?? false)

    Connections {
        target: mouse
        function onChanged() {
            if (mouse.ready && !mouse.busy && !tab.dragging && !dpiTimer.running && !clickTimer.running) tab.sync()
        }
    }
    // write once the slider is released and the value has settled
    Timer { id: dpiTimer; interval: 400; onTriggered: dpiSlider.pressed ? restart() : mouse.setDpi(tab.dpi) }
    Timer { id: clickTimer; interval: 400; onTriggered: tab.dragging ? restart() : mouse.setClicks(tab.clicks) }

    QQC2.Label {
        readonly property var current: (mouse.state.profiles ?? []).find(p => p.active)
        visible: current !== undefined && !tab.wide
        Layout.fillWidth: true
        elide: Text.ElideRight; textFormat: Text.PlainText; opacity: 0.8
        text: qsTr("Active profile: %1").arg(current?.name ?? "")
    }

    Kirigami.AbstractCard {
        Layout.fillWidth: true
        contentItem: ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            RowLayout {
                Kirigami.Heading { text: qsTr("Sensitivity"); level: 2; Layout.fillWidth: true }
                QQC2.SpinBox {
                    from: 100; to: 10000; stepSize: 100; editable: true; wheelEnabled: false
                    value: tab.dpi
                    Accessible.name: "DPI"
                    textFromValue: v => String(v)
                    valueFromText: t => parseInt(t) || tab.dpi
                    onValueModified: { tab.setDpi(value); value = Qt.binding(() => tab.dpi) }
                }
            }
            RowLayout {
                Layout.alignment: Qt.AlignHCenter
                spacing: Kirigami.Units.smallSpacing
                QQC2.Label {
                    text: tab.dpi
                    font.pointSize: Kirigami.Theme.defaultFont.pointSize * 3
                    font.weight: Font.DemiBold
                    color: Kirigami.Theme.highlightColor
                }
                QQC2.Label { text: "DPI"; opacity: 0.7 }
            }
            SafeSlider {
                id: dpiSlider
                Layout.fillWidth: true
                from: 400; to: 6000; stepSize: 20
                value: tab.dpi
                Accessible.name: qsTr("Sensitivity, DPI")
                onMoved: { tab.setDpi(value); value = Qt.binding(() => tab.dpi) }
            }
            RowLayout {
                QQC2.Label { text: "400"; opacity: 0.6; Layout.fillWidth: true }
                QQC2.Label { text: "6000"; opacity: 0.6 }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing
                Repeater {
                    model: [800, 1600, 2600, 3000, 3200]
                    QQC2.Button {
                        required property int modelData
                        text: modelData
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        down: tab.dpi === modelData ? true : undefined
                        onClicked: tab.setDpi(modelData)
                    }
                }
            }
        }
    }

    Kirigami.AbstractCard {
        Layout.fillWidth: true
        contentItem: ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            RowLayout {
                Kirigami.Heading { text: qsTr("Buttons"); level: 2; Layout.fillWidth: true }
                QQC2.Switch {
                    text: qsTr("Left and right separately")
                    checked: tab.separate
                    onToggled: {
                        tab.separate = checked
                        if (!checked) {
                            const c = tab.clicks
                            tab.clicks = [c[0], c[0], c[2], c[2], c[4], c[4]]
                            clickTimer.restart()
                        }
                    }
                }
            }
            Repeater {
                id: kinds
                model: [
                    { title: qsTr("Actuation point"), hint: qsTr("1 is the lightest touch, 10 is almost a full press"), from: 1, to: 10 },
                    { title: qsTr("Rapid trigger"), hint: qsTr("How soon a button is ready for the next click"), from: 1, to: 5 },
                    { title: qsTr("Click haptics"), hint: qsTr("Strength of the click, 0 turns it off"), from: 0, to: 5 }
                ]
                ColumnLayout {
                    id: kind
                    required property int index
                    required property var modelData
                    readonly property bool pressed: left.pressed || right.pressed
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.smallSpacing
                    Kirigami.Separator { Layout.fillWidth: true; visible: kind.index > 0; Layout.bottomMargin: Kirigami.Units.smallSpacing }
                    QQC2.Label { text: kind.modelData.title; font.bold: true }
                    QQC2.Label {
                        text: kind.modelData.hint; opacity: 0.7; wrapMode: Text.WordWrap
                        Layout.fillWidth: true; font: Kirigami.Theme.smallFont
                    }
                    LevelRow {
                        id: left
                        Layout.fillWidth: true
                        name: kind.modelData.title
                        label: tab.separate ? qsTr("Left") : ""
                        from: kind.modelData.from; to: kind.modelData.to
                        value: tab.clicks[kind.index * 2]
                        onEdited: v => tab.setClick(kind.index, 0, v)
                    }
                    LevelRow {
                        id: right
                        Layout.fillWidth: true
                        visible: tab.separate
                        name: kind.modelData.title
                        label: qsTr("Right")
                        from: kind.modelData.from; to: kind.modelData.to
                        value: tab.clicks[kind.index * 2 + 1]
                        onEdited: v => tab.setClick(kind.index, 1, v)
                    }
                }
            }
        }
    }
}
