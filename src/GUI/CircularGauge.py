from typing import Optional, Tuple
from PySide6 import QtCore, QtGui, QtWidgets


class CircularGauge(QtWidgets.QWidget):
    """AWCC 6.x style 270-degree open-bottom circular ring dial with subtle outer glow."""

    def __init__(
        self,
        parent: Optional[QtWidgets.QWidget] = None,
        min_val: int = 0,
        max_val: int = 100,
        unit: str = "%",
        caption: str = "",
        accent_color: str = "#00D8FF",
        color_limits: Optional[Tuple[int, int]] = None,
    ) -> None:
        super().__init__(parent)
        self._min_val = min_val
        self._max_val = max(min_val + 1, max_val)
        self._value = min_val
        self._unit = unit
        self._caption = caption
        self._accent_color = accent_color
        self._color_limits = color_limits
        self._sub_text = ""
        self.setFixedSize(146, 146)

    def value(self) -> int:
        return self._value

    def setValue(self, val: int) -> None:
        clamped = max(self._min_val, min(self._max_val, int(val)))
        if self._value != clamped:
            self._value = clamped
            self.update()

    def setSubText(self, text: str) -> None:
        if self._sub_text != text:
            self._sub_text = text
            self.update()

    def _active_color(self) -> QtGui.QColor:
        if self._color_limits is not None:
            low, high = self._color_limits
            if self._value >= high:
                return QtGui.QColor("#EF4444")
            if self._value >= low:
                return QtGui.QColor("#F59E0B")
            return QtGui.QColor("#22C55E")
        return QtGui.QColor(self._accent_color)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        pen_w = 10
        pad = 14
        side = min(self.width(), self.height()) - pad * 2
        arc_rect = QtCore.QRectF((self.width() - side) / 2, 10, side, side)

        start_angle = 225 * 16
        full_span = -270 * 16

        # Background track arc
        track_pen = QtGui.QPen(QtGui.QColor("#1F2937"), pen_w, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap)
        painter.setPen(track_pen)
        painter.drawArc(arc_rect, start_angle, full_span)

        # Active value arc + outer glow halo
        ratio = (self._value - self._min_val) / (self._max_val - self._min_val)
        ratio = max(0.0, min(1.0, ratio))
        active_color = self._active_color()
        if ratio > 0.0:
            span = int(round(full_span * ratio))
            glow_color = QtGui.QColor(active_color)
            glow_color.setAlpha(45)
            glow_pen = QtGui.QPen(glow_color, 16, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap)
            painter.setPen(glow_pen)
            painter.drawArc(arc_rect, start_angle, span)

            active_pen = QtGui.QPen(active_color, pen_w, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap)
            painter.setPen(active_pen)
            painter.drawArc(arc_rect, start_angle, span)

        # Center primary value
        val_font = QtGui.QFont(painter.font())
        val_font.setPointSize(19)
        val_font.setBold(True)
        painter.setFont(val_font)
        painter.setPen(QtGui.QColor("#F8FAFC"))
        val_rect = QtCore.QRectF(
            arc_rect.left() + 8,
            arc_rect.top() + side * 0.25,
            arc_rect.width() - 16,
            34,
        )
        painter.drawText(val_rect, QtCore.Qt.AlignCenter, f"{self._value}{self._unit}")

        # Secondary subtext (e.g., RPM)
        if self._sub_text:
            sub_font = QtGui.QFont(painter.font())
            sub_font.setPointSize(9)
            sub_font.setBold(False)
            painter.setFont(sub_font)
            painter.setPen(QtGui.QColor("#94A3B8"))
            sub_rect = QtCore.QRectF(
                arc_rect.left() + 8,
                arc_rect.top() + side * 0.57,
                arc_rect.width() - 16,
                20,
            )
            painter.drawText(sub_rect, QtCore.Qt.AlignCenter, self._sub_text)

        # Bottom caption in open gap
        if self._caption:
            cap_font = QtGui.QFont(painter.font())
            cap_font.setPointSize(9)
            cap_font.setBold(True)
            painter.setFont(cap_font)
            painter.setPen(QtGui.QColor("#CBD5E1"))
            cap_rect = QtCore.QRectF(0, self.height() - 22, self.width(), 20)
            painter.drawText(cap_rect, QtCore.Qt.AlignCenter, self._caption)

        painter.end()
