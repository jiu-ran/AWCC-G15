import ctypes
import datetime
import math
import os
import subprocess
import sys
import tempfile
import time
from enum import Enum
from typing import Callable, List, Literal, Optional, Tuple

from PySide6 import QtCore, QtGui, QtNetwork, QtWidgets
from windows_toasts import Toast, ToastDisplayImage, ToastDuration, WindowsToaster

from Backend.AlienFXRGB import AlienFXRGB
from Backend.AWCCThermal import AWCCThermal, CannotInstAWCCWMI, NoAWCCWMIClass
from Backend.DetectHardware import DetectHardware
from GUI import HotKey
from GUI.AppColors import Colors
from GUI.FanCurveWidget import FanCurveWidget
from GUI.QRadioButtonSet import QRadioButtonSet
from GUI.RGBControlWidget import RGBControlWidget
from GUI.ThermalUnitWidget import ThermalUnitWidget
from GUI.ToggleSwitch import ToggleSwitch

GUI_ICON = 'icons/app_logo.png'
FALLBACK_ICON = 'icons/gaugeIcon.png'
SINGLE_INSTANCE_SERVER_NAME = 'AWCC_G15_SINGLE_INSTANCE'


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("sullAvailExtendedVirtual", ctypes.c_uint64),
    ]


def _read_physical_memory() -> Tuple[float, float, int]:
    """Return (used_gb, total_gb, percent) for system physical RAM."""
    stat = _MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
        total_b = max(1, int(stat.ullTotalPhys))
        avail_b = min(total_b, int(stat.ullAvailPhys))
        used_b = total_b - avail_b
        gib = 1024.0 ** 3
        return (used_b / gib, total_b / gib, int(stat.dwMemoryLoad))
    return (0.0, 16.0, 0)


def _trim_working_set() -> None:
    """Ask Windows to trim idle working-set pages when minimized to system tray."""
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetCurrentProcess()
        kernel32.SetProcessWorkingSetSize(handle, ctypes.c_size_t(-1), ctypes.c_size_t(-1))
    except Exception:
        pass


def resourcePath(relativePath: str = '.'):
    return os.path.join(sys._MEIPASS if hasattr(sys, '_MEIPASS') else os.path.abspath('.'), relativePath)


def _app_icon_path() -> str:
    p = resourcePath(GUI_ICON)
    if os.path.exists(p):
        return p
    return resourcePath(FALLBACK_ICON)


def autorunTask(action: Literal['add', 'remove']) -> int:
    taskXmlFilePath = resourcePath("tcc_g15_task.xml")
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    def _run_schtasks(args: List[str]) -> int:
        res = subprocess.run(
            ["schtasks"] + args,
            capture_output=True,
            text=True,
            creationflags=creationflags,
        )
        return res.returncode

    if action == 'add':
        exeFile = os.path.abspath(sys.argv[0])
        if not exeFile.lower().endswith('.exe'):
            return -100
        with open(taskXmlFilePath, 'r', encoding='utf-8') as f:
            xml = f.read()
        xml = xml.replace('<!--EXE_FILE_PATH-->', exeFile)
        tempXmlPath = os.path.join(tempfile.gettempdir(), "awcc_g15_task.xml")
        with open(tempXmlPath, 'w', encoding='utf-8') as f:
            f.write(xml)
        _run_schtasks(["/delete", "/tn", "TCC_G15", "/f"])
        return _run_schtasks(["/create", "/xml", tempXmlPath, "/tn", "TCC_G15"])
    else:
        return _run_schtasks(["/delete", "/tn", "TCC_G15", "/f"])


def isAutorunEnabled() -> bool:
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        res = subprocess.run(
            ["schtasks", "/query", "/tn", "TCC_G15"],
            capture_output=True,
            creationflags=creationflags,
        )
        return res.returncode == 0
    except Exception:
        return False


def _apply_dark_titlebar(hwnd: int) -> None:
    """Match Windows native titlebar, text, and window border to our dark #080C12 AWCC theme."""
    if not hwnd:
        return
    app = QtWidgets.QApplication.instance()
    if app is not None and app.platformName() == "offscreen":
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        dark_val = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (Win11 / Win10 1903+)
            dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(attr),
                ctypes.byref(dark_val),
                ctypes.sizeof(dark_val),
            )
        # Win11 Build 22000+ COLORREF (0x00BBGGRR): border=#1E293B, caption=#080C12, text=#E2E8F0
        for attr, colorref in ((34, 0x003B291E), (35, 0x00120C08), (36, 0x00F0E8E2)):
            c_val = ctypes.c_uint32(colorref)
            dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd),
                ctypes.c_uint(attr),
                ctypes.byref(c_val),
                ctypes.sizeof(c_val),
            )
    except Exception:
        pass


def alert(title: str, message: str, type: QtWidgets.QMessageBox.Icon = QtWidgets.QMessageBox.Icon.Information, *, message2: Optional[str] = None) -> None:
    msg = QtWidgets.QMessageBox(type, title, message)
    msg.setWindowIcon(QtGui.QIcon(_app_icon_path()))
    msg.setStyleSheet(getAppStylesheet())
    if message2:
        msg.setInformativeText(message2)
    msg.setStandardButtons(QtWidgets.QMessageBox.Ok)
    _apply_dark_titlebar(int(msg.winId()))
    msg.exec()


def confirm(title: str, message: str, options: Optional[Tuple[str, str]] = None, dontAskAgain: bool = False) -> Tuple[bool, Optional[bool]]:
    msg = QtWidgets.QMessageBox(
        QtWidgets.QMessageBox.Question,
        title,
        message,
        QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
    )
    msg.setWindowIcon(QtGui.QIcon(_app_icon_path()))
    msg.setStyleSheet(getAppStylesheet())

    if options is not None:
        msg.button(QtWidgets.QMessageBox.Yes).setText(options[0])
        msg.button(QtWidgets.QMessageBox.No).setText(options[1])

    cbDontAskAgain = None
    if dontAskAgain:
        cbDontAskAgain = ToggleSwitch('不再提示', msg)
        msg.setCheckBox(cbDontAskAgain)

    _apply_dark_titlebar(int(msg.winId()))
    return (msg.exec_() == QtWidgets.QMessageBox.Yes, cbDontAskAgain is not None and cbDontAskAgain.isChecked() or None)


class QPeriodic:
    def __init__(self, parent: QtCore.QObject, periodMs: int, callback: Callable) -> None:
        self._tmr = QtCore.QTimer(parent)
        self._tmr.setInterval(periodMs)
        self._tmr.setSingleShot(False)
        self._tmr.timeout.connect(callback)

    def start(self):
        self._tmr.start()

    def stop(self):
        self._tmr.stop()

    def interval(self) -> int:
        return self._tmr.interval()

    def setInterval(self, periodMs: int) -> None:
        if self._tmr.interval() != periodMs:
            self._tmr.setInterval(periodMs)


class ThermalMode(Enum):
    BatterySaver = 'BatterySaver'
    Quiet = 'Quiet'
    Balanced = 'Balanced'
    Performance = 'Performance'
    Custom = 'Custom'
    G_Mode = 'G_Mode'


THERMAL_MODE_LABELS = {
    ThermalMode.BatterySaver.value: '电池',
    ThermalMode.Quiet.value: '安静',
    ThermalMode.Balanced.value: '平衡',
    ThermalMode.Performance.value: '性能',
    ThermalMode.Custom.value: '自定义',
    ThermalMode.G_Mode.value: 'G 模式',
}

THERMAL_MODE_OPTIONS = [
    ('电池', ThermalMode.BatterySaver.value, '#00B8F5', '🔋'),
    ('安静', ThermalMode.Quiet.value, '#00B8F5', '🍃'),
    ('平衡', ThermalMode.Balanced.value, '#00B8F5', '⚖'),
    ('性能', ThermalMode.Performance.value, '#00B8F5', '⚡'),
    ('自定义', ThermalMode.Custom.value, '#00B8F5', '⚙'),
    ('G 模式', ThermalMode.G_Mode.value, '#F97316', 'G'),
]

THERMAL_MODE_COLORS = {opt[1]: opt[2] for opt in THERMAL_MODE_OPTIONS}


class SettingsKey(Enum):
    Mode = "app/mode"
    CPUFanSpeed = "app/fan/cpu/speed"
    CPUThresholdTemp = "app/fan/cpu/threshold_temp"
    GPUFanSpeed = "app/fan/gpu/speed"
    GPUThresholdTemp = "app/fan/gpu/threshold_temp"
    FailSafeIsOnFlag = "app/failsafe_is_on_flag"
    MinimizeOnCloseFlag = "app/minimize_on_close_flag"
    HideTrayOnBg = "app/hide_tray_on_bg"
    AutorunHideTray = "app/autorun_hide_tray"
    LightweightBg = "app/lightweight_bg"


