import math
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

from PySide6 import QtCore, QtGui, QtWidgets

from Backend.AlienFXRGB import AlienFXRGB
from GUI.ToggleSwitch import ToggleSwitch


DEFAULT_ZONE_HEX = "#00AEEF"
DEFAULT_GMODE_HEX = "#FF1E1E"

PRESET_SWATCHES = [
    "#00AEEF",
    "#9333EA",
    "#EC4899",
    "#1E64F5",
    "#FF2424",
    "#22C55E",
    "#FACC15",
    "#FFFFFF",
]

SCHEME_PRESETS: List[Tuple[str, List[str], bool]] = [
    ("默认", ["#00AEEF", "#00AEEF", "#00AEEF", "#00AEEF"], True),
    ("霓虹四区", ["#00D2FF", "#A855F7", "#EC4899", "#1E90FF"], False),
    ("烈焰红", ["#FF2424", "#FF2424", "#FF2424", "#FF2424"], True),
    ("冰川青", ["#00F0FF", "#1E90FF", "#00B8F5", "#38BDF8"], False),
]

# Exact 6-row staggered Dell G15 5530 4-zone boundaries calibrated on icons/g15_laptop.png (560x360):
# Row tuple: (y0, y1, [left_edge, Z1|Z2, Z2|Z3, Z3|Z4(Numpad), right_edge])
KBD_ROWS: List[Tuple[float, float, List[float]]] = [
    (0.6861, 0.6972, [0.2295, 0.3429, 0.4598, 0.6643, 0.7688]),
    (0.6972, 0.7167, [0.2241, 0.3393, 0.4643, 0.6679, 0.7741]),
    (0.7167, 0.7333, [0.2179, 0.3518, 0.4768, 0.6705, 0.7786]),
    (0.7333, 0.7528, [0.2116, 0.3554, 0.4875, 0.6750, 0.7857]),
    (0.7528, 0.7750, [0.2054, 0.3679, 0.5018, 0.6795, 0.7929]),
    (0.7750, 0.7972, [0.1982, 0.3304, 0.5339, 0.6839, 0.7982]),
]


def _asset_path(rel_path: str) -> str:
    base = sys._MEIPASS if hasattr(sys, "_MEIPASS") else os.path.abspath(".")
    return os.path.join(base, rel_path)


def _hex_to_rgb(hex_color: str) -> Tuple[int, int, int]:
    c = QtGui.QColor(hex_color)
    if not c.isValid():
        return (0, 174, 239)
    return (c.red(), c.green(), c.blue())


def _normalize_hex(hex_color: str) -> str:
    c = QtGui.QColor(hex_color)
    return c.name().upper() if c.isValid() else DEFAULT_ZONE_HEX


