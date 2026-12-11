import math
from typing import Callable, Optional, Sequence, Tuple, Union
from PySide6 import QtCore, QtGui, QtWidgets


OptionTuple = Union[
    Tuple[str, str],
    Tuple[str, str, str],
    Tuple[str, str, str, str],
]


class _ModeCardButton(QtWidgets.QPushButton):
    """Unified mode button with custom vector icon painted beside centered text."""

    def __init__(self, label: str, value: str, accent: str, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._label = label
        self._value = value
        self._accent = accent
        self._active_bg = "#261610" if value == "G_Mode" else "#111E2C"
        self._hovered = False
        self.setCheckable(True)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setFixedHeight(48)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

    def enterEvent(self, event: QtGui.QEnterEvent) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QtCore.QEvent) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def _draw_icon(self, painter: QtGui.QPainter, cx: float, cy: float, color: QtGui.QColor) -> None:
        painter.save()
        if self._value == "BatterySaver":
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.setPen(QtGui.QPen(color, 1.4))
            painter.drawRoundedRect(QtCore.QRectF(cx - 4.0, cy - 6.0, 8.0, 12.0), 1.5, 1.5)
            painter.setBrush(color)
            painter.drawRect(QtCore.QRectF(cx - 2.0, cy - 8.0, 4.0, 2.0))
            painter.drawRect(QtCore.QRectF(cx - 2.0, cy + 1.0, 4.0, 3.0))
        elif self._value == "Quiet":
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.setPen(QtGui.QPen(color, 1.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
            path = QtGui.QPainterPath()
            path.moveTo(cx - 5.0, cy + 4.0)
            path.quadTo(cx - 5.0, cy - 6.0, cx + 6.0, cy - 6.0)
            path.quadTo(cx + 5.0, cy + 5.0, cx - 5.0, cy + 4.0)
            painter.drawPath(path)
            painter.drawLine(QtCore.QPointF(cx - 5.0, cy + 4.0), QtCore.QPointF(cx + 2.0, cy - 2.0))
        elif self._value == "Balanced":
            painter.setPen(QtGui.QPen(color, 1.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
            painter.drawLine(QtCore.QPointF(cx - 6.0, cy - 3.0), QtCore.QPointF(cx + 6.0, cy - 3.0))
            painter.drawLine(QtCore.QPointF(cx, cy - 5.5), QtCore.QPointF(cx, cy + 5.5))
            painter.drawLine(QtCore.QPointF(cx - 3.5, cy + 5.5), QtCore.QPointF(cx + 3.5, cy + 5.5))
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawArc(QtCore.QRectF(cx - 7.5, cy - 1.5, 4.0, 4.0), 180 * 16, 180 * 16)
            painter.drawArc(QtCore.QRectF(cx + 3.5, cy - 1.5, 4.0, 4.0), 180 * 16, 180 * 16)
        elif self._value == "Performance":
            poly = QtGui.QPolygonF([
                QtCore.QPointF(cx + 1.5, cy - 6.5),
                QtCore.QPointF(cx - 4.0, cy + 0.5),
                QtCore.QPointF(cx + 0.2, cy + 0.5),
                QtCore.QPointF(cx - 1.5, cy + 6.5),
                QtCore.QPointF(cx + 4.5, cy - 0.5),
                QtCore.QPointF(cx + 0.2, cy - 0.5),
            ])
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(color)
            painter.drawPolygon(poly)
        elif self._value == "Custom":
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.setPen(QtGui.QPen(color, 1.5))
            painter.drawEllipse(QtCore.QPointF(cx, cy), 3.2, 3.2)
            for k in range(6):
                a = k * (math.tau / 6.0)
                painter.drawLine(
                    QtCore.QPointF(cx + 4.4 * math.cos(a), cy + 4.4 * math.sin(a)),
                    QtCore.QPointF(cx + 6.4 * math.cos(a), cy + 6.4 * math.sin(a)),
                )
        elif self._value == "G_Mode":
            f = QtGui.QFont(painter.font())
            f.setPointSize(11)
            f.setBold(True)
            painter.setFont(f)
            painter.setPen(color)
            painter.drawText(QtCore.QRectF(cx - 8.0, cy - 9.0, 16.0, 18.0), QtCore.Qt.AlignCenter, "G")
        painter.restore()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        active = self.isChecked()
        rect = QtCore.QRectF(0.75, 0.75, self.width() - 1.5, self.height() - 1.5)
        accent_q = QtGui.QColor(self._accent)
        fill = QtGui.QColor(self._active_bg) if active else (QtGui.QColor("#1F2B3D") if self._hovered else QtGui.QColor("#1A2332"))
        border = accent_q if active else (QtGui.QColor("#465870") if self._hovered else QtGui.QColor("#2A3648"))

        painter.setBrush(fill)
        painter.setPen(QtGui.QPen(border, 1.5 if active else 1.0))
        painter.drawRoundedRect(rect, 8.0, 8.0)

        font = QtGui.QFont(painter.font())
        font.setPointSize(10)
        font.setBold(active)
        painter.setFont(font)
        fm = QtGui.QFontMetrics(font)
        text_w = fm.horizontalAdvance(self._label)

        icon_w = 16.0
        gap = 7.0
        total_w = icon_w + gap + text_w
        start_x = rect.center().x() - total_w * 0.5
        ic_x = start_x + icon_w * 0.5
        cy = rect.center().y()

        icon_col = accent_q if (active or self._value == "G_Mode") else QtGui.QColor("#94A3B8")
        self._draw_icon(painter, ic_x, cy, icon_col)

        text_col = QtGui.QColor("#F8FAFC") if active else (QtGui.QColor("#FFFFFF") if self._hovered else QtGui.QColor("#94A3B8"))
        painter.setPen(text_col)
        text_rect = QtCore.QRectF(start_x + icon_w + gap, rect.top(), text_w + 4.0, rect.height())
        painter.drawText(text_rect, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, self._label)
        painter.end()


class QRadioButtonSet(QtWidgets.QWidget):
    """Unified 6-card AWCC thermal mode selector (all modes share one uniform style)."""

    _buttons: dict[str, _ModeCardButton]
    _userCallback: Optional[Callable[[str], None]]

    def __init__(
        self,
        parent: Optional[QtWidgets.QWidget],
        title: Optional[str],
        options: Sequence[OptionTuple],
        layout: Optional[Union[QtWidgets.QHBoxLayout, QtWidgets.QVBoxLayout]] = None,
    ) -> None:
        super().__init__(parent)
        if len(options) == 0:
            raise RuntimeError('"options" list length can not be 0')

        if layout is None:
            layout = QtWidgets.QHBoxLayout()
        layout.setSpacing(10)
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)

        if title:
            lbl = QtWidgets.QLabel(title)
            lbl.setStyleSheet("color: #CBD5E1; font-weight: bold; background: transparent;")
            layout.addWidget(lbl)

        self._userCallback = None
        self._buttons = {}
        self._group = QtWidgets.QButtonGroup(self)
        self._group.setExclusive(True)

        for opt in options:
            label = opt[0]
            value = opt[1]
            accent = opt[2] if len(opt) > 2 else "#00B8F5"

            btn = _ModeCardButton(label, value, accent, self)
            self._group.addButton(btn)
            layout.addWidget(btn, 1)
            self._buttons[value] = btn
            btn.toggled.connect(self._onClicked)

        first_val = options[0][1]
        self._buttons[first_val].setChecked(True)

    def setChecked(self, value: str) -> None:
        if value in self._buttons:
            self._buttons[value].setChecked(True)

    def getChecked(self) -> Optional[str]:
        for btn in self._buttons.values():
            if btn.isChecked():
                return btn._value
        return None

    def setOnChange(self, callback: Callable[[str], None]) -> None:
        self._userCallback = callback

    @QtCore.Slot()
    def _onClicked(self) -> None:
        btn = self.sender()
        if self._userCallback and isinstance(btn, _ModeCardButton) and btn.isChecked():
            self._userCallback(btn._value)