def errorExit(message: str, message2: Optional[str] = None) -> None:
    if not QtWidgets.QApplication.instance():
        QtWidgets.QApplication([])
    alert("错误", message, QtWidgets.QMessageBox.Icon.Critical, message2=message2)
    sys.exit(1)


class _SidebarNavButton(QtWidgets.QPushButton):
    """Left sidebar nav item with custom vector icon (avoids broken Unicode symbols)."""

    def __init__(self, page_idx: int, label: str, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self._page_idx = page_idx
        self._label = label
        self._hovered = False
        self.setCheckable(True)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setFixedHeight(44)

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
        rect = QtCore.QRectF(self.rect())
        if active:
            painter.fillRect(rect, QtGui.QColor("#162233"))
            painter.fillRect(QtCore.QRectF(0.0, 0.0, 3.0, rect.height()), QtGui.QColor("#00B8F5"))
        elif self._hovered:
            painter.fillRect(rect, QtGui.QColor("#111824"))

        ic_col = QtGui.QColor("#00B8F5") if active else (QtGui.QColor("#E2E8F0") if self._hovered else QtGui.QColor("#64748B"))
        cx = 26.0
        cy = rect.center().y()
        painter.setPen(QtGui.QPen(ic_col, 1.5, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap))
        painter.setBrush(QtCore.Qt.NoBrush)

        if self._page_idx == 0:
            # Dashboard 4-square / gauge glyph
            painter.drawRoundedRect(QtCore.QRectF(cx - 7.0, cy - 7.0, 6.0, 6.0), 1.2, 1.2)
            painter.drawRoundedRect(QtCore.QRectF(cx + 1.0, cy - 7.0, 6.0, 6.0), 1.2, 1.2)
            painter.drawRoundedRect(QtCore.QRectF(cx - 7.0, cy + 1.0, 6.0, 6.0), 1.2, 1.2)
            painter.drawRoundedRect(QtCore.QRectF(cx + 1.0, cy + 1.0, 6.0, 6.0), 1.2, 1.2)
        elif self._page_idx == 1:
            # Fan curve / speedometer arc
            painter.drawArc(QtCore.QRectF(cx - 7.5, cy - 6.5, 15.0, 15.0), -20 * 16, 220 * 16)
            painter.drawLine(QtCore.QPointF(cx, cy + 1.5), QtCore.QPointF(cx + 4.5, cy - 3.5))
            painter.setBrush(ic_col)
            painter.drawEllipse(QtCore.QPointF(cx, cy + 1.5), 1.6, 1.6)
        elif self._page_idx == 2:
            # Keyboard icon
            painter.drawRoundedRect(QtCore.QRectF(cx - 8.5, cy - 5.5, 17.0, 11.0), 2.0, 2.0)
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(ic_col)
            for ry in (-2.0, 2.0):
                for rx in (-5.0, -1.7, 1.6, 4.9):
                    painter.drawEllipse(QtCore.QPointF(cx + rx, cy + ry), 1.0, 1.0)
        else:
            # Gear icon for System Settings
            painter.drawEllipse(QtCore.QPointF(cx, cy), 4.6, 4.6)
            painter.drawEllipse(QtCore.QPointF(cx, cy), 1.8, 1.8)
            for i in range(8):
                ang = i * math.pi / 4.0
                p1 = QtCore.QPointF(cx + math.cos(ang) * 5.3, cy + math.sin(ang) * 5.3)
                p2 = QtCore.QPointF(cx + math.cos(ang) * 7.5, cy + math.sin(ang) * 7.5)
                painter.drawLine(p1, p2)

        font = QtGui.QFont(painter.font())
        font.setPointSize(9.8)
        font.setBold(active)
        painter.setFont(font)
        text_col = QtGui.QColor("#FFFFFF") if active else (QtGui.QColor("#E2E8F0") if self._hovered else QtGui.QColor("#94A3B8"))
        painter.setPen(text_col)
        painter.drawText(QtCore.QRectF(42.0, 0.0, rect.width() - 48.0, rect.height()), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, self._label)
        painter.end()


class TCC_GUI(QtWidgets.QWidget):
    TEMP_UPD_PERIOD_MS = 1000
    TEMP_UPD_PERIOD_BG_MS = 3000
    FAILSAFE_CPU_TEMP = 95
    FAILSAFE_GPU_TEMP = 85
    FAILSAFE_TRIGGER_DELAY_SEC = 8
    FAILSAFE_RESET_AFTER_TEMP_IS_OK_FOR_SEC = 60
    APP_NAME = "AWCC · Dell G15 5530 控制中心"
    APP_VERSION = "2.1.2"
    APP_DESCRIPTION = "开源的 Alienware Command Center 轻量替代工具（散热、风扇、G 模式与 4 区 RGB 灯光）"
    APP_URL = "github.com/AlexIII/tcc-g15"

    # Green to Yellow and Yellow to Red thresholds
    GPU_COLOR_LIMITS = (72, 85)
    CPU_COLOR_LIMITS = (85, 95)

    _failsafeTempIsHighTs = 0
    _failsafeTempIsHighStartTs: Optional[int] = None
    _failsafeTrippedPrevModeStr: Optional[str] = None
    _failsafeOn = True
    _minimizeOnClose = True
    _hideTrayOnBg = True
    _autorunHideTray = True
    _lightweightBg = True
    _prevSavedSettingsValues: list = []

    _gModeKeySignal = QtCore.Signal()
    _gModeKeyPrevModeStr: Optional[str] = None

    _toaster = WindowsToaster("Dell G15 控制中心")
    _modeSwitch: QRadioButtonSet

    def __init__(self, awcc: AWCCThermal, detect_hw: bool = True):
        super().__init__()
        self._initializing = True
        self._updateGaugesTask: Optional[QPeriodic] = None
        self._updateAppState: Optional[Callable[[], None]] = None
        self._instanceServer: Optional[QtNetwork.QLocalServer] = None
        self._lastTemps: Tuple[Optional[int], Optional[int]] = (None, None)
        self._awcc = awcc
        self._rgb = AlienFXRGB()

        self.settings = QtCore.QSettings(self.APP_URL, "AWCC")
        print(f'Settings location: {self.settings.fileName()}')

        # Set main window props
        self.setMinimumSize(960, 620)
        self.resize(1060, 660)
        self.setWindowFlags(QtCore.Qt.Window | QtCore.Qt.WindowMinimizeButtonHint | QtCore.Qt.WindowCloseButtonHint)
        self.setWindowIcon(QtGui.QIcon(_app_icon_path()))

        # Set up tray icon with native exclusive checkmarks
        self.trayIcon = QtGui.QIcon(_app_icon_path())
        menu = QtWidgets.QMenu()
        menu.addSection("散热模式")
        self._trayModeGroup = QtGui.QActionGroup(menu)
        self._trayModeGroup.setExclusive(True)
        self._trayMenuModeSwitch: dict[str, QtGui.QAction] = {}
        for m in ThermalMode:
            modeAction = menu.addAction(THERMAL_MODE_LABELS[m.value])
            modeAction.setCheckable(True)
            modeAction.triggered.connect(lambda _chk=False, m_value=m.value: self._modeSwitch.setChecked(m_value))
            self._trayModeGroup.addAction(modeAction)
            self._trayMenuModeSwitch[m.value] = modeAction

        menu.addSeparator()
        showAction = menu.addAction("显示主界面")
        showAction.triggered.connect(self._restoreWindow)
        settingsAction = menu.addAction("系统设置")
        settingsAction.triggered.connect(self._openSettingsPage)
        menu.addSeparator()
        exitAction = menu.addAction("退出")
        exitAction.triggered.connect(self.onExit)

        tray = QtWidgets.QSystemTrayIcon(self)
        tray.setIcon(self.trayIcon)
        tray.setContextMenu(menu)
        tray.show()
        self._tray = tray

        def onTrayIconActivated(trigger):
            if trigger == QtWidgets.QSystemTrayIcon.ActivationReason.DoubleClick:
                self._restoreWindow()

        tray.activated.connect(onTrayIconActivated)

        self.setObjectName('QMainWindow')
        self.setWindowTitle(self.APP_NAME)

        # --- Dashboard Band 1: CPU (left) & GPU (right) Temperature + Fan % ---
        self._thermalCPU = ThermalUnitWidget(
            self,
            tempMinMax=(0, 105),
            tempColorLimits=self.CPU_COLOR_LIMITS,
            fanMinMax=(0, 5500),
            fanAccentColor="#00B8F5",
        )
        self._thermalCPU.setBadgeText("CPU")

        self._thermalGPU = ThermalUnitWidget(
            self,
            tempMinMax=(0, 95),
            tempColorLimits=self.GPU_COLOR_LIMITS,
            fanMinMax=(0, 5500),
            fanAccentColor="#F97316",
        )
        self._thermalGPU.setBadgeText("GPU")

        if detect_hw:
            class DetectCpuGpuModelsWorker(QtCore.QObject):
                finished = QtCore.Signal(str, str)

                def __init__(self, parent: QtCore.QObject, on_result: Callable[[Optional[str], Optional[str]], None]) -> None:
                    super().__init__()
                    self._t = QtCore.QThread(parent)
                    self.moveToThread(self._t)
                    self.finished.connect(self._t.quit)
                    self.finished.connect(on_result)
                    self._t.started.connect(self._task)
                    self._t.start()

                def _task(self):
                    print("DetectCpuGpuModelsWorker: started")
                    d = DetectHardware()
                    gpuModel = d.getHardwareName(d.GPUFanIdx)
                    cpuModel = d.getHardwareName(d.CPUFanIdx)
                    print(f"DetectCpuGpuModelsWorker: finished: {gpuModel}, {cpuModel}")
                    self.finished.emit(gpuModel, cpuModel)

                def start(self):
                    self._t.start()

            detect = DetectCpuGpuModelsWorker(self, self.updateGaugeTitles)
            detect.start()

        lTherm = QtWidgets.QHBoxLayout()
        lTherm.setSpacing(12)
        lTherm.addWidget(self._thermalCPU)
        lTherm.addWidget(self._thermalGPU)

        # --- Dashboard Band 2: Unified 6-Mode Card directly below CPU/GPU ---
        self._modeSwitch = QRadioButtonSet(None, None, THERMAL_MODE_OPTIONS)
        modeCard = QtWidgets.QFrame()
        modeCard.setObjectName("SectionCard")
        modeCardLayout = QtWidgets.QVBoxLayout(modeCard)
        modeCardLayout.setContentsMargins(16, 12, 16, 14)
        modeCardLayout.setSpacing(10)
        modeTitle = QtWidgets.QLabel("散热模式")
        modeTitle.setStyleSheet("color: #F1F5F9; font-size: 14px; font-weight: bold; background: transparent;")
        modeCardLayout.addWidget(modeTitle)
        modeCardLayout.addWidget(self._modeSwitch)

        # --- Dashboard Band 3: Physical Memory Utilization Card ---
        memCard = QtWidgets.QFrame()
        memCard.setObjectName("SectionCard")
        memLayout = QtWidgets.QVBoxLayout(memCard)
        memLayout.setContentsMargins(16, 12, 16, 14)
        memLayout.setSpacing(8)

        memTitle = QtWidgets.QLabel("内存利用率")
        memTitle.setStyleSheet("color: #F1F5F9; font-size: 14px; font-weight: bold; background: transparent;")
        memLayout.addWidget(memTitle)

        memStatsRow = QtWidgets.QHBoxLayout()
        self._memPctLabel = QtWidgets.QLabel("0%")
        self._memPctLabel.setStyleSheet("color: #F8FAFC; font-size: 26px; font-weight: bold; background: transparent;")

        memDetailCol = QtWidgets.QVBoxLayout()
        memDetailCol.setSpacing(2)
        memDetailCol.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self._memGbLabel = QtWidgets.QLabel("0.0 / 16.0 GB")
        self._memGbLabel.setAlignment(QtCore.Qt.AlignRight)
        self._memGbLabel.setStyleSheet("color: #94A3B8; font-size: 12.5px; background: transparent;")
        memSubLbl = QtWidgets.QLabel("物理内存使用率")
        memSubLbl.setAlignment(QtCore.Qt.AlignRight)
        memSubLbl.setStyleSheet("color: #64748B; font-size: 11px; background: transparent;")
        memDetailCol.addWidget(self._memGbLabel)
        memDetailCol.addWidget(memSubLbl)

        memStatsRow.addWidget(self._memPctLabel)
        memStatsRow.addStretch(1)
        memStatsRow.addLayout(memDetailCol)
        memLayout.addLayout(memStatsRow)

        self._memBar = QtWidgets.QProgressBar()
        self._memBar.setRange(0, 100)
        self._memBar.setValue(0)
        self._memBar.setTextVisible(False)
        self._memBar.setFixedHeight(8)
        self._memBar.setStyleSheet(
            "QProgressBar { background-color: #1C2532; border: none; border-radius: 4px; }"
            "QProgressBar::chunk { background-color: #22C55E; border-radius: 4px; }"
        )
        memLayout.addWidget(self._memBar)

        # Page 0: Simplified 3-Band Dashboard
        dashHeader = QtWidgets.QHBoxLayout()
        dashTitle = QtWidgets.QLabel("性能仪表盘")
        dashTitle.setStyleSheet("font-size: 17px; font-weight: bold; color: #F8FAFC;")
        self._modeBadge = QtWidgets.QLabel("平衡")
        self._modeBadge.setAlignment(QtCore.Qt.AlignCenter)
        dashHeader.addWidget(dashTitle)
        dashHeader.addSpacing(10)
        dashHeader.addWidget(self._modeBadge)
        dashHeader.addStretch(1)

        dashboardPage = QtWidgets.QWidget()
        dashLayout = QtWidgets.QVBoxLayout(dashboardPage)
        dashLayout.setSpacing(14)
        dashLayout.setContentsMargins(18, 14, 18, 14)
        dashLayout.addLayout(dashHeader)
        dashLayout.addLayout(lTherm)
        dashLayout.addWidget(modeCard)
        dashLayout.addWidget(memCard)
        dashLayout.addStretch(1)

        # Fail-safe overheat protection card (placed neatly at bottom of Curves page)
        failsafeIndicator = QtWidgets.QLabel()
        failsafeStatusText = QtWidgets.QLabel("已开启")
        failsafeStatusText.setStyleSheet("color: #00B8F5; background: transparent;")

        def updFailsafeIndicator() -> None:
            color = Colors.GREEN.value if self._failsafeOn else Colors.DARK_GREY.value
            msg = "高温保护已开启"
            short = "已开启" if self._failsafeOn else "已关闭"
            text_c = "#00B8F5" if self._failsafeOn else "#64748B"
            if self._failsafeTempIsHighTs > 0:
                color = Colors.YELLOW.value
                timeStr = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(self._failsafeTempIsHighTs))
                msg = f"上次触发高温时间: {timeStr}"
                short = "曾触发"
                text_c = Colors.YELLOW.value
                if self._failsafeTrippedPrevModeStr is not None:
                    color = Colors.RED.value
                    short = "已触发"
                    text_c = Colors.RED.value

            failsafeIndicator.setStyleSheet(
                f"QLabel {{ min-height: 12px; min-width: 12px; max-height: 12px; max-width: 12px; "
                f"border: 1px solid #475569; border-radius: 6px; background: {color}; }}"
            )
            failsafeIndicator.setToolTip(msg)
            failsafeStatusText.setText(short)
            failsafeStatusText.setStyleSheet(f"color: {text_c}; font-size: 11.5px; background: transparent;")
            failsafeStatusText.setToolTip(msg)

        updFailsafeIndicator()

        self._limitTempGPU = QtWidgets.QComboBox()
        self._limitTempGPU.addItems([str(v) for v in range(50, 101)])
        self._limitTempGPU.setToolTip("GPU 高温保护阈值 (°C)")
        self._limitTempCPU = QtWidgets.QComboBox()
        self._limitTempCPU.addItems([str(v) for v in range(50, 101)])
        self._limitTempCPU.setToolTip("CPU 高温保护阈值 (°C)")
        for combo in (self._limitTempGPU, self._limitTempCPU):
            combo.setMaxVisibleItems(8)
            combo.setFixedWidth(74)
            popup_win = combo.view().window()
            popup_win.setWindowFlags(
                QtCore.Qt.Popup | QtCore.Qt.FramelessWindowHint | QtCore.Qt.NoDropShadowWindowHint
            )
            popup_win.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)

        def onLimitGPUChange():
            val = self._limitTempGPU.currentText()
            if val.isdigit():
                self.FAILSAFE_GPU_TEMP = int(val)
                if not self._initializing:
                    self._saveAppSettings()

        self._limitTempGPU.currentIndexChanged.connect(onLimitGPUChange)

        def onLimitCPUChange():
            val = self._limitTempCPU.currentText()
            if val.isdigit():
                self.FAILSAFE_CPU_TEMP = int(val)
                if not self._initializing:
                    self._saveAppSettings()

        self._limitTempCPU.currentIndexChanged.connect(onLimitCPUChange)

        self._failsafeCB = ToggleSwitch("高温保护 (自动切换 G 模式)")
        self._failsafeCB.setToolTip(
            f"当 GPU 温度达到 {self.FAILSAFE_GPU_TEMP}°C 或 CPU 温度达到 {self.FAILSAFE_CPU_TEMP}°C 时自动切换至 G 模式"
        )

        def onFailsafeCB():
            self._failsafeOn = self._failsafeCB.isChecked()
            self._failsafeTempIsHighTs = 0
            self._failsafeTrippedPrevModeStr = None
            self._failsafeTempIsHighStartTs = None
            updFailsafeIndicator()
            if not self._initializing:
                self._saveAppSettings()
                self._syncPollingInterval()

        self._failsafeCB.toggled.connect(onFailsafeCB)
        self._failsafeCB.setChecked(self._failsafeOn)

        failsafeCard = QtWidgets.QFrame()
        failsafeCard.setObjectName("SectionCard")
        failsafeBox = QtWidgets.QHBoxLayout(failsafeCard)
        failsafeBox.setContentsMargins(14, 8, 14, 8)
        failsafeBox.setSpacing(8)
        failsafeBox.addWidget(self._failsafeCB)
        failsafeBox.addWidget(failsafeIndicator)
        failsafeBox.addWidget(failsafeStatusText)
        failsafeBox.addStretch(1)
        cpuLimLbl = QtWidgets.QLabel("CPU 阈值 (°C)")
        cpuLimLbl.setStyleSheet("color: #94A3B8; background: transparent;")
        gpuLimLbl = QtWidgets.QLabel("GPU 阈值 (°C)")
        gpuLimLbl.setStyleSheet("color: #94A3B8; background: transparent;")
        failsafeBox.addWidget(cpuLimLbl)
        failsafeBox.addWidget(self._limitTempCPU)
        failsafeBox.addSpacing(8)
        failsafeBox.addWidget(gpuLimLbl)
        failsafeBox.addWidget(self._limitTempGPU)

        # Page 1: Fan Curves + Failsafe Bar
        self._fanCurveWidget = FanCurveWidget(self)
        curvesContainer = QtWidgets.QWidget()
        curvesLayout = QtWidgets.QVBoxLayout(curvesContainer)
        curvesLayout.setContentsMargins(0, 0, 14, 12)
        curvesLayout.setSpacing(8)
        curvesLayout.addWidget(self._fanCurveWidget, 1)
        failsafeWrap = QtWidgets.QHBoxLayout()
        failsafeWrap.setContentsMargins(14, 0, 0, 0)
        failsafeWrap.addWidget(failsafeCard)
        curvesLayout.addLayout(failsafeWrap)

        # Page 2: AlienFX 4-Zone RGB Page
        self._rgbWidget = RGBControlWidget(self, self._rgb)
        self._rgbWidget.settingsApplied.connect(lambda: self._rgbWidget.save_settings(self.settings))

        # Page 3: System Settings Page
        settingsPage = QtWidgets.QWidget()
        settingsLayout = QtWidgets.QVBoxLayout(settingsPage)
        settingsLayout.setContentsMargins(18, 12, 18, 14)
        settingsLayout.setSpacing(10)

        settingsTitle = QtWidgets.QLabel("系统设置")
        settingsTitle.setStyleSheet("font-size: 18px; font-weight: bold; color: #F8FAFC;")
        settingsLayout.addWidget(settingsTitle)

        def _make_settings_row(
            parent_widget: QtWidgets.QWidget,
            title_text: str,
            desc_text: str,
            right_widget: QtWidgets.QWidget,
        ) -> QtWidgets.QHBoxLayout:
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(12)
            text_col = QtWidgets.QVBoxLayout()
            text_col.setSpacing(2)
            t_lbl = QtWidgets.QLabel(title_text, parent_widget)
            t_lbl.setStyleSheet(
                "QLabel { color: #E2E8F0; font-size: 13px; font-weight: bold; background: transparent; }"
                "QLabel:disabled { color: #475569; }"
            )
            d_lbl = QtWidgets.QLabel(desc_text, parent_widget)
            d_lbl.setStyleSheet(
                "QLabel { color: #94A3B8; font-size: 11px; background: transparent; }"
                "QLabel:disabled { color: #3B4758; }"
            )
            text_col.addWidget(t_lbl)
            text_col.addWidget(d_lbl)
            row.addLayout(text_col, 1)
            row.addWidget(right_widget)
            return row

        def _make_divider(parent_widget: QtWidgets.QWidget) -> QtWidgets.QFrame:
            line = QtWidgets.QFrame(parent_widget)
            line.setFixedHeight(1)
            line.setStyleSheet("background-color: #1E293B; border: none;")
            return line

        def _make_sub_group(parent_card: QtWidgets.QFrame) -> Tuple[QtWidgets.QFrame, QtWidgets.QVBoxLayout]:
            box = QtWidgets.QFrame(parent_card)
            box.setObjectName("SubSettingsGroup")
            box.setStyleSheet(
                "QFrame#SubSettingsGroup { background: transparent; border: none; "
                "border-left: 2px solid #243247; margin-left: 6px; }"
            )
            lay = QtWidgets.QVBoxLayout(box)
            lay.setContentsMargins(14, 4, 0, 4)
            lay.setSpacing(8)
            return box, lay

        # Card 1: 后台运行与托盘图标 (Master switch -> 2 dependent child options)
        trayCard = QtWidgets.QFrame()
        trayCard.setObjectName("SectionCard")
        trayCardLayout = QtWidgets.QVBoxLayout(trayCard)
        trayCardLayout.setContentsMargins(16, 12, 16, 12)
        trayCardLayout.setSpacing(10)

        trayHdrRow = QtWidgets.QHBoxLayout()
        trayCardHdr = QtWidgets.QLabel("后台运行与托盘图标", trayCard)
        trayCardHdr.setStyleSheet("color: #00B8F5; font-size: 12px; font-weight: bold; background: transparent;")
        self._hideNowBtn = QtWidgets.QPushButton("立即转入后台", trayCard)
        self._hideNowBtn.setCursor(QtCore.Qt.PointingHandCursor)
        self._hideNowBtn.setFixedWidth(120)
        self._hideNowBtn.clicked.connect(self.hide)
        trayHdrRow.addWidget(trayCardHdr)
        trayHdrRow.addStretch(1)
        trayHdrRow.addWidget(self._hideNowBtn)
        trayCardLayout.addLayout(trayHdrRow)

        self._minimizeOnCloseCB = ToggleSwitch("", trayCard)
        self._minimizeOnCloseCB.setChecked(self._minimizeOnClose)
        trayCardLayout.addLayout(_make_settings_row(
            trayCard,
            "关闭窗口时转入后台运行",
            "开启后点击右上角 × 不会退出程序，而是隐藏主窗口并在后台继续维持温控与曲线；关闭则点击 × 直接退出",
            self._minimizeOnCloseCB,
        ))

        self._bgSubGroup, bgSubLayout = _make_sub_group(trayCard)

        self._hideTrayOnBgCB = ToggleSwitch("", self._bgSubGroup)
        self._hideTrayOnBgCB.setChecked(self._hideTrayOnBg)
        bgSubLayout.addLayout(_make_settings_row(
            self._bgSubGroup,
            "后台运行时隐藏托盘图标",
            "关闭窗口转入后台时同步隐藏右下角系统托盘图标；需要查看或调节时直接再次双击运行程序即可唤出",
            self._hideTrayOnBgCB,
        ))
        bgSubLayout.addWidget(_make_divider(self._bgSubGroup))

        self._lightweightBgCB = ToggleSwitch("", self._bgSubGroup)
        self._lightweightBgCB.setChecked(self._lightweightBg)
        bgSubLayout.addLayout(_make_settings_row(
            self._bgSubGroup,
            "后台轻量优化（降频与内存回收）",
            "隐藏到后台且未运行自定义曲线时，将温度轮询放宽至 3 秒并自动释放闲置物理内存",
            self._lightweightBgCB,
        ))
        trayCardLayout.addWidget(self._bgSubGroup)
        settingsLayout.addWidget(trayCard)

        # Card 2: 开机自启 (Master switch -> Autorun hide tray child option)
        startupCard = QtWidgets.QFrame()
        startupCard.setObjectName("SectionCard")
        startupCardLayout = QtWidgets.QVBoxLayout(startupCard)
        startupCardLayout.setContentsMargins(16, 12, 16, 12)
        startupCardLayout.setSpacing(10)

        startupCardHdr = QtWidgets.QLabel("开机自启", startupCard)
        startupCardHdr.setStyleSheet("color: #00B8F5; font-size: 12px; font-weight: bold; background: transparent;")
        startupCardLayout.addWidget(startupCardHdr)

        self._autorunCB = ToggleSwitch("", startupCard)
        autorunInitial = isAutorunEnabled() if detect_hw else False
        self._autorunCB.setChecked(autorunInitial)
        self._autorunDesc = QtWidgets.QLabel(
            f"通过 Windows 计划任务以管理员权限随系统静默启动（当前状态：{'已开启' if autorunInitial else '未开启'}）",
            startupCard,
        )
        self._autorunDesc.setStyleSheet("color: #94A3B8; font-size: 11px; background: transparent;")

        autorunRow = QtWidgets.QHBoxLayout()
        autorunRow.setSpacing(12)
        autorunTextCol = QtWidgets.QVBoxLayout()
        autorunTextCol.setSpacing(2)
        autorunTitle = QtWidgets.QLabel("开机自动启动", startupCard)
        autorunTitle.setStyleSheet("color: #E2E8F0; font-size: 13px; font-weight: bold; background: transparent;")
        autorunTextCol.addWidget(autorunTitle)
        autorunTextCol.addWidget(self._autorunDesc)
        autorunRow.addLayout(autorunTextCol, 1)
        autorunRow.addWidget(self._autorunCB)
        startupCardLayout.addLayout(autorunRow)

        self._autorunSubGroup, autorunSubLayout = _make_sub_group(startupCard)
        self._autorunHideTrayCB = ToggleSwitch("", self._autorunSubGroup)
        self._autorunHideTrayCB.setChecked(self._autorunHideTray)
        autorunSubLayout.addLayout(_make_settings_row(
            self._autorunSubGroup,
            "开机自启时隐藏托盘图标",
            "默认开启：开机自启后不弹主界面也不显示右下角托盘图标，完全无感运行；需要时直接双击程序唤出",
            self._autorunHideTrayCB,
        ))
        startupCardLayout.addWidget(self._autorunSubGroup)
        settingsLayout.addWidget(startupCard)

        def _sync_settings_deps() -> None:
            self._bgSubGroup.setEnabled(self._minimizeOnClose)
            self._hideNowBtn.setEnabled(self._minimizeOnClose)
            self._autorunSubGroup.setEnabled(self._autorunCB.isChecked())

        self._syncSettingsDeps = _sync_settings_deps

        def _on_minimize_on_close_toggled(checked: bool) -> None:
            self._minimizeOnClose = checked
            _sync_settings_deps()
            if not self._initializing:
                self._saveAppSettings()
                self._syncPollingInterval()

        def _on_bg_sub_changed() -> None:
            self._hideTrayOnBg = self._hideTrayOnBgCB.isChecked()
            self._lightweightBg = self._lightweightBgCB.isChecked()
            if not self._initializing:
                self._saveAppSettings()
                self._syncPollingInterval()

        def _on_autorun_toggled(checked: bool) -> None:
            if self._initializing:
                _sync_settings_deps()
                return
            action: Literal['add', 'remove'] = 'add' if checked else 'remove'
            err = autorunTask(action)
            if err == -100:
                self._autorunCB.blockSignals(True)
                self._autorunCB.setChecked(False)
                self._autorunCB.blockSignals(False)
                _sync_settings_deps()
                alert("无法开启开机自启", "当前以源码方式运行，请使用打包后的 AWCC-G15.exe 开启开机自启。", QtWidgets.QMessageBox.Icon.Warning)
                return
            if err != 0 and action == 'add':
                self._autorunCB.blockSignals(True)
                self._autorunCB.setChecked(False)
                self._autorunCB.blockSignals(False)
                _sync_settings_deps()
                alert("错误", f"设置开机自启失败，错误码={err}", QtWidgets.QMessageBox.Icon.Critical)
                return
            enabled_now = isAutorunEnabled() if action == 'add' else False
            self._autorunDesc.setText(
                f"通过 Windows 计划任务以管理员权限随系统静默启动（当前状态：{'已开启' if enabled_now else '未开启'}）"
            )
            _sync_settings_deps()

        def _on_autorun_hide_tray_toggled(checked: bool) -> None:
            self._autorunHideTray = checked
            if not self._initializing:
                self._saveAppSettings()

        self._minimizeOnCloseCB.toggled.connect(_on_minimize_on_close_toggled)
        self._hideTrayOnBgCB.toggled.connect(lambda _: _on_bg_sub_changed())
        self._lightweightBgCB.toggled.connect(lambda _: _on_bg_sub_changed())
        self._autorunCB.toggled.connect(_on_autorun_toggled)
        self._autorunHideTrayCB.toggled.connect(_on_autorun_hide_tray_toggled)

        # Card 3: 维护与退出
        maintCard = QtWidgets.QFrame()
        maintCard.setObjectName("SectionCard")
        maintCardLayout = QtWidgets.QVBoxLayout(maintCard)
        maintCardLayout.setContentsMargins(16, 12, 16, 12)
        maintCardLayout.setSpacing(10)

        maintCardHdr = QtWidgets.QLabel("维护与退出", maintCard)
        maintCardHdr.setStyleSheet("color: #00B8F5; font-size: 12px; font-weight: bold; background: transparent;")
        maintCardLayout.addWidget(maintCardHdr)

        resetBtn = QtWidgets.QPushButton("恢复默认设置", maintCard)
        resetBtn.setCursor(QtCore.Qt.PointingHandCursor)
        resetBtn.setFixedWidth(120)
        resetBtn.clicked.connect(self.clearAppSettings)
        maintCardLayout.addLayout(_make_settings_row(
            maintCard,
            "恢复出厂默认配置",
            f"重置散热模式、风扇曲线、高温阈值、RGB 灯效及本页偏好（版本 v{self.APP_VERSION}）",
            resetBtn,
        ))
        maintCardLayout.addWidget(_make_divider(maintCard))

        quitBtn = QtWidgets.QPushButton("退出程序", maintCard)
        quitBtn.setCursor(QtCore.Qt.PointingHandCursor)
        quitBtn.setFixedWidth(120)
        quitBtn.clicked.connect(self.onExit)
        maintCardLayout.addLayout(_make_settings_row(
            maintCard,
            "完全退出程序",
            "停止后台温控服务、释放全局热键并关闭软件（恢复系统默认平衡模式）",
            quitBtn,
        ))
        settingsLayout.addWidget(maintCard)
        settingsLayout.addStretch(1)

        self._pages = QtWidgets.QStackedWidget(self)
        self._pages.addWidget(dashboardPage)
        self._pages.addWidget(curvesContainer)
        self._pages.addWidget(self._rgbWidget)
        self._pages.addWidget(settingsPage)

        # Left AWCC Navigation Sidebar (no duplicate G-Mode button)
        sidebar = QtWidgets.QFrame(self)
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(174)
        sideLayout = QtWidgets.QVBoxLayout(sidebar)
        sideLayout.setContentsMargins(0, 16, 0, 14)
        sideLayout.setSpacing(4)

        brandRow = QtWidgets.QHBoxLayout()
        brandRow.setContentsMargins(16, 0, 12, 6)
        brandRow.setSpacing(10)
        logoLbl = QtWidgets.QLabel()
        logoPix = QtGui.QPixmap(_app_icon_path())
        if not logoPix.isNull():
            logoLbl.setPixmap(
                logoPix.scaled(28, 28, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
            )
        brandTextCol = QtWidgets.QVBoxLayout()
        brandTextCol.setSpacing(0)
        brandTitle = QtWidgets.QLabel("AWCC")
        brandTitle.setStyleSheet("color: #00B8F5; font-size: 18px; font-weight: bold; letter-spacing: 1px;")
        brandSub = QtWidgets.QLabel("Dell G15 5530")
        brandSub.setStyleSheet("color: #64748B; font-size: 10px; font-weight: bold;")
        brandTextCol.addWidget(brandTitle)
        brandTextCol.addWidget(brandSub)
        brandRow.addWidget(logoLbl)
        brandRow.addLayout(brandTextCol)
        sideLayout.addLayout(brandRow)

        sideDivider = QtWidgets.QFrame(sidebar)
        sideDivider.setFrameShape(QtWidgets.QFrame.HLine)
        sideDivider.setStyleSheet("background-color: #1E293B; max-height: 1px; margin: 4px 14px 10px 14px;")
        sideLayout.addWidget(sideDivider)

        self._navGroup = QtWidgets.QButtonGroup(self)
        self._navGroup.setExclusive(True)
        navItems = [
            (0, "性能仪表盘"),
            (1, "风扇与温控"),
            (2, "AlienFX 灯效"),
            (3, "系统设置"),
        ]
        for idx, text in navItems:
            navBtn = _SidebarNavButton(idx, text, sidebar)
            if idx == 0:
                navBtn.setChecked(True)
            navBtn.clicked.connect(lambda _chk=False, i=idx: self._pages.setCurrentIndex(i))
            self._navGroup.addButton(navBtn, idx)
            sideLayout.addWidget(navBtn)

        sideLayout.addStretch(1)

        aboutBtn = QtWidgets.QPushButton("关于本软件", sidebar)
        aboutBtn.setObjectName("SidebarFooterBtn")
        aboutBtn.setCursor(QtCore.Qt.PointingHandCursor)
        aboutBtn.clicked.connect(
            lambda: alert("关于", f"{self.APP_NAME} v{self.APP_VERSION}", message2=f"{self.APP_DESCRIPTION}\n{self.APP_URL}")
        )

        footerBox = QtWidgets.QVBoxLayout()
        footerBox.setContentsMargins(14, 0, 14, 0)
        footerBox.addWidget(aboutBtn)
        sideLayout.addLayout(footerBox)

        mainLayout = QtWidgets.QHBoxLayout(self)
        mainLayout.setContentsMargins(0, 0, 0, 0)
        mainLayout.setSpacing(0)
        mainLayout.addWidget(sidebar)
        mainLayout.addWidget(self._pages, 1)

        # Glue GUI to backend
        self.gModeHotKey = None
        self._updateGaugesTask = None
        self._lastAppliedCurveSpeeds: dict[str, Optional[int]] = {'GPU': None, 'CPU': None}

        def setFanSpeed(fan: Literal['GPU', 'CPU'], speed: int) -> None:
            res = self._awcc.setFanSpeed(self._awcc.GPUFanIdx if fan == 'GPU' else self._awcc.CPUFanIdx, speed)
            mapped = AWCCThermal.mapSpeedPercentToWmi(speed)
            print(f'Set {fan} fan speed to {speed}% (WMI={mapped}): ' + ('ok' if res else 'fail'))

        def applyCurveSpeeds(
            gpu_temp: Optional[int],
            cpu_temp: Optional[int],
            force: bool = False,
            update_ui: bool = True,
        ) -> None:
            is_custom_curve = (
                self._modeSwitch.getChecked() == ThermalMode.Custom.value
                and self._fanCurveWidget.is_curve_enabled()
            )
            if not is_custom_curve and not update_ui:
                return
            gpu_target, cpu_target = self._fanCurveWidget.evaluate_targets(gpu_temp, cpu_temp, force=force)
            if not is_custom_curve:
                return
            for fan_name, target in [('GPU', gpu_target), ('CPU', cpu_target)]:
                if target is not None and (force or target != self._lastAppliedCurveSpeeds[fan_name]):
                    setFanSpeed(fan_name, target)
                    self._lastAppliedCurveSpeeds[fan_name] = target

        def updateFanSpeed():
            if self._modeSwitch.getChecked() != ThermalMode.Custom.value or self._fanCurveWidget.is_curve_enabled():
                return
            setFanSpeed('GPU', self._fanCurveWidget.get_manual_speed('GPU'))
            setFanSpeed('CPU', self._fanCurveWidget.get_manual_speed('CPU'))
            if not self._initializing:
                self._saveAppSettings()

        self._fanCurveWidget.manualSpeedChanged.connect(updateFanSpeed)
        self._fanCurveWidget.switchToCustomRequested.connect(lambda: self._modeSwitch.setChecked(ThermalMode.Custom.value))

        def onCurveSettingsChanged():
            if self._modeSwitch.getChecked() == ThermalMode.Custom.value:
                if self._fanCurveWidget.is_curve_enabled():
                    self._fanCurveWidget.reset_filters()
                    self._lastAppliedCurveSpeeds = {'GPU': None, 'CPU': None}
                    gpu_t = self._awcc.getFanRelatedTemp(self._awcc.GPUFanIdx)
                    cpu_t = self._awcc.getFanRelatedTemp(self._awcc.CPUFanIdx)
                    applyCurveSpeeds(gpu_t, cpu_t, force=True, update_ui=self.isVisible() and not self.isMinimized())
                else:
                    self._lastAppliedCurveSpeeds = {'GPU': None, 'CPU': None}
                    updateFanSpeed()
            if not self._initializing:
                self._fanCurveWidget.save_settings(self.settings)
                self._saveAppSettings()
                self._syncPollingInterval()

        self._fanCurveWidget.curveSettingsChanged.connect(onCurveSettingsChanged)

        def onModeChange(val: str):
            res = self._awcc.setMode(self._awcc.Mode[val])
            print(f'Set mode {val}: ' + ('ok' if res else 'fail'))
            if not res:
                self._errorExit(f"切换散热模式失败: {THERMAL_MODE_LABELS.get(val, val)}", "程序已终止")
            self._fanCurveWidget.set_custom_mode_active(
                val == ThermalMode.Custom.value,
                THERMAL_MODE_LABELS.get(val, val),
            )
            if val == ThermalMode.Custom.value and self._fanCurveWidget.is_curve_enabled():
                self._fanCurveWidget.reset_filters()
                self._lastAppliedCurveSpeeds = {'GPU': None, 'CPU': None}
                gpu_t = self._awcc.getFanRelatedTemp(self._awcc.GPUFanIdx)
                cpu_t = self._awcc.getFanRelatedTemp(self._awcc.CPUFanIdx)
                applyCurveSpeeds(gpu_t, cpu_t, force=True)
            else:
                self._lastAppliedCurveSpeeds = {'GPU': None, 'CPU': None}
                updateFanSpeed()
            self._rgbWidget.set_g_mode_active(val == ThermalMode.G_Mode.value)
            badge_color = THERMAL_MODE_COLORS.get(val, '#00B8F5')
            self._modeBadge.setText(THERMAL_MODE_LABELS.get(val, val))
            self._modeBadge.setStyleSheet(
                f"background-color: {badge_color}; color: #0B0F17; font-weight: bold; "
                f"font-size: 11px; border-radius: 5px; padding: 3px 10px;"
            )
            if val != ThermalMode.G_Mode.value:
                self._failsafeTrippedPrevModeStr = None
            updFailsafeIndicator()
            if val in self._trayMenuModeSwitch:
                self._trayMenuModeSwitch[val].setChecked(True)
            if not self._initializing:
                self._saveAppSettings()
                self._syncPollingInterval()

        self._modeSwitch.setChecked(ThermalMode.Balanced.value)
        onModeChange(ThermalMode.Balanced.value)
        self._modeSwitch.setOnChange(onModeChange)

        def updateAppState():
            is_visible = self.isVisible() and not self.isMinimized()
            gpuTemp = self._awcc.getFanRelatedTemp(self._awcc.GPUFanIdx)
            cpuTemp = self._awcc.getFanRelatedTemp(self._awcc.CPUFanIdx)
            self._lastTemps = (gpuTemp, cpuTemp)

            if is_visible:
                gpuRPM = self._awcc.getFanRPM(self._awcc.GPUFanIdx)
                gpuFanPct = self._awcc.getFanRPMPercent(self._awcc.GPUFanIdx) if hasattr(self._awcc, 'getFanRPMPercent') else None
                cpuRPM = self._awcc.getFanRPM(self._awcc.CPUFanIdx)
                cpuFanPct = self._awcc.getFanRPMPercent(self._awcc.CPUFanIdx) if hasattr(self._awcc, 'getFanRPMPercent') else None

                if gpuTemp is not None:
                    self._thermalGPU.setTemp(gpuTemp)
                self._thermalGPU.setFanPercent(gpuFanPct)
                if gpuRPM is not None:
                    self._thermalGPU.setFanRPM(gpuRPM)
                if cpuTemp is not None:
                    self._thermalCPU.setTemp(cpuTemp)
                self._thermalCPU.setFanPercent(cpuFanPct)
                if cpuRPM is not None:
                    self._thermalCPU.setFanRPM(cpuRPM)

                ram_used, ram_total, ram_pct = _read_physical_memory()
                self._memPctLabel.setText(f"{ram_pct}%")
                self._memGbLabel.setText(f"{ram_used:.1f} / {ram_total:.1f} GB")
                self._memBar.setValue(max(0, min(100, ram_pct)))

                tooltip_line1 = f"CPU: {cpuTemp}°C ({cpuRPM} RPM) | GPU: {gpuTemp}°C ({gpuRPM} RPM)"
            else:
                tooltip_line1 = f"CPU: {cpuTemp}°C | GPU: {gpuTemp}°C"

            applyCurveSpeeds(gpuTemp, cpuTemp, force=False, update_ui=is_visible)

            tempIsHigh = (
                (gpuTemp is None) or (gpuTemp >= self.FAILSAFE_GPU_TEMP)
                or (cpuTemp is None) or (cpuTemp >= self.FAILSAFE_CPU_TEMP)
            )
            if tempIsHigh:
                self._failsafeTempIsHighTs = int(time.time())
            self._failsafeTempIsHighStartTs = (self._failsafeTempIsHighStartTs or int(time.time())) if tempIsHigh else None

            if (
                self._failsafeOn
                and self._modeSwitch.getChecked() != ThermalMode.G_Mode.value
                and tempIsHigh
                and self._failsafeTempIsHighStartTs is not None
                and time.time() - self._failsafeTempIsHighStartTs > self.FAILSAFE_TRIGGER_DELAY_SEC
            ):
                self._failsafeTrippedPrevModeStr = self._modeSwitch.getChecked()
                self._modeSwitch.setChecked(ThermalMode.G_Mode.value)
                self._toasterMessageCurrentMode(source='failsafe')
                print(f'Fail-safe tripped at GPU={gpuTemp} CPU={cpuTemp}')

            if (
                self._failsafeTrippedPrevModeStr is not None
                and time.time() - self._failsafeTempIsHighTs > self.FAILSAFE_RESET_AFTER_TEMP_IS_OK_FOR_SEC
            ):
                self._modeSwitch.setChecked(self._failsafeTrippedPrevModeStr)
                self._toasterMessageCurrentMode(source='failsafe')
                self._failsafeTrippedPrevModeStr = None
                print('Fail-safe reset')

            tray.setToolTip(
                f"{tooltip_line1}\n"
                f"模式: {THERMAL_MODE_LABELS.get(self._modeSwitch.getChecked(), self._modeSwitch.getChecked())}"
            )
            self._syncPollingInterval()

        self._updateAppState = updateAppState
        self._loadAppSettings()
        self._initializing = False
        self._saveAppSettings()

        self._updateGaugesTask = QPeriodic(self, self.TEMP_UPD_PERIOD_MS, updateAppState)
        updateAppState()
        self._updateGaugesTask.start()

        if detect_hw:
            self.gModeHotKey = HotKey.HotKey(HotKey.G_MODE_KEY, self._gModeKeySignal)
            self._gModeKeySignal.connect(self._onGModeHotKeyPressed)
            self.gModeHotKey.start()

    def _syncPollingInterval(self) -> None:
        if self._updateGaugesTask is None:
            return
        if not self._lightweightBg:
            self._updateGaugesTask.setInterval(self.TEMP_UPD_PERIOD_MS)
            return
        needs_fast = (
            (self.isVisible() and not self.isMinimized())
            or (self._modeSwitch.getChecked() == ThermalMode.Custom.value and self._fanCurveWidget.is_curve_enabled())
            or (self._failsafeTempIsHighStartTs is not None)
        )
        self._updateGaugesTask.setInterval(
            self.TEMP_UPD_PERIOD_MS if needs_fast else self.TEMP_UPD_PERIOD_BG_MS
        )

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        super().showEvent(event)
        _apply_dark_titlebar(int(self.winId()))
        if not self._initializing:
            self._tray.show()
            self._syncPollingInterval()
            if self._updateAppState is not None:
                self._updateAppState()

    def hideEvent(self, event: QtGui.QHideEvent) -> None:
        super().hideEvent(event)
        if not self._initializing:
            if self._hideTrayOnBg:
                self._tray.hide()
            self._syncPollingInterval()
            if self._lightweightBg:
                _trim_working_set()

    def _restoreWindow(self) -> None:
        self._tray.show()
        self.setWindowState((self.windowState() & ~QtCore.Qt.WindowMinimized) | QtCore.Qt.WindowActive)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _openSettingsPage(self) -> None:
        self._pages.setCurrentIndex(3)
        btn = self._navGroup.button(3)
        if btn is not None:
            btn.setChecked(True)
        self._restoreWindow()

    def updateGaugeTitles(self, gpuModel, cpuModel):
        if gpuModel:
            self._thermalGPU.setTitle(gpuModel)
        if cpuModel:
            self._thermalCPU.setTitle(cpuModel)

    def closeEvent(self, event):
        if self._minimizeOnClose:
            event.ignore()
            self.hide()
        else:
            self.onExit()
        return

    def onExit(self):
        print("exit")
        self._saveAppSettings()
        self._initializing = True
        prevMode = self._modeSwitch.getChecked()
        self._modeSwitch.setChecked(ThermalMode.Balanced.value)
        if prevMode != ThermalMode.Balanced.value:
            self._toasterMessageCurrentMode()
        self._destroy()
        sys.exit(0)

    def _errorExit(self, message: str, message2: Optional[str] = None) -> None:
        self._destroy()
        errorExit(message, message2)

    def _destroy(self):
        if self._instanceServer is not None:
            self._instanceServer.close()
            self._instanceServer = None
        if self.gModeHotKey is not None:
            self.gModeHotKey.stop()
            self.gModeHotKey.wait()
        if self._updateGaugesTask is not None:
            self._updateGaugesTask.stop()
        if self._rgb is not None:
            self._rgb.close()
        print('Cleanup: done')

    def _onGModeHotKeyPressed(self):
        current = self._modeSwitch.getChecked()
        if current == ThermalMode.G_Mode.value:
            self._modeSwitch.setChecked(self._gModeKeyPrevModeStr or ThermalMode.Balanced.value)
        else:
            self._gModeKeyPrevModeStr = current
            self._modeSwitch.setChecked(ThermalMode.G_Mode.value)
        self._toasterMessageCurrentMode()

    def _toasterMessageCurrentMode(self, source: Optional[Literal['failsafe']] = None) -> None:
        sourceStr = " [高温保护]" if source == 'failsafe' else ""
        modeLabel = THERMAL_MODE_LABELS.get(self._modeSwitch.getChecked(), self._modeSwitch.getChecked())
        gpu_t = self._lastTemps[0] if self._lastTemps[0] is not None else self._thermalGPU.getTemp()
        cpu_t = self._lastTemps[1] if self._lastTemps[1] is not None else self._thermalCPU.getTemp()
        self.toasterMessage(
            [
                modeLabel,
                f"GPU: {gpu_t}°C, CPU: {cpu_t}°C",
                "散热模式已切换" + sourceStr,
            ],
            source != 'failsafe',
        )

    def toasterMessage(self, message: List[str | None], expire=True) -> None:
        try:
            toast = Toast(
                duration=ToastDuration.Short,
                expiration_time=(datetime.datetime.now() + datetime.timedelta(seconds=5)) if expire else None,
            )
            toast.text_fields = message
            toast.AddImage(ToastDisplayImage.fromPath(_app_icon_path()))
            self._toaster.show_toast(toast)
        except Exception as ex:
            print(f"Toast notification skipped: {ex}")

    def _saveAppSettings(self):
        curValues = [
            self._modeSwitch.getChecked(),
            self._fanCurveWidget.get_manual_speed('CPU'),
            self._fanCurveWidget.get_manual_speed('GPU'),
            self.FAILSAFE_CPU_TEMP,
            self.FAILSAFE_GPU_TEMP,
            self._failsafeOn,
            self._minimizeOnClose,
            self._hideTrayOnBg,
            self._autorunHideTray,
            self._lightweightBg,
        ]
        if curValues == self._prevSavedSettingsValues:
            return
        self._prevSavedSettingsValues = curValues

        self.settings.setValue(SettingsKey.Mode.value, self._modeSwitch.getChecked())
        self.settings.setValue(SettingsKey.CPUFanSpeed.value, self._fanCurveWidget.get_manual_speed('CPU'))
        self.settings.setValue(SettingsKey.GPUFanSpeed.value, self._fanCurveWidget.get_manual_speed('GPU'))
        self.settings.setValue(SettingsKey.CPUThresholdTemp.value, self.FAILSAFE_CPU_TEMP)
        self.settings.setValue(SettingsKey.GPUThresholdTemp.value, self.FAILSAFE_GPU_TEMP)
        self.settings.setValue(SettingsKey.FailSafeIsOnFlag.value, self._failsafeOn)
        self.settings.setValue(SettingsKey.MinimizeOnCloseFlag.value, self._minimizeOnClose)
        self.settings.setValue(SettingsKey.HideTrayOnBg.value, self._hideTrayOnBg)
        self.settings.setValue(SettingsKey.AutorunHideTray.value, self._autorunHideTray)
        self.settings.setValue(SettingsKey.LightweightBg.value, self._lightweightBg)
        self._fanCurveWidget.save_settings(self.settings)
        self._rgbWidget.save_settings(self.settings)

    def _loadAppSettings(self):
        self._fanCurveWidget.load_settings(self.settings)
        savedMode = self.settings.value(SettingsKey.Mode.value)
        if savedMode not in [m.value for m in ThermalMode]:
            savedMode = ThermalMode.Balanced.value
        self._modeSwitch.setChecked(savedMode)
        savedSpeed = self.settings.value(SettingsKey.CPUFanSpeed.value)
        self._fanCurveWidget.set_manual_speed('CPU', savedSpeed)
        savedSpeed = self.settings.value(SettingsKey.GPUFanSpeed.value)
        self._fanCurveWidget.set_manual_speed('GPU', savedSpeed)
        savedTemp = self.settings.value(SettingsKey.CPUThresholdTemp.value) or 95
        self._limitTempCPU.setCurrentText(str(savedTemp))
        savedTemp = self.settings.value(SettingsKey.GPUThresholdTemp.value) or 85
        self._limitTempGPU.setCurrentText(str(savedTemp))
        savedFailsafe = self.settings.value(SettingsKey.FailSafeIsOnFlag.value) or 'true'
        self._failsafeCB.setChecked(str(savedFailsafe).lower() == 'true')

        savedMinOnClose = self.settings.value(SettingsKey.MinimizeOnCloseFlag.value, 'true')
        self._minimizeOnClose = str(savedMinOnClose).lower() == 'true'
        self._minimizeOnCloseCB.setChecked(self._minimizeOnClose)

        savedHideTray = self.settings.value(SettingsKey.HideTrayOnBg.value, 'true')
        self._hideTrayOnBg = str(savedHideTray).lower() == 'true'
        self._hideTrayOnBgCB.setChecked(self._hideTrayOnBg)

        savedAutorunHide = self.settings.value(SettingsKey.AutorunHideTray.value, 'true')
        self._autorunHideTray = str(savedAutorunHide).lower() == 'true'
        self._autorunHideTrayCB.setChecked(self._autorunHideTray)

        savedLightBg = self.settings.value(SettingsKey.LightweightBg.value, 'true')
        self._lightweightBg = str(savedLightBg).lower() == 'true'
        self._lightweightBgCB.setChecked(self._lightweightBg)

        self._syncSettingsDeps()
        self._rgbWidget.load_settings(self.settings)

    def clearAppSettings(self):
        (isYes, _) = confirm("恢复默认设置", "确定要将所有设置（包括风扇、曲线与 RGB 灯光）恢复为默认值吗？", ("恢复默认", "取消"))
        if not isYes:
            return
        self._initializing = True
        try:
            self.settings.clear()
            self._loadAppSettings()
            self._fanCurveWidget.reset_to_defaults()
            self._rgbWidget.reset_to_defaults()
        finally:
            self._initializing = False
        self._saveAppSettings()
        self._syncPollingInterval()


def getAppStylesheet() -> str:
    return """
        QWidget {
            color: #E2E8F0;
            background-color: #0B0F17;
            font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
            font-size: 12px;
        }
        QFrame#Sidebar {
            background-color: #080C12;
            border-right: 1px solid #1E293B;
        }
        QPushButton#NavButton {
            background-color: transparent;
            color: #94A3B8;
            border: none;
            border-left: 3px solid transparent;
            border-radius: 0px;
            text-align: left;
            padding: 10px 18px;
            font-size: 13px;
            font-weight: 500;
        }
        QPushButton#NavButton:hover {
            background-color: #111824;
            color: #E2E8F0;
        }
        QPushButton#NavButton:checked {
            background-color: #162233;
            color: #FFFFFF;
            border-left: 3px solid #00B8F5;
            font-weight: bold;
        }
        QPushButton#SidebarFooterBtn {
            background-color: transparent;
            color: #64748B;
            border: 1px solid #1E293B;
            border-radius: 6px;
            padding: 5px 8px;
            font-size: 11px;
        }
        QPushButton#SidebarFooterBtn:hover {
            color: #CBD5E1;
            border-color: #334155;
        }
        QFrame#ThermalCard, QFrame#SectionCard, QGroupBox {
            background-color: #131923;
            border: 1px solid #222C3C;
            border-radius: 12px;
        }
        QFrame#InnerCard {
            background-color: #0C1119;
            border: 1px solid #1E293B;
            border-radius: 10px;
        }
        QGroupBox {
            margin-top: 10px;
            padding-top: 10px;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            left: 12px;
            padding: 0 6px;
            color: #94A3B8;
            font-weight: bold;
        }
        QLabel {
            background-color: transparent;
        }
        QToolTip {
            background-color: #0B0F17;
            color: #F1F5F9;
            border: 1px solid #334155;
            border-radius: 4px;
            padding: 4px 6px;
        }
        QComboBox {
            combobox-popup: 0;
            background-color: #1A2230;
            color: #E2E8F0;
            border: 1px solid #334155;
            border-radius: 6px;
            padding: 3px 10px;
            min-height: 24px;
        }
        QComboBox:hover {
            border-color: #00B8F5;
        }
        QComboBox:disabled {
            background-color: #11161F;
            color: #475569;
            border-color: #1E293B;
        }
        QComboBox::drop-down {
            subcontrol-origin: padding;
            subcontrol-position: top right;
            border: none;
            width: 20px;
        }
        QComboBox QAbstractItemView {
            background-color: #111824;
            color: #E2E8F0;
            border: 1px solid #334155;
            border-radius: 8px;
            padding: 4px;
            outline: none;
        }
        QComboBox QAbstractItemView::item {
            min-height: 26px;
            padding: 2px 10px;
            border-radius: 4px;
        }
        QComboBox QAbstractItemView::item:hover {
            background-color: #1A2536;
            color: #FFFFFF;
        }
        QComboBox QAbstractItemView::item:selected {
            background-color: #16314A;
            color: #38BDF8;
            font-weight: bold;
        }
        QScrollBar:vertical {
            background: transparent;
            width: 6px;
            margin: 4px 2px 4px 0px;
        }
        QScrollBar::handle:vertical {
            background: #334155;
            min-height: 24px;
            border-radius: 3px;
        }
        QScrollBar::handle:vertical:hover {
            background: #4E627E;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
            height: 0px;
            background: none;
            border: none;
        }
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
            background: none;
        }
        QScrollBar:horizontal {
            background: transparent;
            height: 6px;
            margin: 0px 4px 2px 4px;
        }
        QScrollBar::handle:horizontal {
            background: #334155;
            min-width: 24px;
            border-radius: 3px;
        }
        QScrollBar::handle:horizontal:hover {
            background: #4E627E;
        }
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
            width: 0px;
            background: none;
            border: none;
        }
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
            background: none;
        }
        QPushButton {
            background-color: #1A2230;
            color: #E2E8F0;
            border: 1px solid #334155;
            border-radius: 6px;
            padding: 5px 12px;
        }
        QPushButton:hover {
            border-color: #00B8F5;
            background-color: #232E40;
        }
        QPushButton:pressed {
            background-color: #00B8F5;
            color: #0B0F17;
        }
        QPushButton:disabled {
            background-color: #11161F;
            color: #475569;
            border-color: #1E293B;
        }
        QCheckBox {
            spacing: 8px;
            background-color: transparent;
        }
        QRadioButton {
            spacing: 8px;
            background-color: transparent;
        }
        QRadioButton::indicator {
            width: 16px;
            height: 16px;
            border: 1.5px solid #475569;
            border-radius: 9px;
            background-color: #0E131B;
        }
        QRadioButton::indicator:hover {
            border-color: #00B8F5;
        }
        QRadioButton::indicator:checked {
            border: 1.5px solid #00B8F5;
            background-color: qradialgradient(
                cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
                stop:0 #00B8F5, stop:0.45 #00B8F5, stop:0.55 #0E131B, stop:1 #0E131B
            );
        }
        QSlider::groove:horizontal {
            height: 4px;
            background: #202B3A;
            border-radius: 2px;
        }
        QSlider::sub-page:horizontal {
            background: #00B8F5;
            border-radius: 2px;
        }
        QSlider::handle:horizontal {
            background: #00B8F5;
            border: 2px solid #E1F4FF;
            width: 12px;
            height: 12px;
            margin: -5px 0;
            border-radius: 7px;
        }
        QSlider::handle:horizontal:disabled {
            background: #475569;
            border-color: #334155;
        }
        QSlider::sub-page:horizontal:disabled {
            background: #334155;
        }
    """


def runApp(startMinimized=False) -> int:
    app = QtWidgets.QApplication([])
    for font_path in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyh.ttf"):
        if os.path.exists(font_path):
            QtGui.QFontDatabase.addApplicationFont(font_path)
            break

    # Single-instance check & wake-up (essential when tray icon is hidden in background)
    probeSocket = QtNetwork.QLocalSocket()
    probeSocket.connectToServer(SINGLE_INSTANCE_SERVER_NAME)
    if probeSocket.waitForConnected(250):
        if not startMinimized:
            probeSocket.write(b"SHOW")
            probeSocket.flush()
            probeSocket.waitForBytesWritten(250)
        probeSocket.disconnectFromServer()
        return 0

    try:
        awcc = AWCCThermal()
    except NoAWCCWMIClass:
        errorExit("未在系统中找到 AWCC WMI 接口。", "可能缺少相关驱动或当前机型不受支持。")
    except CannotInstAWCCWMI:
        errorExit("无法初始化 AWCC WMI 接口。", "请确保以管理员身份运行本程序。")

    mainWindow = TCC_GUI(awcc)
    mainWindow.setStyleSheet(getAppStylesheet())
    mainWindow.adjustSize()

    QtNetwork.QLocalServer.removeServer(SINGLE_INSTANCE_SERVER_NAME)
    instanceServer = QtNetwork.QLocalServer(mainWindow)
    if instanceServer.listen(SINGLE_INSTANCE_SERVER_NAME):
        mainWindow._instanceServer = instanceServer

        def _on_new_instance_conn() -> None:
            while instanceServer.hasPendingConnections():
                conn = instanceServer.nextPendingConnection()
                if conn is None:
                    continue

                def _handle_conn(c: QtNetwork.QLocalSocket = conn) -> None:
                    data = bytes(c.readAll())
                    if b"SHOW" in data:
                        mainWindow._restoreWindow()
                    c.close()
                    c.deleteLater()

                if conn.bytesAvailable() > 0:
                    _handle_conn()
                else:
                    conn.readyRead.connect(_handle_conn)

        instanceServer.newConnection.connect(_on_new_instance_conn)
    else:
        print(f"Single-instance server listen skipped: {instanceServer.errorString()}")

    if startMinimized:
        mainWindow.showMinimized()
        mainWindow.hide()
        if mainWindow._autorunHideTray:
            mainWindow._tray.hide()
        else:
            mainWindow._tray.show()
        mainWindow._syncPollingInterval()
        if mainWindow._lightweightBg:
            _trim_working_set()
    else:
        mainWindow.show()

    return app.exec()
