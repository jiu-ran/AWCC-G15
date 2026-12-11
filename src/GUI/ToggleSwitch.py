from typing import Optional
from PySide6 import QtCore, QtGui, QtWidgets


class ToggleSwitch(QtWidgets.QCheckBox):
    """High-contrast AWCC pill toggle switch with clear ON/OFF state distinction."""

    TRACK_W = 44
    TRACK_H = 22
    KNOB_MARGIN = 3
    SPACING = 8

    def __init__(self, text: str = "", parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self._knob_pos: float = 1.0 if self.isChecked() else 0.0
        self._hovered: bool = False

        self._anim = QtCore.QVariantAnimation(self)
        self._anim.setDuration(120)
        self._anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)

        self.toggled.connect(self._on_toggled)

    def _on_anim_value(self, value: object) -> None:
        self._knob_pos = float(value)  # type: ignore[arg-type]
        self.update()

    def _on_toggled(self, checked: bool) -> None:
        target = 1.0 if checked else 0.0
        app = QtWidgets.QApplication.instance()
        is_offscreen = app is not None and app.platformName() == "offscreen"
        self._anim.stop()
        if not self.isVisible() or is_offscreen:
            self._knob_pos = target
            self.update()
            return
        self._anim.setStartValue(self._knob_pos)
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event: QtGui.QEnterEvent) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QtCore.QEvent) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def sizeHint(self) -> QtCore.QSize:
        fm = self.fontMetrics()
        h = max(self.TRACK_H, fm.height()) + 6
        text = self.text()
        if text:
            w = self.TRACK_W + self.SPACING + fm.horizontalAdvance(text) + 8
        else:
            w = self.TRACK_W + 6
        return QtCore.QSize(w, h)

    def minimumSizeHint(self) -> QtCore.QSize:
        return self.sizeHint()

    def hitButton(self, pos: QtCore.QPoint) -> bool:
        return self.rect().contains(pos)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        enabled = self.isEnabled()
        checked = self.isChecked()

        left_pad = 2.0
        track_y = (self.height() - self.TRACK_H) / 2.0
        track_rect = QtCore.QRectF(left_pad, track_y, float(self.TRACK_W), float(self.TRACK_H))
        radius = self.TRACK_H / 2.0
        cy = track_rect.center().y()

        # Soft cyan glow halo in ON state
        if enabled and checked:
            halo_rect = track_rect.adjusted(-1.5, -1.5, 1.5, 1.5)
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor(0, 184, 245, 50))
            painter.drawRoundedRect(halo_rect, radius + 1.5, radius + 1.5)

        if not enabled:
            painter.setPen(QtGui.QPen(QtGui.QColor("#263040"), 1.3))
            painter.setBrush(QtGui.QColor("#141C28"))
        elif checked:
            painter.setPen(QtGui.QPen(QtGui.QColor("#6EE0FF"), 1.3))
            painter.setBrush(QtGui.QColor("#00B8F5"))
        else:
            border_c = "#00B8F5" if self._hovered else "#4E627E"
            painter.setPen(QtGui.QPen(QtGui.QColor(border_c), 1.3))
            painter.setBrush(QtGui.QColor("#16202F"))

        painter.drawRoundedRect(track_rect, radius, radius)

        # Inner state cue ('|' on left when ON, 'o' on right when OFF)
        if enabled and checked:
            lx = left_pad + 9.0
            painter.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF"), 1.5, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
            painter.drawLine(QtCore.QPointF(lx, cy - 3.5), QtCore.QPointF(lx, cy + 3.5))
        elif enabled:
            rx = left_pad + self.TRACK_W - 9.0
            painter.setPen(QtGui.QPen(QtGui.QColor("#64768E"), 1.2))
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawEllipse(QtCore.QPointF(rx, cy), 3.0, 3.0)

        knob_d = float(self.TRACK_H - 2 * self.KNOB_MARGIN)
        knob_x = left_pad + self.KNOB_MARGIN + self._knob_pos * (self.TRACK_W - self.TRACK_H)
        knob_y = track_y + self.KNOB_MARGIN
        knob_rect = QtCore.QRectF(knob_x, knob_y, knob_d, knob_d)

        if not enabled:
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor("#526277"))
        elif checked:
            painter.setPen(QtGui.QPen(QtGui.QColor(8, 24, 38, 90), 1.0))
            painter.setBrush(QtGui.QColor("#FFFFFF"))
        else:
            knob_c = "#B0C2D6" if self._hovered else "#94A6BC"
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor(knob_c))
        painter.drawEllipse(knob_rect)

        text = self.text()
        if text:
            painter.setFont(self.font())
            if not enabled:
                text_c = "#64748B"
            elif checked:
                text_c = "#F1F5F9"
            else:
                text_c = "#94A3B8"
            painter.setPen(QtGui.QPen(QtGui.QColor(text_c)))
            text_x = left_pad + float(self.TRACK_W + self.SPACING)
            text_rect = QtCore.QRectF(text_x, 0.0, max(0.0, self.width() - text_x), float(self.height()))
            painter.drawText(text_rect, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)

        painter.end()
