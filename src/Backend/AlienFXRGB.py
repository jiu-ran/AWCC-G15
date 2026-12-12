# (c) GPLv3
# AlienFX 4-Zone RGB HID Controller (AW-ELC API v4, e.g. VID_187C&PID_0551 on Dell G15 5530)

import ctypes
from ctypes import wintypes
import time
from typing import Iterable, List, Optional, Sequence, Tuple


ALIENWARE_VID = 0x187C
PREFERRED_PID = 0x0551
API_V4_REPORT_LEN = 34
DEFAULT_ZONES = (0, 1, 2, 3)
ALIENRGB_V4_BUSY = 34

RAINBOW_PALETTE: Tuple[Tuple[int, int, int], ...] = (
    (255, 0, 0),      # 红
    (255, 165, 0),    # 橙黄
    (0, 255, 0),      # 绿
    (0, 220, 255),    # 青
    (0, 60, 255),     # 蓝
    (200, 0, 255),    # 紫
)

# Windows API constants
DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010
SPINT_ACTIVE = 0x00000001

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_FLAG_SEQUENTIAL_SCAN = 0x08000000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", _GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.c_size_t),
    ]


class _HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.ULONG),
        ("VendorID", wintypes.USHORT),
        ("ProductID", wintypes.USHORT),
        ("VersionNumber", wintypes.USHORT),
    ]


class _HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("UsagePage", wintypes.USHORT),
        ("InputReportByteLength", wintypes.USHORT),
        ("OutputReportByteLength", wintypes.USHORT),
        ("FeatureReportByteLength", wintypes.USHORT),
        ("Reserved", wintypes.USHORT * 17),
        ("NumberLinkCollectionNodes", wintypes.USHORT),
        ("NumberInputButtonCaps", wintypes.USHORT),
        ("NumberInputValueCaps", wintypes.USHORT),
        ("NumberInputDataIndices", wintypes.USHORT),
        ("NumberOutputButtonCaps", wintypes.USHORT),
        ("NumberOutputValueCaps", wintypes.USHORT),
        ("NumberOutputDataIndices", wintypes.USHORT),
        ("NumberFeatureButtonCaps", wintypes.USHORT),
        ("NumberFeatureValueCaps", wintypes.USHORT),
        ("NumberFeatureDataIndices", wintypes.USHORT),
    ]


# GUID_DEVINTERFACE_HID = {4D1E55B2-F16F-11CF-88CB-001111000030}
_GUID_DEVINTERFACE_HID = _GUID(
    0x4D1E55B2,
    0xF16F,
    0x11CF,
    (ctypes.c_ubyte * 8)(0x88, 0xCB, 0x00, 0x11, 0x11, 0x00, 0x00, 0x30),
)

_setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_hid = ctypes.WinDLL("hid", use_last_error=True)

_setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(_GUID),
    wintypes.LPCWSTR,
    wintypes.HWND,
    wintypes.DWORD,
]
_setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p

_setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(_GUID),
    wintypes.DWORD,
    ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
]
_setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL

_setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p,
]
_setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL

_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
_setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_void_p,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE,
]
_kernel32.CreateFileW.restype = wintypes.HANDLE

_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL

_hid.HidD_GetAttributes.argtypes = [wintypes.HANDLE, ctypes.POINTER(_HIDD_ATTRIBUTES)]
_hid.HidD_GetAttributes.restype = wintypes.BOOL

_hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
_hid.HidD_GetPreparsedData.restype = wintypes.BOOL

_hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
_hid.HidD_FreePreparsedData.restype = wintypes.BOOL

_hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDP_CAPS)]
_hid.HidP_GetCaps.restype = ctypes.c_long

_hid.HidD_SetOutputReport.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_SetOutputReport.restype = wintypes.BOOL

_hid.HidD_GetInputReport.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_GetInputReport.restype = wintypes.BOOL

_hid.HidD_GetProductString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
_hid.HidD_GetProductString.restype = wintypes.BOOL


