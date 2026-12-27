// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import org.kde.layershell as LayerShell

// Drawn over everything, also over games in full screen; clicks go through it
Window {
    id: root
    readonly property bool live: microphone.live
    readonly property string corner: microphone.corner
    readonly property bool atTop: corner.startsWith("top")
    readonly property bool atLeft: corner.endsWith("left")
    width: 32; height: 32
    visible: microphone.shown
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus

    LayerShell.Window.scope: "uohub-mic"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
    LayerShell.Window.activateOnShow: false
    LayerShell.Window.anchors: (atTop ? LayerShell.Window.AnchorTop : LayerShell.Window.AnchorBottom)
                             | (atLeft ? LayerShell.Window.AnchorLeft : LayerShell.Window.AnchorRight)
    LayerShell.Window.margins { left: 8; right: 8; top: 8; bottom: 8 }

    onLiveChanged: attention.restart()
    onCornerChanged: attention.restart()        // the icon moves only together with a new frame
    onVisibleChanged: if (visible) attention.restart()

    Rectangle {
        id: badge
        anchors.centerIn: parent
        width: 28; height: 28; radius: 8
        color: root.live ? "#c0101420" : "#c0501420"
        opacity: calm
        // quiet all the time, brighter for a moment after a change
        readonly property real calm: root.live ? 0.4 : 0.75
        Image {
            anchors.centerIn: parent
            width: 18; height: 18
            sourceSize: Qt.size(36, 36)
            source: root.live ? "mic-on.svg" : "mic-off.svg"
        }
        SequentialAnimation {
            id: attention
            ParallelAnimation {
                NumberAnimation { target: badge; property: "opacity"; to: 1; duration: 120 }
                NumberAnimation { target: badge; property: "scale"; from: 0.8; to: 1.1; duration: 160; easing.type: Easing.OutQuad }
            }
            NumberAnimation { target: badge; property: "scale"; to: 1; duration: 120 }
            PauseAnimation { duration: 900 }
            NumberAnimation { target: badge; property: "opacity"; to: badge.calm; duration: 400 }
        }
    }
}
