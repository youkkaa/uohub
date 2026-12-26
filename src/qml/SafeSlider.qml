// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami

// A slider that ignores the wheel, so scrolling the page never changes a setting
QQC2.Slider {
    id: slider
    MouseArea {
        anchors.fill: parent
        z: 100
        acceptedButtons: Qt.NoButton
        onWheel: wheel => {
            const f = slider.QQC2.ApplicationWindow.window?.pageStack?.currentItem?.flickable
            if (!f) return
            const step = wheel.pixelDelta.y || wheel.angleDelta.y / 120 * Kirigami.Units.gridUnit * 3
            const top = f.originY - f.topMargin
            const bottom = Math.max(top, f.originY + f.contentHeight + f.bottomMargin - f.height)
            f.contentY = Math.max(top, Math.min(bottom, f.contentY - step))
        }
    }
}
