from typing import Dict, List, Optional, Tuple
from PySide6 import QtCore, QtGui, QtWidgets
from Backend.FanCurve import DEFAULT_CURVES, FanCurve, HysteresisFilter
from GUI.AppColors import Colors
from GUI.ToggleSwitch import ToggleSwitch


CPU_ACCENT = "#00B8F5"
GPU_ACCENT = "#F97316"


def _make_badge(text: str, color: str, parent: QtWidgets.QWidget) -> QtWidgets.QLabel:
    badge = QtWidgets.QLabel(text, parent)
    badge.setAlignment(QtCore.Qt.AlignCenter)
    badge.setFixedHeight(20)
    badge.setMinimumWidth(40)
    badge.setStyleSheet(
        f"QLabel {{ background-color: {color}; color: #0B0F17; "
        f"font-weight: bold; font-size: 11px; border-radius: 4px; padding: 1px 7px; }}"
    )
    return badge


class FanCurveCanvas(QtWidgets.QWidget):
    curveChanged = QtCore.Signal()

    MARGIN_LEFT = 42
    MARGIN_RIGHT = 18
    MARGIN_TOP = 14
    MARGIN_BOTTOM = 24
    HANDLE_RADIUS = 6
    HIT_RADIUS = 12
    MIN_TEMP_GAP = 2

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._curve: FanCurve = FanCurve(DEFAULT_CURVES["balanced"])
        self._accent_color: str = GPU_ACCENT
        self._current_temp: Optional[int] = None
        self._drag_index: Optional[int] = None
        self._hover_index: Optional[int] = None

        self.setMinimumHeight(230)
        self.setMouseTracking(True)

    def set_curve(self, curve: FanCurve, accent_color: str, current_temp: Optional[int] = None) -> None:
        self._curve = curve
        self._accent_color = accent_color
        self._current_temp = current_temp
        self._drag_index = None
        self._hover_index = None
        self.update()

    def set_current_temp(self, temp: Optional[int]) -> None:
        if self._current_temp != temp:
            self._current_temp = temp
            self.update()

    def _plot_rect(self) -> QtCore.QRectF:
        w = max(100, self.width() - self.MARGIN_LEFT - self.MARGIN_RIGHT)
        h = max(80, self.height() - self.MARGIN_TOP - self.MARGIN_BOTTOM)
        return QtCore.QRectF(self.MARGIN_LEFT, self.MARGIN_TOP, w, h)

    def _data_to_pos(self, temp: float, speed: float) -> QtCore.QPointF:
        rect = self._plot_rect()
        tx = (temp - FanCurve.MIN_TEMP) / (FanCurve.MAX_TEMP - FanCurve.MIN_TEMP)
        ty = (speed - FanCurve.MIN_SPEED) / (FanCurve.MAX_SPEED - FanCurve.MIN_SPEED)
        x = rect.left() + tx * rect.width()
        y = rect.bottom() - ty * rect.height()
        return QtCore.QPointF(x, y)

    def _pos_to_data(self, pos: QtCore.QPointF) -> Tuple[int, int]:
        rect = self._plot_rect()
        tx = (pos.x() - rect.left()) / max(1.0, rect.width())
        ty = (rect.bottom() - pos.y()) / max(1.0, rect.height())
        temp = round(FanCurve.MIN_TEMP + tx * (FanCurve.MAX_TEMP - FanCurve.MIN_TEMP))
        speed = round(FanCurve.MIN_SPEED + ty * (FanCurve.MAX_SPEED - FanCurve.MIN_SPEED))
        temp = max(FanCurve.MIN_TEMP, min(FanCurve.MAX_TEMP, temp))
        speed = max(FanCurve.MIN_SPEED, min(FanCurve.MAX_SPEED, speed))
        return (temp, speed)

    def _find_point_near(self, pos: QtCore.QPointF) -> Optional[int]:
        best_idx: Optional[int] = None
        best_dist = float(self.HIT_RADIUS)
        for idx, (t, s) in enumerate(self._curve.points):
            pt = self._data_to_pos(t, s)
            dist = QtCore.QLineF(pos, pt).length()
            if dist <= best_dist:
                best_dist = dist
                best_idx = idx
        return best_idx

    def changeEvent(self, event: QtCore.QEvent) -> None:
        if event.type() == QtCore.QEvent.EnabledChange and not self.isEnabled():
            self._drag_index = None
            self._hover_index = None
            self.setCursor(QtCore.Qt.ArrowCursor)
            self.update()
        super().changeEvent(event)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if not self.isEnabled():
            event.ignore()
            return
        pos = event.position()
        idx = self._find_point_near(pos)
        if event.button() == QtCore.Qt.LeftButton and idx is not None:
            self._drag_index = idx
            self.setCursor(QtCore.Qt.ClosedHandCursor)
            self.update()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if not self.isEnabled():
            event.ignore()
            return
        pos = event.position()
        if self._drag_index is not None:
            temp, speed = self._pos_to_data(pos)
            pts = self._curve.points
            idx = self._drag_index
            if idx == 0:
                temp = FanCurve.MIN_TEMP
            elif idx == len(pts) - 1:
                temp = FanCurve.MAX_TEMP
            else:
                min_t = pts[idx - 1][0] + self.MIN_TEMP_GAP
                max_t = pts[idx + 1][0] - self.MIN_TEMP_GAP
                if min_t <= max_t:
                    temp = max(min_t, min(max_t, temp))
                else:
                    temp = pts[idx][0]
            if pts[idx] != (temp, speed):
                pts[idx] = (temp, speed)
                self.curveChanged.emit()
            self.update()
            return

        new_hover = self._find_point_near(pos)
        if new_hover != self._hover_index:
            self._hover_index = new_hover
            self.setCursor(QtCore.Qt.OpenHandCursor if new_hover is not None else QtCore.Qt.ArrowCursor)
            self.update()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        if not self.isEnabled():
            event.ignore()
            return
        if event.button() == QtCore.Qt.LeftButton and self._drag_index is not None:
            self._drag_index = None
            hover = self._find_point_near(event.position())
            self._hover_index = hover
            self.setCursor(QtCore.Qt.OpenHandCursor if hover is not None else QtCore.Qt.ArrowCursor)
            self.update()
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event: QtCore.QEvent) -> None:
        if self._drag_index is None and self._hover_index is not None:
            self._hover_index = None
            self.setCursor(QtCore.Qt.ArrowCursor)
            self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        enabled = self.isEnabled()
        rect = self._plot_rect()
        # Background
        painter.fillRect(self.rect(), QtGui.QColor("#0E141D"))
        painter.fillRect(rect, QtGui.QColor("#141B26" if enabled else "#111720"))

        # Grid lines & axis labels
        grid_pen = QtGui.QPen(QtGui.QColor("#232E3F"), 1)
        text_pen = QtGui.QPen(QtGui.QColor("#94A3B8" if enabled else "#64748B"))
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)

        for t in range(FanCurve.MIN_TEMP, FanCurve.MAX_TEMP + 1, 10):
            x = self._data_to_pos(t, 0).x()
            painter.setPen(grid_pen)
            painter.drawLine(QtCore.QPointF(x, rect.top()), QtCore.QPointF(x, rect.bottom()))
            if t in (0, 20, 40, 60, 80, 100):
                painter.setPen(text_pen)
                painter.drawText(
                    QtCore.QRectF(x - 18, rect.bottom() + 3, 36, 18),
                    QtCore.Qt.AlignCenter,
                    f"{t}°",
                )

        for s in range(FanCurve.MIN_SPEED, FanCurve.MAX_SPEED + 1, 20):
            y = self._data_to_pos(FanCurve.MIN_TEMP, s).y()
            painter.setPen(grid_pen)
            painter.drawLine(QtCore.QPointF(rect.left(), y), QtCore.QPointF(rect.right(), y))
            painter.setPen(text_pen)
            painter.drawText(
                QtCore.QRectF(2, y - 9, self.MARGIN_LEFT - 9, 18),
                QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter,
                f"{s}%",
            )

        # Plot border
        painter.setPen(QtGui.QPen(QtGui.QColor("#334155" if enabled else "#1E293B"), 1))
        painter.drawRect(rect)

        accent = QtGui.QColor(self._accent_color)
        segments = self._curve.cubic_bezier_segments()

        if segments:
            curve_path = QtGui.QPainterPath()
            curve_path.moveTo(self._data_to_pos(*segments[0][0]))
            for _, c1, c2, p3 in segments:
                curve_path.cubicTo(
                    self._data_to_pos(*c1),
                    self._data_to_pos(*c2),
                    self._data_to_pos(*p3),
                )

            # Vertical gradient fill under smooth curve
            fill_path = QtGui.QPainterPath(curve_path)
            fill_path.lineTo(QtCore.QPointF(rect.right(), rect.bottom()))
            fill_path.lineTo(QtCore.QPointF(rect.left(), rect.bottom()))
            fill_path.closeSubpath()

            top_color = QtGui.QColor(accent)
            top_color.setAlpha(58 if enabled else 18)
            bottom_color = QtGui.QColor(accent)
            bottom_color.setAlpha(6 if enabled else 4)
            grad = QtGui.QLinearGradient(0.0, rect.top(), 0.0, rect.bottom())
            grad.setColorAt(0.0, top_color)
            grad.setColorAt(1.0, bottom_color)

            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(grad)
            painter.drawPath(fill_path)

            # Smooth curve stroke
            painter.save()
            if not enabled:
                painter.setOpacity(0.42)
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.setPen(QtGui.QPen(accent, 2.4, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin))
            painter.drawPath(curve_path)
            painter.restore()

        # Live temperature marker on the smooth curve
        if self._current_temp is not None:
            clamped_t = max(FanCurve.MIN_TEMP, min(FanCurve.MAX_TEMP, self._current_temp))
            eval_s = self._curve.evaluate_float(clamped_t)
            live_pos = self._data_to_pos(clamped_t, eval_s)
            painter.save()
            if not enabled:
                painter.setOpacity(0.42)
            dash_pen = QtGui.QPen(QtGui.QColor(Colors.YELLOW.value), 1.2, QtCore.Qt.DashLine)
            painter.setPen(dash_pen)
            painter.drawLine(
                QtCore.QPointF(live_pos.x(), rect.top()),
                QtCore.QPointF(live_pos.x(), rect.bottom()),
            )
            glow = QtGui.QColor(Colors.YELLOW.value)
            glow.setAlpha(80)
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(live_pos, 9, 9)
            painter.setBrush(QtGui.QColor(Colors.YELLOW.value))
            painter.drawEllipse(live_pos, 4, 4)
            painter.restore()

        # Control nodes
        pts = self._curve.points
        active_idx = (self._drag_index if self._drag_index is not None else self._hover_index) if enabled else None
        painter.save()
        if not enabled:
            painter.setOpacity(0.42)
        for idx, (t, s) in enumerate(pts):
            pt = self._data_to_pos(t, s)
            is_active = idx == active_idx
            r = self.HANDLE_RADIUS + 2 if is_active else self.HANDLE_RADIUS
            painter.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF"), 2 if is_active else 1.2))
            painter.setBrush(accent)
            painter.drawEllipse(pt, r, r)
        painter.restore()

        # Floating coordinate tooltip for active node
        if active_idx is not None and 0 <= active_idx < len(pts):
            t, s = pts[active_idx]
            pt = self._data_to_pos(t, s)
            label = f"{t}°C, {s}%"
            fm = painter.fontMetrics()
            tw = fm.horizontalAdvance(label) + 10
            th = fm.height() + 6
            bx = min(rect.right() - tw - 2, max(rect.left() + 2, pt.x() - tw / 2))
            by = pt.y() - th - 10
            if by < rect.top() + 2:
                by = pt.y() + 10
            box = QtCore.QRectF(bx, by, tw, th)
            painter.setPen(QtGui.QPen(accent, 1))
            painter.setBrush(QtGui.QColor("#111111"))
            painter.drawRoundedRect(box, 3, 3)
            painter.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF")))
            painter.drawText(box, QtCore.Qt.AlignCenter, label)

        painter.end()