def _clamp_byte(val: int) -> int:
    return max(0, min(255, int(val)))


class AlienFXRGB:
    """Direct Win32 HID controller for Alienware AW-ELC API v4 (34-byte reports)."""

    def __init__(
        self,
        vid: int = ALIENWARE_VID,
        preferred_pid: Optional[int] = PREFERRED_PID,
        zones: Sequence[int] = DEFAULT_ZONES,
    ) -> None:
        self._target_vid = vid
        self._preferred_pid = preferred_pid
        self.zones: Tuple[int, ...] = tuple(zones)
        self.zone_count: int = len(self.zones)
        self._handle: Optional[int] = None
        self.vid: Optional[int] = None
        self.pid: Optional[int] = None
        self.device_name: str = ""
        self.report_length: int = API_V4_REPORT_LEN

    def is_connected(self) -> bool:
        return self._handle is not None

    def close(self) -> None:
        if self._handle is not None:
            _kernel32.CloseHandle(self._handle)
            self._handle = None

    def _enumerate_candidates(self) -> List[Tuple[int, int, int, str, int]]:
        """Return list of (handle, vid, pid, product_name, output_len) for matching HID devices."""
        results: List[Tuple[int, int, int, str, int]] = []
        h_dev_info = _setupapi.SetupDiGetClassDevsW(
            ctypes.byref(_GUID_DEVINTERFACE_HID),
            None,
            None,
            DIGCF_PRESENT | DIGCF_DEVICEINTERFACE,
        )
        if not h_dev_info or h_dev_info == INVALID_HANDLE_VALUE:
            return results

        cb_detail = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
        try:
            idx = 0
            while True:
                iface_data = _SP_DEVICE_INTERFACE_DATA()
                iface_data.cbSize = ctypes.sizeof(_SP_DEVICE_INTERFACE_DATA)
                if not _setupapi.SetupDiEnumDeviceInterfaces(
                    h_dev_info,
                    None,
                    ctypes.byref(_GUID_DEVINTERFACE_HID),
                    idx,
                    ctypes.byref(iface_data),
                ):
                    break
                idx += 1

                if not (iface_data.Flags & SPINT_ACTIVE):
                    continue

                req_size = wintypes.DWORD(0)
                _setupapi.SetupDiGetDeviceInterfaceDetailW(
                    h_dev_info,
                    ctypes.byref(iface_data),
                    None,
                    0,
                    ctypes.byref(req_size),
                    None,
                )
                if req_size.value < 6:
                    continue

                buf = (ctypes.c_ubyte * req_size.value)()
                ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = cb_detail
                if not _setupapi.SetupDiGetDeviceInterfaceDetailW(
                    h_dev_info,
                    ctypes.byref(iface_data),
                    ctypes.byref(buf),
                    req_size.value,
                    None,
                    None,
                ):
                    continue

                dev_path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
                handle = _kernel32.CreateFileW(
                    dev_path,
                    GENERIC_READ | GENERIC_WRITE,
                    FILE_SHARE_READ | FILE_SHARE_WRITE,
                    None,
                    OPEN_EXISTING,
                    FILE_FLAG_SEQUENTIAL_SCAN,
                    None,
                )
                if not handle or handle == INVALID_HANDLE_VALUE:
                    continue

                attrs = _HIDD_ATTRIBUTES()
                attrs.Size = ctypes.sizeof(_HIDD_ATTRIBUTES)
                preparsed = ctypes.c_void_p()
                matched = False
                if _hid.HidD_GetAttributes(handle, ctypes.byref(attrs)) and attrs.VendorID == self._target_vid:
                    if _hid.HidD_GetPreparsedData(handle, ctypes.byref(preparsed)):
                        caps = _HIDP_CAPS()
                        status = _hid.HidP_GetCaps(preparsed, ctypes.byref(caps))
                        _hid.HidD_FreePreparsedData(preparsed)
                        if status >= 0 and caps.OutputReportByteLength == API_V4_REPORT_LEN:
                            prod_buf = ctypes.create_unicode_buffer(128)
                            prod_name = ""
                            if _hid.HidD_GetProductString(handle, prod_buf, ctypes.sizeof(prod_buf)):
                                prod_name = prod_buf.value.strip()
                            results.append(
                                (handle, attrs.VendorID, attrs.ProductID, prod_name, caps.OutputReportByteLength)
                            )
                            matched = True

                if not matched:
                    _kernel32.CloseHandle(handle)
        finally:
            _setupapi.SetupDiDestroyDeviceInfoList(h_dev_info)

        return results

    def connect(self) -> bool:
        """Open the AlienFX API v4 HID interface. Returns True on success."""
        self.close()
        self.vid = None
        self.pid = None
        self.device_name = ""

        candidates = self._enumerate_candidates()
        if not candidates:
            return False

        chosen_idx = 0
        if self._preferred_pid is not None:
            for i, (_, _, pid, _, _) in enumerate(candidates):
                if pid == self._preferred_pid:
                    chosen_idx = i
                    break

        for i, (handle, vid, pid, prod_name, out_len) in enumerate(candidates):
            if i == chosen_idx:
                self._handle = handle
                self.vid = vid
                self.pid = pid
                self.device_name = prod_name or f"AlienFX ({vid:04X}:{pid:04X})"
                self.report_length = out_len
            else:
                _kernel32.CloseHandle(handle)

        return self._handle is not None

    def _wait_for_ready(self, timeout_ms: int = 400) -> bool:
        if self._handle is None:
            return False
        deadline = time.monotonic() + (timeout_ms / 1000.0)
        buf = (ctypes.c_ubyte * self.report_length)()
        while time.monotonic() < deadline:
            buf[0] = 0x00
            if not _hid.HidD_GetInputReport(self._handle, ctypes.byref(buf), self.report_length):
                return True
            if buf[2] != ALIENRGB_V4_BUSY:
                return True
            time.sleep(0.015)
        return False

    def _send_report(self, payload: Sequence[int]) -> bool:
        if self._handle is None:
            return False
        buf = (ctypes.c_ubyte * self.report_length)()
        limit = min(len(payload), self.report_length)
        for i in range(limit):
            buf[i] = payload[i] & 0xFF
        ok = bool(_hid.HidD_SetOutputReport(self._handle, ctypes.byref(buf), self.report_length))
        if ok:
            time.sleep(0.004)
        return ok

    def _reset(self) -> bool:
        self._wait_for_ready()
        ok1 = self._send_report([0x00, 0x03, 0x21, 0x00, 0x04, 0xFF, 0xFF])
        ok2 = self._send_report([0x00, 0x03, 0x21, 0x00, 0x01, 0xFF, 0xFF])
        return ok1 and ok2

    def _update(self) -> bool:
        return self._send_report([0x00, 0x03, 0x21, 0x00, 0x03, 0xFF, 0xFF])

    def _set_one_color(self, r: int, g: int, b: int, zone_ids: Iterable[int]) -> bool:
        ids = [int(z) & 0xFF for z in zone_ids]
        if not ids:
            return True
        packet = [
            0x00,
            0x03,
            0x27,
            _clamp_byte(r),
            _clamp_byte(g),
            _clamp_byte(b),
            0x00,
            len(ids),
            *ids,
        ]
        return self._send_report(packet)

    def _select_zones(self, zone_ids: Iterable[int]) -> bool:
        ids = [int(z) & 0xFF for z in zone_ids]
        if not ids:
            return True
        packet = [0x00, 0x03, 0x23, 0x01, 0x00, len(ids), *ids]
        return self._send_report(packet)

    def _send_v4_action(self, actions: Sequence[Tuple[int, int, int, int, int, int, int]]) -> bool:
        """Each action tuple is (action_type, duration, opcode, tempo, r, g, b)."""
        packet = [0x00, 0x03, 0x24]
        for action_type, duration, opcode, tempo, r, g, b in actions[:3]:
            packet.extend([
                action_type & 0xFF,
                duration & 0xFF,
                opcode & 0xFF,
                0x00,
                tempo & 0xFF,
                _clamp_byte(r),
                _clamp_byte(g),
                _clamp_byte(b),
            ])
        return self._send_report(packet)

    def _send_v4_actions_chunked(self, actions: Sequence[Tuple[int, int, int, int, int, int, int]]) -> bool:
        ok = True
        for i in range(0, len(actions), 3):
            ok = self._send_v4_action(actions[i : i + 3]) and ok
        return ok

    def set_brightness(self, brightness: int, zone_ids: Optional[Sequence[int]] = None) -> bool:
        """Set brightness (0..100, where 0 is off and 100 is max)."""
        if not self.is_connected() and not self.connect():
            return False
        b = max(0, min(100, int(brightness)))
        ids = list(zone_ids if zone_ids is not None else self.zones)
        if not ids:
            return True
        dim = 100 - b
        packet = [0x00, 0x03, 0x26, dim, 0x00, len(ids), *[int(z) & 0xFF for z in ids]]
        return self._send_report(packet)

    def set_static_zones(self, zone_colors: Sequence[Tuple[int, int, int]], brightness: int = 100) -> bool:
        if not self.is_connected() and not self.connect():
            return False
        if not self._reset():
            return False
        ok = True
        for idx, zone_id in enumerate(self.zones):
            r, g, b = zone_colors[idx] if idx < len(zone_colors) else zone_colors[-1]
            ok = self._set_one_color(r, g, b, [zone_id]) and ok
        ok = self._update() and ok
        ok = self.set_brightness(brightness) and ok
        return ok

    def set_effect(
        self,
        mode: str,
        zone_colors: Sequence[Tuple[int, int, int]],
        speed: int = 5,
        brightness: int = 100,
    ) -> bool:
        """Apply lighting mode: 'static', 'breathing', 'spectrum', 'rainbow', or 'off'."""
        if not self.is_connected() and not self.connect():
            return False

        if not zone_colors:
            zone_colors = [(0, 229, 255)] * self.zone_count

        if mode == "off":
            ok = self._reset()
            ok = self._set_one_color(0, 0, 0, self.zones) and ok
            ok = self._update() and ok
            ok = self.set_brightness(0) and ok
            return ok

        if mode == "static":
            return self.set_static_zones(zone_colors, brightness=brightness)

        spd = max(1, min(10, int(speed)))
        tempo = max(25, round(240 - (spd - 1) * (215.0 / 9.0)))

        if not self._reset():
            return False

        ok = True
        if mode == "breathing":
            for idx, zone_id in enumerate(self.zones):
                r, g, b = zone_colors[idx] if idx < len(zone_colors) else zone_colors[-1]
                ok = self._select_zones([zone_id]) and ok
                ok = self._send_v4_actions_chunked([
                    (2, 7, 0xDC, tempo, r, g, b),
                    (2, 7, 0xDC, tempo, 0, 0, 0),
                ]) and ok
        elif mode == "spectrum":
            seq = [(2, 7, 0xCF, tempo, r, g, b) for r, g, b in RAINBOW_PALETTE]
            for zone_id in self.zones:
                ok = self._select_zones([zone_id]) and ok
                ok = self._send_v4_actions_chunked(seq) and ok
        elif mode == "rainbow":
            n_pal = len(RAINBOW_PALETTE)
            for idx, zone_id in enumerate(self.zones):
                shifted = RAINBOW_PALETTE[idx % n_pal :] + RAINBOW_PALETTE[: idx % n_pal]
                seq = [(2, 7, 0xCF, tempo, r, g, b) for r, g, b in shifted]
                ok = self._select_zones([zone_id]) and ok
                ok = self._send_v4_actions_chunked(seq) and ok
        else:
            return self.set_static_zones(zone_colors, brightness=brightness)

        ok = self._update() and ok
        ok = self.set_brightness(brightness) and ok
        return ok