class LaptopPreviewWidget(QtWidgets.QWidget):
    """Dell G15 5530 studio preview with 6-row staggered 4-zone backlit overlay and callouts."""

    zoneClicked = QtCore.Signal(int)

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._pixmap = QtGui.QPixmap(_asset_path("icons/g15_laptop.png"))
        self._zone_colors: List[str] = [DEFAULT_ZONE_HEX] * 4
        self._brightness: int = 85
        self._mode: str = "static"
        self._selected_zone: int = 0
        self._start_ts: float = time.monotonic()
        self._callout_rects: Dict[int, QtCore.QRectF] = {}

        self._anim_timer = QtCore.QTimer(self)
        self._anim_timer.setInterval(90)
        self._anim_timer.timeout.connect(self.update)

        self.setMinimumHeight(310)
        self.setMaximumHeight(365)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        self.setCursor(QtCore.Qt.PointingHandCursor)

    def set_state(self, zone_colors: List[str], brightness: int, mode: str, selected_zone: int) -> None:
        self._zone_colors = list(zone_colors[:4])
        self._brightness = max(0, min(100, int(brightness)))
        self._mode = mode
        self._selected_zone = max(0, min(3, int(selected_zone)))
        self._sync_timer()
        self.update()

    def _sync_timer(self) -> None:
        app = QtWidgets.QApplication.instance()
        is_offscreen = app is not None and app.platformName() == "offscreen"
        want_anim = (
            not is_offscreen
            and self.isVisible()
            and self._brightness > 0
            and self._mode in ("breathing", "rainbow", "spectrum")
        )
        if want_anim and not self._anim_timer.isActive():
            self._anim_timer.start()
        elif not want_anim and self._anim_timer.isActive():
            self._anim_timer.stop()

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event: QtGui.QHideEvent) -> None:
        super().hideEvent(event)
        self._sync_timer()

    def _layout_metrics(self) -> Tuple[QtCore.QRectF, float, float]:
        avail_w = max(260.0, float(self.width()))
        avail_h = max(220.0, float(self.height()))
        img_h = max(200.0, min(312.0, avail_h - 46.0))
        img_w = min(avail_w - 24.0, img_h * (560.0 / 360.0))
        img_h = img_w * (360.0 / 560.0)
        cx = avail_w * 0.5
        cy = img_h * 0.5 + 4.0
        img_rect = QtCore.QRectF(cx - img_w * 0.5, cy - img_h * 0.5, img_w, img_h)
        return (img_rect, img_w, img_h)

    def _to_pos(self, img_rect: QtCore.QRectF, img_w: float, img_h: float, nx: float, ny: float) -> QtCore.QPointF:
        return QtCore.QPointF(img_rect.left() + img_w * nx, img_rect.top() + img_h * ny)

    def _effective_zone_color(self, idx: int, now: float) -> QtGui.QColor:
        if self._mode == "off" or self._brightness == 0:
            return QtGui.QColor(54, 65, 82)
        if self._mode == "rainbow":
            phase = (now * 0.28 + idx * 0.22) % 1.0
            return QtGui.QColor.fromHsvF(phase, 0.92, 1.0)
        if self._mode == "spectrum":
            phase = (now * 0.22) % 1.0
            return QtGui.QColor.fromHsvF(phase, 0.90, 1.0)
        c = QtGui.QColor(self._zone_colors[idx])
        return c if c.isValid() else QtGui.QColor(DEFAULT_ZONE_HEX)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton:
            pos = event.position()
            img_rect, img_w, img_h = self._layout_metrics()
            for y0, y1, xs in KBD_ROWS:
                top_y = self._to_pos(img_rect, img_w, img_h, 0.0, y0).y()
                bot_y = self._to_pos(img_rect, img_w, img_h, 0.0, y1).y()
                if top_y <= pos.y() <= bot_y:
                    for z in range(4):
                        lx = self._to_pos(img_rect, img_w, img_h, xs[z], y0).x()
                        rx = self._to_pos(img_rect, img_w, img_h, xs[z + 1], y0).x()
                        if lx <= pos.x() <= rx:
                            self.zoneClicked.emit(z)
                            return
            for z, brect in self._callout_rects.items():
                if brect.adjusted(-4, -4, 4, 4).contains(pos):
                    self.zoneClicked.emit(z)
                    return
        super().mousePressEvent(event)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)

        now = time.monotonic() - self._start_ts
        breath_alpha = (0.30 + 0.70 * (0.5 + 0.5 * math.sin(now * 2.2))) if self._mode == "breathing" else 1.0
        alpha_scale = 0.0 if (self._mode == "off" or self._brightness == 0) else (0.32 + 0.68 * (self._brightness / 100.0)) * breath_alpha

        img_rect, img_w, img_h = self._layout_metrics()
        if not self._pixmap.isNull():
            painter.drawPixmap(img_rect.toRect(), self._pixmap)

        def pt(nx: float, ny: float) -> QtCore.QPointF:
            return self._to_pos(img_rect, img_w, img_h, nx, ny)

        # Draw 6-row staggered 4-zone backlit overlay
        for z in range(4):
            zc = self._effective_zone_color(z, now)
            if alpha_scale > 0.0:
                glow = QtGui.QColor(zc.red(), zc.green(), zc.blue(), int(62 * alpha_scale))
                row_line = QtGui.QColor(zc.red(), zc.green(), zc.blue(), int(125 * alpha_scale))
                for r_idx, (y0, y1, xs) in enumerate(KBD_ROWS):
                    strip = QtCore.QRectF(pt(xs[z], y0), pt(xs[z + 1], y1))
                    painter.setPen(QtCore.Qt.NoPen)
                    painter.setBrush(glow)
                    painter.drawRect(strip)
                    if r_idx + 1 < len(KBD_ROWS):
                        painter.setPen(QtGui.QPen(row_line, 1.0))
                        painter.drawLine(pt(xs[z], y1), pt(xs[z + 1], y1))

            # Closed stepped staircase outline for zone z
            poly = QtGui.QPolygonF()
            top_y0, _, top_xs = KBD_ROWS[0]
            poly.append(pt(top_xs[z], top_y0))
            poly.append(pt(top_xs[z + 1], top_y0))
            for y0, y1, xs in KBD_ROWS:
                poly.append(pt(xs[z + 1], y0))
                poly.append(pt(xs[z + 1], y1))
            _, bot_y1, bot_xs = KBD_ROWS[-1]
            poly.append(pt(bot_xs[z], bot_y1))
            for y0, y1, xs in reversed(KBD_ROWS):
                poly.append(pt(xs[z], y1))
                poly.append(pt(xs[z], y0))

            painter.setBrush(QtCore.Qt.NoBrush)
            if z == self._selected_zone:
                painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 225), 1.6))
                painter.drawPolygon(poly)
            elif alpha_scale > 0.0:
                painter.setPen(QtGui.QPen(QtGui.QColor(zc.red(), zc.green(), zc.blue(), int(185 * alpha_scale)), 1.1))
                painter.drawPolygon(poly)

        # Crisp stepped divider polylines between Zone 1|2, Zone 2|3, Zone 3|4
        painter.setPen(QtGui.QPen(QtGui.QColor(220, 236, 255, 165), 1.2))
        for div in range(1, 4):
            path = QtGui.QPainterPath()
            for idx, (y0, y1, xs) in enumerate(KBD_ROWS):
                p0 = pt(xs[div], y0)
                p1 = pt(xs[div], y1)
                if idx == 0:
                    path.moveTo(p0)
                else:
                    path.lineTo(p0)
                path.lineTo(p1)
            painter.drawPath(path)

        # Callout badges + angled leader lines
        left_x = max(46.0, pt(0.2295, 0.6861).x() - 62.0)
        right_x = min(self.width() - 46.0, pt(0.7688, 0.6861).x() + 62.0)
        side_y = pt(0.0, 0.6861).y() - 16.0
        bot_y = min(self.height() - 15.0, img_rect.bottom() + 16.0)

        callouts = [
            (0, "键盘分区 1", QtCore.QPointF(left_x, side_y), pt((0.2179 + 0.3518) * 0.5, 0.725), True),
            (1, "键盘分区 2", QtCore.QPointF(self.width() * 0.5 - img_w * 0.21, bot_y), pt((0.3304 + 0.5339) * 0.5, 0.786), False),
            (2, "键盘分区 3", QtCore.QPointF(self.width() * 0.5 + img_w * 0.21, bot_y), pt((0.5339 + 0.6839) * 0.5, 0.786), False),
            (3, "键盘分区 4", QtCore.QPointF(right_x, side_y), pt((0.6705 + 0.7786) * 0.5, 0.725), True),
        ]

        badge_font = QtGui.QFont(painter.font())
        badge_font.setPointSize(9)
        painter.setFont(badge_font)
        self._callout_rects.clear()

        for z_idx, label, b_center, target_pt, is_side in callouts:
            zc = self._effective_zone_color(z_idx, now)
            b_rect = QtCore.QRectF(b_center.x() - 42.0, b_center.y() - 11.5, 84.0, 23.0)
            self._callout_rects[z_idx] = b_rect

            is_sel = z_idx == self._selected_zone
            line_col = QtGui.QColor(zc) if is_sel else QtGui.QColor(zc.red(), zc.green(), zc.blue(), 190)

            if is_side:
                sx = b_rect.right() if z_idx == 0 else b_rect.left()
                ex = max(sx + 8.0, target_pt.x() - 16.0) if z_idx == 0 else min(sx - 8.0, target_pt.x() + 16.0)
            else:
                sx = b_rect.right() if z_idx == 1 else b_rect.left()
                ex = sx + 18.0 if z_idx == 1 else sx - 18.0

            start_pt = QtCore.QPointF(sx, b_center.y())
            elbow_pt = QtCore.QPointF(ex, b_center.y())

            painter.setPen(QtGui.QPen(line_col, 1.2))
            painter.drawLine(start_pt, elbow_pt)
            painter.drawLine(elbow_pt, target_pt)

            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor(zc.red(), zc.green(), zc.blue(), 90))
            painter.drawEllipse(target_pt, 3.6, 3.6)
            painter.setBrush(QtGui.QColor("#FFFFFF"))
            painter.drawEllipse(target_pt, 2.0, 2.0)

            painter.setBrush(QtGui.QColor("#111822"))
            painter.setPen(QtGui.QPen(zc if is_sel else line_col, 1.6 if is_sel else 1.1))
            painter.drawRoundedRect(b_rect, 5.0, 5.0)
            painter.setPen(QtGui.QColor("#FFFFFF" if is_sel else "#F1F5F9"))
            painter.drawText(b_rect, QtCore.Qt.AlignCenter, label)

        painter.end()


