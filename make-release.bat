@echo off
setlocal

echo Compiling Portable Directory version (AWCC-G15)...
".venv\Scripts\pyinstaller.exe" ^
  --onedir ^
  --windowed ^
  --uac-admin ^
  --noconfirm ^
  --clean ^
  --name AWCC-G15 ^
  --icon=icons/app_logo.ico ^
  --add-data "icons/app_logo.png;icons" ^
  --add-data "icons/app_logo.ico;icons" ^
  --add-data "icons/g15_laptop.png;icons" ^
  --add-data "tcc_g15_task.xml;." ^
  --hidden-import PySide6 ^
  --hidden-import wmi ^
  --hidden-import pythoncom ^
  --hidden-import pywintypes ^
  --collect-all winrt ^
  --exclude-module PySide6.QtWebEngineCore ^
  --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtWebEngineQuick ^
  --exclude-module PySide6.QtWebChannel ^
  --exclude-module PySide6.QtPdf ^
  --exclude-module PySide6.QtPdfWidgets ^
  --exclude-module PySide6.Qt3DCore ^
  --exclude-module PySide6.Qt3DRender ^
  --exclude-module PySide6.Qt3DInput ^
  --exclude-module PySide6.Qt3DLogic ^
  --exclude-module PySide6.Qt3DExtras ^
  --exclude-module PySide6.QtMultimedia ^
  --exclude-module PySide6.QtMultimediaWidgets ^
  --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtQuick ^
  --exclude-module PySide6.QtQuickWidgets ^
  --exclude-module PySide6.QtSql ^
  --exclude-module PySide6.QtCharts ^
  --exclude-module PySide6.QtDataVisualization ^
  --exclude-module PySide6.QtDesigner ^
  --exclude-module PySide6.QtHelp ^
  --exclude-module PySide6.QtLocation ^
  --exclude-module PySide6.QtPositioning ^
  --exclude-module PySide6.QtSensors ^
  --exclude-module PySide6.QtSerialPort ^
  --exclude-module PySide6.QtTest ^
  --exclude-module PySide6.QtBluetooth ^
  --exclude-module PySide6.QtNfc ^
  --exclude-module PySide6.QtRemoteObjects ^
  --exclude-module PySide6.QtScxml ^
  --exclude-module PySide6.QtStateMachine ^
  --exclude-module PySide6.QtTextToSpeech ^
  --exclude-module PySide6.QtVirtualKeyboard ^
  --exclude-module PySide6.QtWebSockets ^
  --exclude-module PySide6.QtGraphs ^
  --exclude-module PySide6.QtSpatialAudio ^
  --exclude-module tkinter ^
  --exclude-module unittest ^
  --exclude-module pytest ^
  src/tcc-g15.py || goto :error

echo Build succeeded: dist\AWCC-G15\AWCC-G15.exe
exit /b 0

:error
echo Failed with error #%errorlevel%.
exit /b %errorlevel%
