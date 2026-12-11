# AWCC · Dell G15 控制中心

基于开源项目 [AlexIII/tcc-g15](https://github.com/AlexIII/tcc-g15) 二次开发的 **Alienware Command Center (AWCC)** 轻量级开源替代工具（针对 **Dell G15 5530** 及兼容 Alienware / G 系列机型优化，全中文深色界面）。

> 本项目严格遵循上游原项目协议，以 **GNU General Public License v3.0 (GPL-3.0)** 开源，详见 [LICENSE](./LICENSE)。

---

## 核心功能

- **6 档散热模式切换**：支持 `电池`、`安静`、`平衡`、`性能`、`自定义`、`G 模式`，并与键盘 `G` 键全局快捷键、系统托盘菜单实时同步。
- **自定义风扇控速（手动 / 4 点平滑曲线）**：
  - 同一页面集成 `手动定义`（0% ~ 100% 滑块）与 `曲线配置`（CPU / GPU 独立 4 控制点 `0°C ~ 100°C` PCHIP 平滑曲线）。
  - 提供参考官方策略的 `电池 / 安静 / 平衡 / 性能 / G 模式` 预设一键套用与迟滞平滑调节（`0 °C` / `2 °C` / `4 °C`）。
- **AlienFX 4 区 RGB 键盘灯光**：
  - 基于 Dell G15 5530 实体键盘分区映射（非均分 4 区），支持 `常亮 / 呼吸 / 彩虹波浪 / 光谱循环`、色轮/色板选色、全区同步、G 模式联动及“应用前预览”。
- **独立「系统设置」页与无感后台驻留**：
  - 支持 **关闭窗口转入后台运行** 及 **后台运行时隐藏托盘图标**，默认开启后台轻量优化（隐藏且未运行曲线控速时自动降频至 3 秒轮询并回收闲置物理内存）。
  - 支持 **开机自动启动**（Windows 计划任务管理员静默启动）及 **开机自启时隐藏托盘图标**。
  - **单实例唤醒**：在托盘图标隐藏的情况下，直接再次双击程序即可唤醒已有后台实例并弹出主界面。
- **高温自动保护**：支持自定义 CPU / GPU 高温阈值，触发时自动切换 `G 模式` 降温并在温度回落后自动恢复。

---

## 运行与打包

### 1. 从源码运行（需要管理员权限访问 WMI 接口）

推荐使用 `uv` 管理 Python 虚拟环境：

```powershell
uv venv
uv pip install -r requirements.txt
.venv\Scripts\python.exe src\tcc-g15.py
```

也支持标准 `pip`：

```powershell
python -m pip install -r requirements.txt
python src\tcc-g15.py
```

> 提示：传入 `--minimized` 参数可在启动后直接静默隐藏到后台。

### 2. 一键打包目录绿色版

安装 PyInstaller 后直接运行根目录脚本 [make-release.bat](./make-release.bat)：

```powershell
uv pip install pyinstaller
.\make-release.bat
```

打包产物输出至 `dist\AWCC-G15\AWCC-G15.exe`（含 `--uac-admin` 提权清单与全部图标资源）。

---

## 注意事项

- 访问 Dell AWCC WMI 接口需要 **管理员权限**。
- 当自定义风扇曲线转速过低且温度升高时，笔记本 BIOS/EC 固件出于硬件安全仍会介入接管风速。
- 切换至 `G 模式` 时，部分机型受 Dell EC 固件限制可能会出现约 1 秒的系统短暂停顿，属于已知硬件接口特性。
- 更多 WMI 接口说明可参考 [WMI-AWCC-doc.md](./WMI-AWCC-doc.md)。

---

## 上游致谢与开源协议

- **上游项目**：[AlexIII/tcc-g15](https://github.com/AlexIII/tcc-g15)（原作者：AlexIII 及各位贡献者）
- **主要二次开发内容**：全中文深色 UI 重构、新增安静模式、CPU/GPU 双 4 点 `0°C~100°C` 平滑风扇曲线、Dell G15 4 区 AlienFX RGB 灯光控制、独立系统设置页、隐藏托盘图标与单实例唤醒机制、后台轻量优化等。
- **开源协议**：本项目依照原仓库协议继续采用 **GNU General Public License v3.0 (GPL-3.0)** 授权发布，完整协议文本请查阅 [LICENSE](./LICENSE)。
