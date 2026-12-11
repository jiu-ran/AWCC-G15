from typing import Optional, Tuple
from PySide6 import QtCore, QtWidgets
from GUI.CircularGauge import CircularGauge


class ThermalUnitWidget(QtWidgets.QFrame):
    """Clean CPU/GPU card displaying Temperature (°C) and Fan Speed (%) ring gauges."""

    def __init__(
        self,
        parent: Optional[QtWidgets.QWidget],
        tempMinMax: Tuple[int, int],
        tempColorLimits: Optional[Tuple[int, int]],
        fanMinMax: Tuple[int, int],
        fanAccentColor: str = "#00B8F5",
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ThermalCard")

        self._fanMaxRPM = max(1, fanMinMax[1])
        self._lastRPM: int = 0
        self._explicitFanPct: Optional[int] = None

        self._unitLabel = QtWidgets.QLabel("UNIT", self)
        self._unitLabel.setStyleSheet(
            "color: #F1F5F9; font-size: 16px; font-weight: bold; background: transparent;"
        )

        self._titleLabel = QtWidgets.QLabel("正在检测型号...", self)
        self._titleLabel.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self._titleLabel.setToolTip("左键三击后按 Ctrl+C 复制")
        self._titleLabel.setStyleSheet("color: #94A3B8; font-size: 12px; background: transparent;")

        header = QtWidgets.QVBoxLayout()
        header.setSpacing(2)
        header.addWidget(self._unitLabel)
        header.addWidget(self._titleLabel)

        # Dual ring dials: Temperature & Fan Speed %
        self._tempGauge = CircularGauge(
            self,
            min_val=tempMinMax[0],
            max_val=tempMinMax[1],
            unit="°C",
            caption="温度",
            color_limits=tempColorLimits,
        )
        self._tempGauge.setSubText("核心温度")

        self._fanGauge = CircularGauge(
            self,
            min_val=0,
            max_val=100,
            unit="%",
            caption="风扇转速",
            accent_color=fanAccentColor,
        )
        self._fanGauge.setSubText("0 RPM")

        dials = QtWidgets.QHBoxLayout()
        dials.setSpacing(14)
        dials.addStretch(1)
        dials.addWidget(self._tempGauge)
        dials.addWidget(self._fanGauge)
        dials.addStretch(1)

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        root.addLayout(header)
        root.addLayout(dials)

    def setBadgeText(self, text: str, color: str = "#00B8F5") -> None:
        self._unitLabel.setText(text)

    def setTitle(self, title: str) -> None:
        short = title if len(title) <= 44 else title[:42] + "…"
        self._titleLabel.setText(short)
        self._titleLabel.setToolTip(f"{title}\n（左键三击后按 Ctrl+C 复制）")

    def setTemp(self, temp: int) -> None:
        self._tempGauge.setValue(temp)

    def getTemp(self) -> int:
        return self._tempGauge.value()

    def _updateFanGaugeValue(self) -> None:
        if self._explicitFanPct is not None and (self._explicitFanPct > 0 or self._lastRPM == 0):
            self._fanGauge.setValue(max(0, min(100, int(self._explicitFanPct))))
        elif self._lastRPM > 0:
            est = min(100, max(1, round(self._lastRPM / self._fanMaxRPM * 100)))
            self._fanGauge.setValue(est)
        else:
            self._fanGauge.setValue(0)

    def setFanRPM(self, rpm: int) -> None:
        self._lastRPM = max(0, int(rpm))
        self._fanGauge.setSubText(f"{self._lastRPM} RPM")
        self._updateFanGaugeValue()

    def setFanPercent(self, pct: Optional[int]) -> None:
        self._explicitFanPct = pct
        self._updateFanGaugeValue()
