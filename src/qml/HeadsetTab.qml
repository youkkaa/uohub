// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: tab
    spacing: Kirigami.Units.largeSpacing
    property bool wide: false                   // presets on the right of the sliders, not below
    property var gains: [0, 0, 0, 0, 0]
    readonly property var freqs: headset.state.freqs ?? [80, 240, 750, 2200, 6600]
    readonly property bool dragging: [...Array(bands.count).keys()].some(i => bands.itemAt(i)?.pressed ?? false)

    readonly property bool equalizer: !headset.ready || headset.state.gains !== undefined
    property int sidetone: 0

    function setGains(g) { gains = g; timer.restart() }
    function flush() {
        if (timer.running) { timer.stop(); headset.setGains(gains) }
        if (voiceTimer.running) { voiceTimer.stop(); headset.setOption("sidetone", sidetone) }
    }
    function same(a, b) { return a.length === b.length && a.every((x, i) => x === b[i]) }

    Connections {
        target: headset
        function onChanged() {
            if (!headset.ready || headset.busy) return
            if (headset.state.gains && !tab.dragging && !timer.running) tab.gains = [...headset.state.gains]
            if (headset.state.sidetone !== undefined && !voice.pressed && !voiceTimer.running) tab.sidetone = headset.state.sidetone
        }
    }
    Timer { id: timer; interval: 250; onTriggered: tab.dragging ? restart() : headset.setGains(tab.gains) }
    Timer { id: voiceTimer; interval: 250; onTriggered: voice.pressed ? restart() : headset.setOption("sidetone", tab.sidetone) }

    Kirigami.AbstractCard {
        visible: tab.equalizer
        Layout.fillWidth: true
        contentItem: ColumnLayout {
            spacing: Kirigami.Units.largeSpacing
            RowLayout {
                Kirigami.Heading { text: qsTr("Equalizer"); level: 2; Layout.fillWidth: true }
                QQC2.Button {
                    text: qsTr("Reset"); icon.name: "edit-undo"
                    enabled: tab.gains.some(g => g !== 0)
                    onClicked: tab.setGains(tab.gains.map(() => 0))
                }
            }
            GridLayout {
            Layout.fillWidth: true
            columns: tab.wide ? 2 : 1
            columnSpacing: Kirigami.Units.gridUnit * 2
            rowSpacing: Kirigami.Units.largeSpacing
            RowLayout {
                Layout.fillWidth: true
                Repeater {
                    id: bands
                    model: tab.freqs.length
                    ColumnLayout {
                        id: band
                        required property int index
                        readonly property alias pressed: slider.pressed
                        readonly property int gain: tab.gains[index] ?? 0
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        QQC2.Label {
                            text: (band.gain > 0 ? "+" : band.gain < 0 ? "−" : "") + Math.abs(band.gain)
                            font.bold: true; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter
                            color: band.gain === 0 ? Kirigami.Theme.textColor : Kirigami.Theme.highlightColor
                        }
                        SafeSlider {
                            id: slider
                            orientation: Qt.Vertical
                            Layout.alignment: Qt.AlignHCenter
                            Layout.preferredHeight: Kirigami.Units.gridUnit * (tab.wide ? 18 : 12)
                            from: headset.state.min ?? -12; to: headset.state.max ?? 12
                            stepSize: 1; snapMode: QQC2.Slider.SnapAlways
                            value: band.gain
                            Accessible.name: qsTr("%1 Hz").arg(tab.freqs[band.index])
                            onMoved: {
                                const g = [...tab.gains]
                                g[band.index] = Math.round(value)
                                tab.setGains(g)
                                value = Qt.binding(() => band.gain)
                            }
                        }
                        QQC2.Label {
                            readonly property int f: tab.freqs[band.index]
                            text: f >= 1000 ? qsTr("%1 kHz").arg((f / 1000).toLocaleString(Qt.locale(), "f", 1)) : qsTr("%1 Hz").arg(f)
                            Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; opacity: 0.8
                        }
                    }
                }
            }
            ColumnLayout {
            Layout.fillWidth: !tab.wide
            Layout.preferredWidth: tab.wide ? Kirigami.Units.gridUnit * 16 : -1
            Layout.alignment: Qt.AlignTop
            spacing: Kirigami.Units.largeSpacing
            QQC2.Label { text: qsTr("Presets"); opacity: 0.7 }
            GridLayout {
                Layout.fillWidth: true
                columns: tab.wide ? 1 : 3
                rowSpacing: tab.wide ? Kirigami.Units.largeSpacing : Kirigami.Units.smallSpacing
                Repeater {
                    model: [
                        { name: qsTr("Flat"), g: [0, 0, 0, 0, 0] },
                        { name: qsTr("More bass"), g: [4, 2, 0, 0, 0] },
                        { name: qsTr("Voice"), g: [-1, 2, 1, 3, 3] },
                        { name: qsTr("Shooter"), g: [-1, -1, 4, 3, 2] },
                        { name: "MOBA", g: [0, 1, 1, 2, 4] }
                    ]
                    QQC2.Button {
                        required property var modelData
                        text: modelData.name
                        Layout.fillWidth: true
                        Layout.preferredWidth: 1
                        Layout.preferredHeight: tab.wide ? Kirigami.Units.gridUnit * 3.3 : implicitHeight
                        down: tab.same(tab.gains, modelData.g) ? true : undefined
                        onClicked: tab.setGains([...modelData.g])
                    }
                }
            }
            }
            }
        }
    }
    QQC2.Label {
        Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
        visible: tab.equalizer
        text: qsTr("The equalizer runs inside the headset, so it works in every program.")
    }

    GridLayout {
        Layout.fillWidth: true
        columns: tab.wide ? 2 : 1
        columnSpacing: Kirigami.Units.largeSpacing
        rowSpacing: Kirigami.Units.largeSpacing

        Kirigami.AbstractCard {
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.preferredWidth: 2
            visible: headset.state.sidetone !== undefined
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.largeSpacing
                Kirigami.Heading { text: qsTr("Microphone"); level: 2 }
                QQC2.Label { text: qsTr("Your own voice in the headset"); font.bold: true }
                QQC2.Label {
                    Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
                    text: qsTr("Sidetone: how loudly you hear yourself, 0 is off. If you hear nothing, make it louder, check that the microphone is on, and start a program that uses it.")
                }
                LevelRow {
                    id: voice
                    Layout.fillWidth: true
                    name: qsTr("Your own voice in the headset")
                    from: 0; to: 100
                    value: tab.sidetone
                    onEdited: v => { tab.sidetone = v; voiceTimer.restart() }
                }
                Kirigami.Separator { Layout.fillWidth: true; visible: noise.visible }
                QQC2.Switch {
                    id: noise
                    visible: headset.state.noise !== undefined
                    text: qsTr("Noise reduction")
                    checked: headset.state.noise === 1
                    onToggled: {
                        headset.setOption("noise", checked ? 1 : 0)
                        checked = Qt.binding(() => headset.state.noise === 1)
                    }
                }
                // only for the headset whose mute button was checked to give exact silence
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.largeSpacing
                    visible: micIcon.available && headset.model === "PRO X 2 LIGHTSPEED"
                    Kirigami.Separator { Layout.fillWidth: true }
                    QQC2.Switch {
                        text: qsTr("Always show the microphone state on the screen")
                        checked: micIcon.shown
                        onToggled: {
                            micIcon.show(checked)
                            checked = Qt.binding(() => micIcon.shown)
                        }
                    }
                    QQC2.Label {
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
                        text: qsTr("A small icon in a corner, over all windows. Crossed out: the microphone is off, by the button on the headset or in the system. It appears while a program uses the microphone.")
                    }
                    RowLayout {
                        visible: micIcon.shown
                        QQC2.Label { text: qsTr("Corner") }
                        QQC2.ComboBox {
                            readonly property var corners: ["top-left", "top-right", "bottom-left", "bottom-right"]
                            Layout.fillWidth: true
                            wheelEnabled: false
                            Accessible.name: qsTr("Corner")
                            model: [qsTr("Top left"), qsTr("Top right"), qsTr("Bottom left"), qsTr("Bottom right")]
                            currentIndex: corners.indexOf(micIcon.corner)
                            onActivated: i => {
                                micIcon.setCorner(corners[i])
                                currentIndex = Qt.binding(() => corners.indexOf(micIcon.corner))
                            }
                        }
                    }
                    QQC2.CheckBox {
                        visible: micIcon.shown
                        Layout.fillWidth: true
                        text: qsTr("Also when no program uses the microphone")
                        checked: micIcon.always
                        onToggled: {
                            micIcon.setAlways(checked)
                            checked = Qt.binding(() => micIcon.always)
                        }
                    }
                    QQC2.Label {
                        visible: micIcon.shown && micIcon.always
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
                        text: qsTr("The microphone stays switched on for this, so the headset battery may run down faster and the headset may not turn itself off.")
                    }
                    QQC2.Label {
                        visible: micIcon.error !== ""
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; color: Kirigami.Theme.negativeTextColor
                        text: micIcon.error
                    }
                }
                ColumnLayout {
                    id: users
                    readonly property bool known: micIcon.listed && headset.model === "PRO X 2 LIGHTSPEED"
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.largeSpacing
                    visible: known
                    onKnownChanged: if (known) micIcon.watch()
                    Component.onCompleted: if (known) micIcon.watch()
                    Kirigami.Separator { Layout.fillWidth: true }
                    QQC2.Label { text: qsTr("Programs that use this microphone"); font.bold: true }
                    QQC2.Label {
                        visible: micIcon.programs.length === 0
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
                        text: qsTr("No program uses it now.")
                    }
                    Repeater {
                        model: micIcon.programs
                        RowLayout {
                            id: user
                            required property var modelData
                            Layout.fillWidth: true
                            Kirigami.Icon {
                                source: user.modelData.icon; fallback: "audio-input-microphone"
                                Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
                                Layout.preferredHeight: Kirigami.Units.iconSizes.smallMedium
                            }
                            QQC2.Label { text: user.modelData.name; textFormat: Text.PlainText; elide: Text.ElideRight; Layout.fillWidth: true }
                            QQC2.Button {
                                text: qsTr("Disconnect"); icon.name: "network-disconnect"
                                Accessible.name: qsTr("Disconnect %1 from the microphone").arg(user.modelData.name)
                                onClicked: micIcon.disconnectProgram(user.modelData.name)
                            }
                        }
                    }
                    QQC2.Label {
                        visible: micIcon.programs.length > 0
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
                        text: qsTr("A disconnected program keeps running, but no longer hears this microphone until you choose it there again.")
                    }
                    QQC2.Label {
                        visible: micIcon.shown
                        Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
                        text: qsTr("Vesktop may forget to close the previous microphone when you choose another one. While the icon is on, UOhub closes it.")
                    }
                }
            }
        }
        Kirigami.AbstractCard {
            Layout.fillWidth: true; Layout.fillHeight: true
            Layout.preferredWidth: 1
            visible: headset.state.off !== undefined
            contentItem: ColumnLayout {
                spacing: Kirigami.Units.largeSpacing
                Kirigami.Heading { text: qsTr("Power"); level: 2 }
                QQC2.Label {
                    Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
                    text: qsTr("Turn the headset off when it is not used")
                }
                QQC2.ComboBox {
                    id: off
                    wheelEnabled: false          // scrolling the page must not change it
                    readonly property int current: headset.state.off ?? 0
                    readonly property var minutes: [...new Set([1, 2, 5, 10, 15, 30, 60, ...(current ? [current] : [])])].sort((a, b) => a - b).concat(0)
                    Layout.fillWidth: true
                    Accessible.name: qsTr("Turn the headset off when it is not used")
                    model: minutes.map(m => m ? qsTr("after %1 min").arg(m) : qsTr("never"))
                    currentIndex: minutes.indexOf(current)
                    onActivated: i => {
                        headset.setOption("off", minutes[i])
                        currentIndex = Qt.binding(() => minutes.indexOf(current))
                    }
                }
                Item { Layout.fillHeight: true }
            }
        }
    }
    QQC2.Label {
        Layout.fillWidth: true; wrapMode: Text.WordWrap; opacity: 0.7
        visible: !tab.equalizer
        text: qsTr("There is no equalizer here: this headset keeps its settings, but the sound does not change.")
    }
}