class ModeIconCard(QtWidgets.QPushButton):
    """54px tall vector-icon lighting effect card."""

    def __init__(self, mode_key: str, label: str, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._mode_key = mode_key
        self._label = label
        self._hovered = False
        self.setCheckable(True)
        self.setFixedHeight(54)
        self.setCursor(QtCore.Qt.PointingHandCursor)

    def enterEvent(self, event: QtGui.QEnterEvent) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QtCore.QEvent) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        active = self.isChecked()
        rect = QtCore.QRectF(1.0, 1.0, self.width() - 2.0, self.height() - 2.0)
        fill = QtGui.QColor("#102131") if active else (QtGui.QColor("#1B2431") if self._hovered else QtGui.QColor("#171F2C"))
        border = QtGui.QColor("#00B8F5") if active else (QtGui.QColor("#465870") if self._hovered else QtGui.QColor("#263345"))

        painter.setBrush(fill)
        painter.setPen(QtGui.QPen(border, 1.5 if active else 1.0))
        painter.drawRoundedRect(rect, 6.0, 6.0)

        ic_x = rect.center().x()
        ic_y = rect.top() + 19.0
        icon_col = QtGui.QColor("#00B8F5") if active else QtGui.QColor("#94A3B8")

        if self._mode_key == "static":
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.setPen(QtGui.QPen(icon_col, 1.5))
            painter.drawEllipse(QtCore.QPointF(ic_x, ic_y), 3.8, 3.8)
            for k in range(8):
                ang = k * (math.tau / 8.0)
                p1 = QtCore.QPointF(ic_x + 5.8 * math.cos(ang), ic_y + 5.8 * math.sin(ang))
                p2 = QtCore.QPointF(ic_x + 8.0 * math.cos(ang), ic_y + 8.0 * math.sin(ang))
                painter.drawLine(p1, p2)
        elif self._mode_key == "breathing":
            path = QtGui.QPainterPath()
            for i in range(21):
                u = i / 20.0
                pt = QtCore.QPointF(ic_x - 9.0 + u * 18.0, ic_y - math.sin(u * math.tau) * 4.5)
                if i == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            painter.setPen(QtGui.QPen(icon_col, 1.7, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
            painter.drawPath(path)
        elif self._mode_key == "rainbow":
            bands = [(-2.8, "#EC4899"), (0.0, "#22C55E"), (2.8, "#00B8F5")]
            for dy, col_hex in bands:
                c = QtGui.QColor(col_hex) if active else icon_col
                path = QtGui.QPainterPath()
                for i in range(19):
                    u = i / 18.0
                    pt = QtCore.QPointF(ic_x - 9.0 + u * 18.0, ic_y + dy - math.sin(u * math.tau * 1.1) * 2.4)
                    if i == 0:
                        path.moveTo(pt)
                    else:
                        path.lineTo(pt)
                painter.setPen(QtGui.QPen(c, 1.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
                painter.drawPath(path)
        elif self._mode_key == "spectrum":
            seg_cols = ["#00B8F5", "#A855F7", "#EC4899", "#22C55E"]
            arc_r = QtCore.QRectF(ic_x - 6.5, ic_y - 6.5, 13.0, 13.0)
            for idx, col_hex in enumerate(seg_cols):
                c = QtGui.QColor(col_hex) if active else icon_col
                painter.setPen(QtGui.QPen(c, 1.9, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
                painter.drawArc(arc_r, int((idx * 90 + 10) * 16), int(70 * 16))

        font = QtGui.QFont(painter.font())
        font.setPointSize(9)
        painter.setFont(font)
        painter.setPen(QtGui.QColor("#FFFFFF") if active else QtGui.QColor("#94A3B8"))
        text_rect = QtCore.QRectF(rect.left(), rect.bottom() - 22.0, rect.width(), 18.0)
        painter.drawText(text_rect, QtCore.Qt.AlignCenter, self._label)
        painter.end()


class PowerToggleButton(QtWidgets.QPushButton):
    """Centered vector power-icon toggle button (no broken Unicode glyphs)."""

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._off_active = False
        self._hovered = False
        self.setFixedSize(128, 30)
        self.setCursor(QtCore.Qt.PointingHandCursor)

    def set_off_active(self, is_off: bool) -> None:
        self._off_active = is_off
        self.update()

    def enterEvent(self, event: QtGui.QEnterEvent) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QtCore.QEvent) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        rect = QtCore.QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        fill = QtGui.QColor("#262018") if self._off_active else (QtGui.QColor("#1F2938") if self._hovered else QtGui.QColor("#171F2C"))
        border = QtGui.QColor("#F59E0B") if self._off_active else (QtGui.QColor("#00B8F5") if self._hovered else QtGui.QColor("#2D3A4E"))

        painter.setBrush(fill)
        painter.setPen(QtGui.QPen(border, 1.0))
        painter.drawRoundedRect(rect, 6.0, 6.0)

        ic_x = rect.left() + 26.0
        ic_y = rect.center().y()
        ic_col = QtGui.QColor("#F59E0B") if self._off_active else QtGui.QColor("#F1F5F9")
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.setPen(QtGui.QPen(ic_col, 1.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
        arc_rect = QtCore.QRectF(ic_x - 5.0, ic_y - 5.0, 10.0, 10.0)
        # Draw 290-degree arc open at top + vertical power stem
        painter.drawArc(arc_rect, 125 * 16, 290 * 16)
        painter.drawLine(QtCore.QPointF(ic_x, ic_y - 6.5), QtCore.QPointF(ic_x, ic_y))

        font = QtGui.QFont(painter.font())
        font.setPointSize(9)
        painter.setFont(font)
        painter.setPen(QtGui.QColor("#FFFFFF") if self._off_active else QtGui.QColor("#F1F5F9"))
        text_rect = QtCore.QRectF(ic_x + 12.0, rect.top(), rect.width() - (ic_x + 12.0), rect.height())
        painter.drawText(text_rect, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, "开启灯光" if self._off_active else "关闭灯光")
        painter.end()


class HsvColorWheelWidget(QtWidgets.QWidget):
    """Interactive 128px HSV color wheel matching AWCC."""

    colorSelected = QtCore.Signal(str)

    def __init__(self, diameter: int = 128, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._diameter = diameter
        self._hex = DEFAULT_ZONE_HEX
        self._dragging = False
        self.setFixedSize(diameter, diameter)
        self.setCursor(QtCore.Qt.CrossCursor)
        self._wheel_img = self._build_wheel_image(diameter)

    @staticmethod
    def _build_wheel_image(diameter: int) -> QtGui.QImage:
        img = QtGui.QImage(diameter, diameter, QtGui.QImage.Format_ARGB32_Premultiplied)
        img.fill(QtCore.Qt.transparent)
        cx = diameter * 0.5
        cy = diameter * 0.5
        radius = diameter * 0.5 - 3.0
        for y in range(diameter):
            dy = y - cy
            for x in range(diameter):
                dx = x - cx
                dist = math.hypot(dx, dy)
                if dist <= radius + 1.0:
                    sat = min(1.0, dist / max(1.0, radius))
                    hue = (math.atan2(dy, dx) / math.tau) % 1.0
                    c = QtGui.QColor.fromHsvF(hue, sat, 1.0)
                    if dist > radius:
                        alpha = max(0, min(255, int((radius + 1.0 - dist) * 255)))
                        c.setAlpha(alpha)
                    img.setPixelColor(x, y, c)
        return img

    def set_hex(self, hex_color: str) -> None:
        self._hex = _normalize_hex(hex_color)
        self.update()

    def _pick_at(self, pos: QtCore.QPointF) -> None:
        cx = self._diameter * 0.5
        cy = self._diameter * 0.5
        radius = self._diameter * 0.5 - 3.0
        dx = pos.x() - cx
        dy = pos.y() - cy
        sat = min(1.0, math.hypot(dx, dy) / max(1.0, radius))
        hue = (math.atan2(dy, dx) / math.tau) % 1.0
        chosen = QtGui.QColor.fromHsvF(hue, sat, 1.0).name().upper()
        if chosen != self._hex:
            self._hex = chosen
            self.update()
        self.colorSelected.emit(chosen)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton:
            self._dragging = True
            self._pick_at(event.position())
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._dragging:
            self._pick_at(event.position())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() == QtCore.Qt.LeftButton:
            self._dragging = False
        super().mouseReleaseEvent(event)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.drawImage(0, 0, self._wheel_img)

        cx = self._diameter * 0.5
        cy = self._diameter * 0.5
        radius = self._diameter * 0.5 - 3.0
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.setPen(QtGui.QPen(QtGui.QColor("#2A3648"), 1.5))
        painter.drawEllipse(QtCore.QPointF(cx, cy), radius, radius)

        c = QtGui.QColor(self._hex)
        h, s, _, _ = c.getHsvF()
        if h < 0:
            h = 0.0
        ang = h * math.tau
        mx = cx + s * radius * math.cos(ang)
        my = cy + s * radius * math.sin(ang)
        painter.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF"), 2.0))
        painter.drawEllipse(QtCore.QPointF(mx, my), 6.0, 6.0)
        painter.setPen(QtGui.QPen(QtGui.QColor("#000000"), 1.0))
        painter.drawEllipse(QtCore.QPointF(mx, my), 7.2, 7.2)
        painter.end()


class RGBControlWidget(QtWidgets.QWidget):
    """AWCC AlienFX 4-zone RGB control panel (explicit Apply workflow)."""

    settingsApplied = QtCore.Signal()

    def __init__(self, parent: Optional[QtWidgets.QWidget], rgb_backend: AlienFXRGB) -> None:
        super().__init__(parent)
        self._rgb = rgb_backend
        self._selected_zone: int = 0
        self._g_mode_active: bool = False
        self._has_unapplied_changes: bool = False
        self._syncing_ui: bool = False

        self._draft_mode: str = "static"
        self._draft_sync_zones: bool = True
        self._draft_zones: List[str] = [DEFAULT_ZONE_HEX] * 4
        self._draft_brightness: int = 85
        self._draft_speed: int = 5
        self._draft_gmode_sync: bool = True
        self._draft_gmode_color: str = DEFAULT_GMODE_HEX

        self._applied_state: Dict[str, Any] = self._current_draft_dict()
        self._build_ui()
        self._sync_ui_from_draft()
        self._refresh_status()

    def _current_draft_dict(self) -> Dict[str, Any]:
        return {
            "mode": self._draft_mode,
            "sync_zones": self._draft_sync_zones,
            "zone_colors": list(self._draft_zones),
            "brightness": self._draft_brightness,
            "speed": self._draft_speed,
            "gmode_sync": self._draft_gmode_sync,
            "gmode_color": self._draft_gmode_color,
        }

    def _build_ui(self) -> None:
        root = QtWidgets.QHBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(12)

        # ================= LEFT CARD: Dell G15 5530 Preview =================
        left_card = QtWidgets.QFrame(self)
        left_card.setObjectName("SectionCard")
        left_lay = QtWidgets.QVBoxLayout(left_card)
        left_lay.setContentsMargins(16, 14, 16, 16)
        left_lay.setSpacing(10)

        header_row = QtWidgets.QHBoxLayout()
        title_lbl = QtWidgets.QLabel("设备灯区预览 - Dell G15 5530")
        title_lbl.setStyleSheet("color: #F1F5F9; font-size: 14.5px; font-weight: bold;")
        header_row.addWidget(title_lbl)
        header_row.addStretch(1)

        self._status_dot = QtWidgets.QLabel()
        self._status_dot.setFixedSize(10, 10)
        header_row.addWidget(self._status_dot)
        header_row.addSpacing(8)

        self._scheme_combo = QtWidgets.QComboBox()
        self._scheme_combo.setMinimumWidth(118)
        for name, _, _ in SCHEME_PRESETS:
            self._scheme_combo.addItem(f"方案: {name}", name)
        self._scheme_combo.addItem("方案: 自定义", "custom")
        self._scheme_combo.currentIndexChanged.connect(self._on_scheme_picked)
        header_row.addWidget(self._scheme_combo)
        left_lay.addLayout(header_row)

        self._preview = LaptopPreviewWidget(left_card)
        self._preview.zoneClicked.connect(self._on_zone_selected)
        left_lay.addWidget(self._preview, 1)
        left_lay.addSpacing(4)

        # Centered Sync Pill
        self._sync_pill = QtWidgets.QFrame(left_card)
        self._sync_pill.setObjectName("SyncPill")
        self._sync_pill.setFixedWidth(200)
        pill_lay = QtWidgets.QHBoxLayout(self._sync_pill)
        pill_lay.setContentsMargins(12, 5, 12, 5)
        pill_lay.setSpacing(6)
        self._sync_cb = ToggleSwitch("所有分区同步", self._sync_pill)
        self._sync_cb.toggled.connect(self._on_sync_toggled)
        self._sync_state_lbl = QtWidgets.QLabel("开")
        self._sync_state_lbl.setStyleSheet("border: none; background: transparent; color: #00B8F5; font-size: 11px; font-weight: bold;")
        pill_lay.addWidget(self._sync_cb)
        pill_lay.addStretch(1)
        pill_lay.addWidget(self._sync_state_lbl)

        pill_wrap = QtWidgets.QHBoxLayout()
        pill_wrap.addStretch(1)
        pill_wrap.addWidget(self._sync_pill)
        pill_wrap.addStretch(1)
        left_lay.addLayout(pill_wrap)

        self._power_btn = PowerToggleButton(left_card)
        self._power_btn.clicked.connect(self._on_power_toggled)
        pwr_wrap = QtWidgets.QHBoxLayout()
        pwr_wrap.addStretch(1)
        pwr_wrap.addWidget(self._power_btn)
        pwr_wrap.addStretch(1)
        left_lay.addLayout(pwr_wrap)
        left_lay.addStretch(1)

        root.addWidget(left_card, 59)

        # ================= RIGHT COLUMN: Effects/Color + Footer =================
        right_col = QtWidgets.QVBoxLayout()
        right_col.setSpacing(10)

        right_card = QtWidgets.QFrame(self)
        right_card.setObjectName("SectionCard")
        right_lay = QtWidgets.QVBoxLayout(right_card)
        right_lay.setContentsMargins(16, 14, 16, 14)
        right_lay.setSpacing(8)

        rc_head = QtWidgets.QHBoxLayout()
        rc_title = QtWidgets.QLabel("灯效与颜色")
        rc_title.setStyleSheet("color: #F1F5F9; font-size: 15px; font-weight: bold;")
        self._dirty_lbl = QtWidgets.QLabel("● 未应用")
        self._dirty_lbl.setStyleSheet("color: #F59E0B; font-size: 11.5px; font-weight: bold;")
        rc_head.addWidget(rc_title)
        rc_head.addStretch(1)
        rc_head.addWidget(self._dirty_lbl)
        right_lay.addLayout(rc_head)

        mode_cap = QtWidgets.QLabel("灯效模式")
        mode_cap.setStyleSheet("color: #94A3B8; font-size: 12px;")
        right_lay.addWidget(mode_cap)

        # 2x2 Vector Icon Mode Cards
        self._mode_group = QtWidgets.QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self._mode_cards: Dict[str, ModeIconCard] = {}
        mode_grid = QtWidgets.QGridLayout()
        mode_grid.setSpacing(8)
        modes = [
            ("static", "常亮", 0, 0),
            ("breathing", "呼吸", 0, 1),
            ("rainbow", "彩虹波浪", 1, 0),
            ("spectrum", "光谱循环", 1, 1),
        ]
        for key, label, r, c in modes:
            card = ModeIconCard(key, label, right_card)
            card.clicked.connect(lambda _chk=False, k=key: self._on_mode_card_clicked(k))
            self._mode_group.addButton(card)
            self._mode_cards[key] = card
            mode_grid.addWidget(card, r, c)
        right_lay.addLayout(mode_grid)

        col_head = QtWidgets.QHBoxLayout()
        col_lbl = QtWidgets.QLabel("颜色选择")
        col_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        self._zone_tag_lbl = QtWidgets.QLabel("全部分区")
        self._zone_tag_lbl.setStyleSheet("color: #00B8F5; font-size: 11.5px;")
        col_head.addWidget(col_lbl)
        col_head.addStretch(1)
        col_head.addWidget(self._zone_tag_lbl)
        right_lay.addLayout(col_head)

        wheel_row = QtWidgets.QHBoxLayout()
        wheel_row.setSpacing(14)
        self._wheel = HsvColorWheelWidget(126, right_card)
        self._wheel.colorSelected.connect(self._on_color_edited)
        wheel_row.addWidget(self._wheel)

        hex_col = QtWidgets.QVBoxLayout()
        hex_col.addStretch(1)
        self._hex_edit = QtWidgets.QLineEdit(DEFAULT_ZONE_HEX)
        self._hex_edit.setMaxLength(7)
        self._hex_edit.setFixedWidth(104)
        self._hex_edit.setStyleSheet(
            "QLineEdit { background-color: #171F2C; color: #F1F5F9; border: 1px solid #2D3A4E; "
            "border-radius: 5px; padding: 5px 8px; font-family: Consolas, monospace; font-size: 12.5px; }"
            "QLineEdit:focus { border-color: #00B8F5; }"
        )
        self._hex_edit.textEdited.connect(self._on_hex_edited)
        self._rgb_readout = QtWidgets.QLabel("R: 0   G: 174   B: 239")
        self._rgb_readout.setStyleSheet("color: #94A3B8; font-size: 11.5px;")
        hex_col.addWidget(self._hex_edit)
        hex_col.addSpacing(6)
        hex_col.addWidget(self._rgb_readout)
        hex_col.addStretch(1)
        wheel_row.addLayout(hex_col)
        wheel_row.addStretch(1)
        right_lay.addLayout(wheel_row)

        # 8 Preset Swatches
        swatch_row = QtWidgets.QHBoxLayout()
        swatch_row.setSpacing(6)
        self._swatch_btns: Dict[str, QtWidgets.QPushButton] = {}
        for hex_val in PRESET_SWATCHES:
            sbtn = QtWidgets.QPushButton()
            sbtn.setFixedHeight(22)
            sbtn.setCursor(QtCore.Qt.PointingHandCursor)
            sbtn.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
            sbtn.clicked.connect(lambda _chk=False, hv=hex_val: self._on_color_edited(hv))
            swatch_row.addWidget(sbtn)
            self._swatch_btns[hex_val] = sbtn
        right_lay.addLayout(swatch_row)

        # Brightness & Speed Sliders
        self._bright_lbl = QtWidgets.QLabel("亮度: 85%")
        self._bright_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        self._bright_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self._bright_slider.setRange(0, 100)
        self._bright_slider.valueChanged.connect(self._on_brightness_changed)
        right_lay.addWidget(self._bright_lbl)
        right_lay.addWidget(self._bright_slider)

        self._speed_lbl = QtWidgets.QLabel("速度: 50%")
        self._speed_lbl.setStyleSheet("color: #94A3B8; font-size: 12px;")
        self._speed_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self._speed_slider.setRange(1, 10)
        self._speed_slider.valueChanged.connect(self._on_speed_changed)
        right_lay.addWidget(self._speed_lbl)
        right_lay.addWidget(self._speed_slider)

        # G-Mode Color Sync Row
        gmode_row = QtWidgets.QHBoxLayout()
        self._gmode_cb = ToggleSwitch("G 模式联动切色")
        self._gmode_cb.toggled.connect(self._on_gmode_sync_toggled)
        self._gmode_state_lbl = QtWidgets.QLabel("已开启")
        self._gmode_state_lbl.setStyleSheet("color: #00B8F5; font-size: 11px;")
        self._gmode_color_btn = QtWidgets.QPushButton()
        self._gmode_color_btn.setFixedSize(28, 20)
        self._gmode_color_btn.setCursor(QtCore.Qt.PointingHandCursor)
        self._gmode_color_btn.setToolTip("设置 G 模式开启时的键盘灯颜色")
        self._gmode_color_btn.clicked.connect(self._pick_gmode_color)
        gmode_row.addWidget(self._gmode_cb)
        gmode_row.addWidget(self._gmode_state_lbl)
        gmode_row.addStretch(1)
        gmode_row.addWidget(self._gmode_color_btn)
        right_lay.addLayout(gmode_row)
        right_lay.addStretch(1)

        right_col.addWidget(right_card, 1)

        # Separated Bottom Action Card
        footer_card = QtWidgets.QFrame(self)
        footer_card.setObjectName("SectionCard")
        footer_lay = QtWidgets.QHBoxLayout(footer_card)
        footer_lay.setContentsMargins(14, 10, 14, 10)
        footer_lay.setSpacing(10)

        self._cancel_btn = QtWidgets.QPushButton("恢复默认")
        self._cancel_btn.setFixedHeight(32)
        self._cancel_btn.setCursor(QtCore.Qt.PointingHandCursor)
        self._cancel_btn.clicked.connect(self._on_cancel_or_reset)

        self._apply_btn = QtWidgets.QPushButton("应用设置")
        self._apply_btn.setFixedHeight(32)
        self._apply_btn.setCursor(QtCore.Qt.PointingHandCursor)
        self._apply_btn.clicked.connect(self.apply_draft)

        footer_lay.addWidget(self._cancel_btn, 1)
        footer_lay.addWidget(self._apply_btn, 1)
        right_col.addWidget(footer_card)

        root.addLayout(right_col, 41)

    def _refresh_status(self) -> None:
        if self._rgb.is_connected():
            vid = self._rgb.vid or 0
            pid = self._rgb.pid or 0
            self._status_dot.setStyleSheet("background-color: #22C55E; border-radius: 5px;")
            self._status_dot.setToolTip(f"已连接 {vid:04X}:{pid:04X} ({self._rgb.device_name})")
        else:
            self._status_dot.setStyleSheet("background-color: #F59E0B; border-radius: 5px;")
            self._status_dot.setToolTip("未检测到 AlienFX 硬件（仅界面预览）")

    def _refresh_scheme_combo(self) -> None:
        self._scheme_combo.blockSignals(True)
        matched = "custom"
        for name, cols, _ in SCHEME_PRESETS:
            if self._draft_zones == cols:
                matched = name
                break
        idx = self._scheme_combo.findData(matched)
        self._scheme_combo.setCurrentIndex(idx if idx >= 0 else self._scheme_combo.count() - 1)
        self._scheme_combo.blockSignals(False)

    def _sync_ui_from_draft(self) -> None:
        self._syncing_ui = True
        try:
            for k, card in self._mode_cards.items():
                card.setChecked(self._draft_mode == k)
            self._power_btn.set_off_active(self._draft_mode == "off")

            self._sync_cb.setChecked(self._draft_sync_zones)
            if self._draft_sync_zones:
                self._sync_pill.setStyleSheet("QFrame#SyncPill { background-color: #122231; border: 1.2px solid #00B8F5; border-radius: 16px; }")
                self._sync_state_lbl.setText("开")
                self._sync_state_lbl.setStyleSheet("border: none; background: transparent; color: #00B8F5; font-size: 11px; font-weight: bold;")
                self._zone_tag_lbl.setText("全部分区")
            else:
                self._sync_pill.setStyleSheet("QFrame#SyncPill { background-color: #161E2A; border: 1px solid #2A3648; border-radius: 16px; }")
                self._sync_state_lbl.setText("关")
                self._sync_state_lbl.setStyleSheet("border: none; background: transparent; color: #94A3B8; font-size: 11px;")
                self._zone_tag_lbl.setText(f"键盘分区 {self._selected_zone + 1}")

            active_hex = self._draft_zones[self._selected_zone]
            self._wheel.set_hex(active_hex)
            if self._hex_edit.text().upper() != active_hex:
                self._hex_edit.setText(active_hex)
            r, g, b = _hex_to_rgb(active_hex)
            self._rgb_readout.setText(f"R: {r}   G: {g}   B: {b}")

            for hex_val, sbtn in self._swatch_btns.items():
                is_cur = hex_val == active_hex
                sbtn.setStyleSheet(
                    f"QPushButton {{ background-color: {hex_val}; "
                    f"border: {'2px solid #FFFFFF' if is_cur else '1px solid rgba(255,255,255,70)'}; "
                    f"border-radius: 4px; padding: 0px; }}"
                    f"QPushButton:hover {{ border: 1.8px solid #FFFFFF; }}"
                )

            self._bright_slider.setValue(self._draft_brightness)
            self._bright_lbl.setText(f"亮度: {self._draft_brightness}%")

            self._speed_slider.setValue(self._draft_speed)
            self._speed_lbl.setText(f"速度: {self._draft_speed * 10}%")
            spd_en = self._draft_mode in ("breathing", "rainbow", "spectrum")
            self._speed_slider.setEnabled(spd_en)
            self._speed_lbl.setEnabled(spd_en)

            self._gmode_cb.setChecked(self._draft_gmode_sync)
            self._gmode_state_lbl.setText("已开启" if self._draft_gmode_sync else "已关闭")
            self._gmode_state_lbl.setStyleSheet(
                f"color: {'#00B8F5' if self._draft_gmode_sync else '#64748B'}; font-size: 11px;"
            )
            self._gmode_color_btn.setStyleSheet(
                f"QPushButton {{ background-color: {self._draft_gmode_color}; "
                f"border: 1.2px solid #475569; border-radius: 4px; padding: 0px; }}"
            )

            self._refresh_scheme_combo()
            self._preview.set_state(self._draft_zones, self._draft_brightness, self._draft_mode, self._selected_zone)
            self._update_apply_bar()
        finally:
            self._syncing_ui = False

    def _update_apply_bar(self) -> None:
        self._has_unapplied_changes = self._current_draft_dict() != self._applied_state
        self._dirty_lbl.setVisible(self._has_unapplied_changes)
        self._cancel_btn.setText("放弃更改" if self._has_unapplied_changes else "恢复默认")
        bg = "#00B8F5" if self._has_unapplied_changes else "#0098D0"
        self._apply_btn.setStyleSheet(
            f"QPushButton {{ background-color: {bg}; color: #080C12; border: 1px solid #00B8F5; "
            f"border-radius: 6px; font-weight: bold; font-size: 12.5px; }}"
            f"QPushButton:hover {{ background-color: #29C8FA; }}"
        )

    # ---- Slots ----
    def _on_scheme_picked(self, index: int) -> None:
        if self._syncing_ui:
            return
        name = self._scheme_combo.itemData(index)
        for preset_name, cols, sync in SCHEME_PRESETS:
            if preset_name == name:
                self._draft_zones = list(cols)
                self._draft_sync_zones = sync
                if self._draft_mode == "off":
                    self._draft_mode = "static"
                self._sync_ui_from_draft()
                return

    def _on_zone_selected(self, zone_idx: int) -> None:
        self._selected_zone = max(0, min(3, zone_idx))
        self._sync_ui_from_draft()

    def _on_sync_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self._draft_sync_zones = checked
        if checked:
            c = self._draft_zones[self._selected_zone]
            self._draft_zones = [c] * 4
        self._sync_ui_from_draft()

    def _on_power_toggled(self) -> None:
        self._draft_mode = "static" if self._draft_mode == "off" else "off"
        self._sync_ui_from_draft()

    def _on_mode_card_clicked(self, mode_key: str) -> None:
        if self._syncing_ui:
            return
        self._draft_mode = mode_key
        self._sync_ui_from_draft()

    def _on_color_edited(self, hex_color: str) -> None:
        if self._syncing_ui:
            return
        hv = _normalize_hex(hex_color)
        if self._draft_sync_zones:
            self._draft_zones = [hv] * 4
        else:
            self._draft_zones[self._selected_zone] = hv
        if self._draft_mode in ("off", "rainbow", "spectrum"):
            self._draft_mode = "static"
        self._sync_ui_from_draft()

    def _on_hex_edited(self, text: str) -> None:
        if self._syncing_ui:
            return
        cleaned = text.strip()
        if not cleaned.startswith("#"):
            cleaned = "#" + cleaned
        if len(cleaned) == 7 and QtGui.QColor(cleaned).isValid():
            self._on_color_edited(cleaned)

    def _on_brightness_changed(self, value: int) -> None:
        if self._syncing_ui:
            return
        self._draft_brightness = int(value)
        self._sync_ui_from_draft()

    def _on_speed_changed(self, value: int) -> None:
        if self._syncing_ui:
            return
        self._draft_speed = int(value)
        self._sync_ui_from_draft()

    def _on_gmode_sync_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        self._draft_gmode_sync = checked
        self._sync_ui_from_draft()

    def _pick_gmode_color(self) -> None:
        chosen = QtWidgets.QColorDialog.getColor(QtGui.QColor(self._draft_gmode_color), self, "选择 G 模式联动灯光颜色")
        if chosen.isValid():
            self._draft_gmode_color = chosen.name().upper()
            self._sync_ui_from_draft()

    def _on_cancel_or_reset(self) -> None:
        if self._has_unapplied_changes:
            self._load_state_dict(self._applied_state)
        else:
            self._load_state_dict({
                "mode": "static",
                "sync_zones": True,
                "zone_colors": [DEFAULT_ZONE_HEX] * 4,
                "brightness": 85,
                "speed": 5,
                "gmode_sync": True,
                "gmode_color": DEFAULT_GMODE_HEX,
            })

    def _load_state_dict(self, st: Dict[str, Any]) -> None:
        self._draft_mode = str(st.get("mode", "static"))
        self._draft_sync_zones = bool(st.get("sync_zones", True))
        cols = list(st.get("zone_colors", [DEFAULT_ZONE_HEX] * 4))
        while len(cols) < 4:
            cols.append(DEFAULT_ZONE_HEX)
        self._draft_zones = [_normalize_hex(c) for c in cols[:4]]
        self._draft_brightness = max(0, min(100, int(st.get("brightness", 85))))
        self._draft_speed = max(1, min(10, int(st.get("speed", 5))))
        self._draft_gmode_sync = bool(st.get("gmode_sync", True))
        self._draft_gmode_color = _normalize_hex(str(st.get("gmode_color", DEFAULT_GMODE_HEX)))
        self._sync_ui_from_draft()

    # ---- Hardware Application & Persistence ----
    def apply_draft(self) -> None:
        self._applied_state = self._current_draft_dict()
        self._apply_committed_lighting()
        self._update_apply_bar()
        self.settingsApplied.emit()

    def _apply_committed_lighting(self) -> None:
        if not self._rgb.is_connected() and not self._rgb.connect():
            self._refresh_status()
            return

        if self._g_mode_active and self._applied_state["gmode_sync"]:
            rgb = _hex_to_rgb(self._applied_state["gmode_color"])
            b = self._applied_state["brightness"]
            b = max(20, b) if b > 0 else 100
            self._rgb.set_static_zones([rgb] * 4, brightness=b)
        else:
            zone_rgbs = [_hex_to_rgb(h) for h in self._applied_state["zone_colors"]]
            self._rgb.set_effect(
                self._applied_state["mode"],
                zone_rgbs,
                speed=self._applied_state["speed"],
                brightness=self._applied_state["brightness"],
            )
        self._refresh_status()

    def set_g_mode_active(self, active: bool) -> None:
        if self._g_mode_active == active:
            return
        self._g_mode_active = active
        if self._applied_state["gmode_sync"]:
            self._apply_committed_lighting()

    def load_settings(self, settings: QtCore.QSettings) -> None:
        mode = str(settings.value("rgb/mode", "static"))
        if mode not in ("static", "breathing", "rainbow", "spectrum", "off"):
            mode = "static"
        sync_zones = str(settings.value("rgb/sync_zones", "true")).lower() == "true"
        cols = [_normalize_hex(str(settings.value(f"rgb/zone_{i}", DEFAULT_ZONE_HEX))) for i in range(4)]
        brightness = max(0, min(100, int(settings.value("rgb/brightness", 85))))
        speed = max(1, min(10, int(settings.value("rgb/speed", 5))))
        gmode_sync = str(settings.value("rgb/gmode_sync", "true")).lower() == "true"
        gmode_color = _normalize_hex(str(settings.value("rgb/gmode_color", DEFAULT_GMODE_HEX)))

        state = {
            "mode": mode,
            "sync_zones": sync_zones,
            "zone_colors": cols,
            "brightness": brightness,
            "speed": speed,
            "gmode_sync": gmode_sync,
            "gmode_color": gmode_color,
        }
        self._load_state_dict(state)
        self._applied_state = self._current_draft_dict()
        self._update_apply_bar()
        self._apply_committed_lighting()

    def save_settings(self, settings: QtCore.QSettings) -> None:
        settings.setValue("rgb/mode", self._applied_state["mode"])
        settings.setValue("rgb/sync_zones", self._applied_state["sync_zones"])
        for i, hex_val in enumerate(self._applied_state["zone_colors"]):
            settings.setValue(f"rgb/zone_{i}", hex_val)
        settings.setValue("rgb/brightness", self._applied_state["brightness"])
        settings.setValue("rgb/speed", self._applied_state["speed"])
        settings.setValue("rgb/gmode_sync", self._applied_state["gmode_sync"])
        settings.setValue("rgb/gmode_color", self._applied_state["gmode_color"])

    def reset_to_defaults(self) -> None:
        default_state = {
            "mode": "static",
            "sync_zones": True,
            "zone_colors": [DEFAULT_ZONE_HEX] * 4,
            "brightness": 85,
            "speed": 5,
            "gmode_sync": True,
            "gmode_color": DEFAULT_GMODE_HEX,
        }
        self._load_state_dict(default_state)
        self._applied_state = self._current_draft_dict()
        self._update_apply_bar()
        self._apply_committed_lighting()