class FanCurveWidget(QtWidgets.QWidget):
    curveSettingsChanged = QtCore.Signal()
    manualSpeedChanged = QtCore.Signal()
    switchToCustomRequested = QtCore.Signal()

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._curves: Dict[str, FanCurve] = {
            "GPU": FanCurve(DEFAULT_CURVES["balanced"]),
            "CPU": FanCurve(DEFAULT_CURVES["balanced"]),
        }
        self._filters: Dict[str, HysteresisFilter] = {
            "GPU": HysteresisFilter(),
            "CPU": HysteresisFilter(),
        }
        self._last_temps: Dict[str, Optional[int]] = {"GPU": None, "CPU": None}
        self._loading: bool = False

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(18, 12, 18, 12)
        root.setSpacing(10)

        # 1. Page Header: title + clickable custom mode status indicator
        top_row = QtWidgets.QHBoxLayout()
        page_title = QtWidgets.QLabel("温控与风扇")
        page_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #F8FAFC;")

        self._custom_status_btn = QtWidgets.QPushButton("自定义模式已生效", self)
        self._custom_status_btn.setCursor(QtCore.Qt.PointingHandCursor)
        self._custom_status_btn.clicked.connect(self.switchToCustomRequested.emit)

        top_row.addWidget(page_title)
        top_row.addStretch(1)
        top_row.addWidget(self._custom_status_btn)
        root.addLayout(top_row)

        # Exclusive toggle group between Manual and Curve
        self._control_mode_group = QtWidgets.QButtonGroup(self)
        self._control_mode_group.setExclusive(True)
        switch_font = QtGui.QFont(self.font())
        switch_font.setBold(True)
        switch_font.setPointSize(10)
        self._manual_radio = ToggleSwitch("手动定义", self)
        self._manual_radio.setFont(switch_font)
        self._curve_radio = ToggleSwitch("曲线配置", self)
        self._curve_radio.setFont(switch_font)
        self._control_mode_group.addButton(self._manual_radio, 0)
        self._control_mode_group.addButton(self._curve_radio, 1)
        self._manual_radio.setChecked(True)

        # 2. Top Card: 手动定义 (Manual speed sliders)
        self._manual_card = QtWidgets.QFrame(self)
        self._manual_card.setObjectName("ModeOptionCard")
        manual_layout = QtWidgets.QVBoxLayout(self._manual_card)
        manual_layout.setContentsMargins(14, 10, 14, 10)
        manual_layout.setSpacing(8)

        manual_header = QtWidgets.QHBoxLayout()
        manual_hint = QtWidgets.QLabel("固定设置 CPU / GPU 风扇目标转速（0% - 100%）", self._manual_card)
        manual_hint.setStyleSheet("color: #94A3B8; font-size: 11px;")
        manual_header.addWidget(self._manual_radio)
        manual_header.addStretch(1)
        manual_header.addWidget(manual_hint)
        manual_layout.addLayout(manual_header)

        self._manual_debounce = QtCore.QTimer(self)
        self._manual_debounce.setInterval(500)
        self._manual_debounce.setSingleShot(True)
        self._manual_debounce.timeout.connect(self._emit_manual_speed_changed)

        self._manual_body = QtWidgets.QWidget(self._manual_card)
        manual_cols = QtWidgets.QHBoxLayout(self._manual_body)
        manual_cols.setContentsMargins(0, 2, 0, 0)
        manual_cols.setSpacing(14)

        self._cpu_slider, self._cpu_pct_label, cpu_col = self._build_manual_col("CPU", CPU_ACCENT)
        self._gpu_slider, self._gpu_pct_label, gpu_col = self._build_manual_col("GPU", GPU_ACCENT)
        manual_cols.addLayout(cpu_col, 1)
        manual_cols.addLayout(gpu_col, 1)
        manual_layout.addWidget(self._manual_body)
        root.addWidget(self._manual_card)

        # 3. Bottom Card: 曲线配置 (Smooth 4-point GPU + CPU curves)
        self._curve_card = QtWidgets.QFrame(self)
        self._curve_card.setObjectName("ModeOptionCard")
        curve_layout = QtWidgets.QVBoxLayout(self._curve_card)
        curve_layout.setContentsMargins(14, 10, 14, 10)
        curve_layout.setSpacing(8)

        curve_header = QtWidgets.QHBoxLayout()
        curve_header.setSpacing(6)
        curve_header.addWidget(self._curve_radio)
        curve_header.addStretch(1)

        preset_lbl = QtWidgets.QLabel("预设:", self._curve_card)
        preset_lbl.setStyleSheet("color: #94A3B8;")
        curve_header.addWidget(preset_lbl)
        self._preset_buttons: List[QtWidgets.QPushButton] = []
        for label, key, width in [
            ("电池", "battery_saver", 58),
            ("安静", "quiet", 58),
            ("平衡", "balanced", 58),
            ("性能", "performance", 58),
            ("G 模式", "g_mode", 68),
        ]:
            btn = QtWidgets.QPushButton(label, self._curve_card)
            btn.setFixedWidth(width)
            btn.clicked.connect(lambda _, k=key: self._apply_preset(k))
            self._preset_buttons.append(btn)
            curve_header.addWidget(btn)

        curve_header.addSpacing(8)
        hyst_lbl = QtWidgets.QLabel("迟滞平滑:", self._curve_card)
        hyst_lbl.setStyleSheet("color: #94A3B8;")
        curve_header.addWidget(hyst_lbl)
        self._hyst_combo = QtWidgets.QComboBox(self._curve_card)
        for label, deg in [("0 °C", 0), ("2 °C", 2), ("4 °C", 4)]:
            self._hyst_combo.addItem(label, deg)
        self._hyst_combo.setCurrentIndex(1)
        self._hyst_combo.currentIndexChanged.connect(self._on_settings_changed)
        curve_header.addWidget(self._hyst_combo)
        curve_layout.addLayout(curve_header)

        self._curve_body = QtWidgets.QWidget(self._curve_card)
        curve_body_layout = QtWidgets.QVBoxLayout(self._curve_body)
        curve_body_layout.setContentsMargins(0, 0, 0, 0)
        curve_body_layout.setSpacing(6)

        charts_row = QtWidgets.QHBoxLayout()
        charts_row.setSpacing(10)

        self._cpu_canvas = FanCurveCanvas(self._curve_body)
        self._cpu_canvas.curveChanged.connect(lambda: self._on_curve_edited("CPU"))
        self._cpu_readout = QtWidgets.QLabel("--°C → --%", self._curve_body)
        cpu_card = self._build_fan_card("CPU", CPU_ACCENT, self._cpu_readout, self._cpu_canvas)

        self._gpu_canvas = FanCurveCanvas(self._curve_body)
        self._gpu_canvas.curveChanged.connect(lambda: self._on_curve_edited("GPU"))
        self._gpu_readout = QtWidgets.QLabel("--°C → --%", self._curve_body)
        gpu_card = self._build_fan_card("GPU", GPU_ACCENT, self._gpu_readout, self._gpu_canvas)

        charts_row.addWidget(cpu_card, 1)
        charts_row.addWidget(gpu_card, 1)
        curve_body_layout.addLayout(charts_row, 1)

        hint_label = QtWidgets.QLabel("拖动节点调整平滑曲线（起点 0°C 与终点 100°C 仅可上下移动）", self._curve_body)
        hint_label.setStyleSheet("color: #94A3B8; font-size: 11px;")
        curve_body_layout.addWidget(hint_label)

        curve_layout.addWidget(self._curve_body, 1)
        root.addWidget(self._curve_card, 1)

        self._curve_radio.toggled.connect(self._on_control_mode_toggled)

        self.set_custom_mode_active(False, "平衡")
        self._sync_canvases()
        self._update_mode_visuals()

    def _build_manual_col(
        self,
        badge_text: str,
        accent: str,
    ) -> Tuple[QtWidgets.QSlider, QtWidgets.QLabel, QtWidgets.QHBoxLayout]:
        col = QtWidgets.QHBoxLayout()
        col.setSpacing(10)
        badge = _make_badge(badge_text, accent, self._manual_body)

        slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal, self._manual_body)
        slider.setMinimum(0)
        slider.setMaximum(100)
        slider.setTickInterval(20)
        slider.setTickPosition(QtWidgets.QSlider.TicksBelow)
        slider.setValue(50)

        pct_label = QtWidgets.QLabel("50%", self._manual_body)
        pct_label.setFixedWidth(44)
        pct_label.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        pct_label.setStyleSheet("color: #E2E8F0; font-weight: bold;")

        slider.valueChanged.connect(lambda val, lbl=pct_label: self._on_manual_slider_changed(lbl, val))

        col.addWidget(badge)
        col.addWidget(slider, 1)
        col.addWidget(pct_label)
        return slider, pct_label, col

    def _build_fan_card(
        self,
        badge_text: str,
        accent: str,
        readout_label: QtWidgets.QLabel,
        canvas: FanCurveCanvas,
    ) -> QtWidgets.QFrame:
        card = QtWidgets.QFrame(self._curve_body)
        card.setObjectName("InnerCard")
        layout = QtWidgets.QVBoxLayout(card)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        header = QtWidgets.QHBoxLayout()
        header.setSpacing(8)
        badge = _make_badge(badge_text, accent, card)
        title = QtWidgets.QLabel("风扇曲线", card)
        title.setStyleSheet("color: #CBD5E1; font-weight: bold; background: transparent;")
        readout_label.setStyleSheet(f"color: {accent}; font-weight: bold; background: transparent;")

        header.addWidget(badge)
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(readout_label)

        layout.addLayout(header)
        layout.addWidget(canvas, 1)
        return card

    def _on_manual_slider_changed(self, pct_label: QtWidgets.QLabel, val: int) -> None:
        pct_label.setText(f"{val}%")
        if not self._loading:
            self._manual_debounce.start()

    def _emit_manual_speed_changed(self) -> None:
        if not self._loading:
            self.manualSpeedChanged.emit()

    def _on_control_mode_toggled(self) -> None:
        self._update_mode_visuals()
        self._on_settings_changed()

    def _update_mode_visuals(self) -> None:
        is_curve = self._curve_radio.isChecked()
        self._manual_body.setEnabled(not is_curve)
        self._curve_body.setEnabled(is_curve)
        for btn in self._preset_buttons:
            btn.setEnabled(is_curve)
        self._hyst_combo.setEnabled(is_curve)

        self._manual_card.setProperty("selected", "false" if is_curve else "true")
        self._curve_card.setProperty("selected", "true" if is_curve else "false")
        for card in (self._manual_card, self._curve_card):
            style = card.style()
            if style is not None:
                style.unpolish(card)
                style.polish(card)
            card.update()

        pct_color = "#64748B" if is_curve else "#E2E8F0"
        self._gpu_pct_label.setStyleSheet(f"color: {pct_color}; font-weight: bold;")
        self._cpu_pct_label.setStyleSheet(f"color: {pct_color}; font-weight: bold;")

    def is_curve_enabled(self) -> bool:
        return self._curve_radio.isChecked()

    def set_custom_mode_active(self, is_custom: bool, mode_label: str) -> None:
        if is_custom:
            self._custom_status_btn.setText("自定义模式已生效")
            self._custom_status_btn.setStyleSheet(
                "QPushButton { background-color: rgba(168, 85, 247, 0.18); color: #D8B4FE; "
                "border: 1px solid #A855F7; border-radius: 6px; padding: 4px 12px; font-weight: bold; }"
            )
        else:
            self._custom_status_btn.setText(f"当前：{mode_label} 模式 · 点击启用自定义")
            self._custom_status_btn.setStyleSheet(
                "QPushButton { background-color: #1A2230; color: #CBD5E1; "
                "border: 1px solid #334155; border-radius: 6px; padding: 4px 12px; }"
                "QPushButton:hover { border-color: #00D8FF; color: #FFFFFF; background-color: #232E40; }"
            )

    def get_manual_speed(self, fan: str) -> int:
        slider = self._gpu_slider if fan.upper() == "GPU" else self._cpu_slider
        return slider.value()

    def set_manual_speed(self, fan: str, value: Optional[int]) -> None:
        slider = self._gpu_slider if fan.upper() == "GPU" else self._cpu_slider
        pct_label = self._gpu_pct_label if fan.upper() == "GPU" else self._cpu_pct_label
        if value is None:
            int_val = 50
        else:
            try:
                int_val = int(value)
            except (TypeError, ValueError):
                int_val = 50
        int_val = max(slider.minimum(), min(slider.maximum(), int_val))
        self._manual_debounce.stop()
        slider.blockSignals(True)
        slider.setValue(int_val)
        slider.blockSignals(False)
        pct_label.setText(f"{int_val}%")

    def hysteresis_c(self) -> int:
        data = self._hyst_combo.currentData()
        return int(data) if data is not None else 2

    def _sync_canvases(self) -> None:
        self._gpu_canvas.set_curve(self._curves["GPU"], GPU_ACCENT, self._last_temps["GPU"])
        self._cpu_canvas.set_curve(self._curves["CPU"], CPU_ACCENT, self._last_temps["CPU"])

    def _apply_preset(self, preset_key: str) -> None:
        pts = DEFAULT_CURVES.get(preset_key, DEFAULT_CURVES["balanced"])
        self._curves["GPU"] = FanCurve(pts)
        self._curves["CPU"] = FanCurve(pts)
        self.reset_filters()
        self._sync_canvases()
        self._on_settings_changed()

    def _on_curve_edited(self, fan_key: str) -> None:
        self._filters[fan_key].reset()
        self._on_settings_changed()

    def _on_settings_changed(self) -> None:
        if self._loading:
            return
        self.curveSettingsChanged.emit()

    def reset_filters(self) -> None:
        for f in self._filters.values():
            f.reset()

    def evaluate_targets(
        self,
        gpu_temp: Optional[int],
        cpu_temp: Optional[int],
        force: bool = False,
    ) -> Tuple[Optional[int], Optional[int]]:
        self._last_temps["GPU"] = gpu_temp
        self._last_temps["CPU"] = cpu_temp

        hyst = self.hysteresis_c()
        gpu_target = self._filters["GPU"].compute(self._curves["GPU"], gpu_temp, hyst, force=force)
        cpu_target = self._filters["CPU"].compute(self._curves["CPU"], cpu_temp, hyst, force=force)

        self._gpu_canvas.set_current_temp(gpu_temp)
        self._cpu_canvas.set_current_temp(cpu_temp)

        gpu_t_str = f"{gpu_temp}°C" if gpu_temp is not None else "--°C"
        gpu_s_str = f"{gpu_target}%" if gpu_target is not None else "--%"
        cpu_t_str = f"{cpu_temp}°C" if cpu_temp is not None else "--°C"
        cpu_s_str = f"{cpu_target}%" if cpu_target is not None else "--%"
        self._gpu_readout.setText(f"{gpu_t_str} → {gpu_s_str}")
        self._cpu_readout.setText(f"{cpu_t_str} → {cpu_s_str}")

        return (gpu_target, cpu_target)

    def load_settings(self, settings: QtCore.QSettings) -> None:
        self._loading = True
        try:
            enabled = str(settings.value("curve/enabled", "false")).lower() == "true"
            if enabled:
                self._curve_radio.setChecked(True)
            else:
                self._manual_radio.setChecked(True)

            hyst = int(settings.value("curve/hysteresis", 2))
            idx = self._hyst_combo.findData(hyst)
            self._hyst_combo.setCurrentIndex(idx if idx >= 0 else 1)

            gpu_str = str(settings.value("curve/gpu", ""))
            cpu_str = str(settings.value("curve/cpu", ""))
            self._curves["GPU"] = FanCurve.from_string(gpu_str, DEFAULT_CURVES["balanced"])
            self._curves["CPU"] = FanCurve.from_string(cpu_str, DEFAULT_CURVES["balanced"])
            self.reset_filters()
            self._sync_canvases()
            self._update_mode_visuals()
        finally:
            self._loading = False

    def save_settings(self, settings: QtCore.QSettings) -> None:
        settings.setValue("curve/enabled", self.is_curve_enabled())
        settings.setValue("curve/hysteresis", self.hysteresis_c())
        settings.setValue("curve/gpu", self._curves["GPU"].to_string())
        settings.setValue("curve/cpu", self._curves["CPU"].to_string())

    def reset_to_defaults(self) -> None:
        self._loading = True
        try:
            self._manual_radio.setChecked(True)
            self.set_manual_speed("GPU", 50)
            self.set_manual_speed("CPU", 50)
            idx = self._hyst_combo.findData(2)
            self._hyst_combo.setCurrentIndex(idx if idx >= 0 else 1)
            self._curves["GPU"] = FanCurve(DEFAULT_CURVES["balanced"])
            self._curves["CPU"] = FanCurve(DEFAULT_CURVES["balanced"])
            self.reset_filters()
            self._sync_canvases()
            self._update_mode_visuals()
        finally:
            self._loading = False
        self.curveSettingsChanged.emit()
