@echo off
chcp 65001 >nul
title 梦幻跑商助手
cd /d "%~dp0"

REM 检查依赖是否装过，没有就装
python -c "import PySide6, paddleocr, cv2" >nul 2>&1
if errorlevel 1 (
    echo 首次运行，正在安装依赖（约 10-20 分钟，请耐心等待）...
    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt
    echo.
    echo 依赖安装完成，即将启动软件...
)

echo 正在启动跑商助手...
python main.py
if errorlevel 1 (
    echo.
    echo [提示] 软件已关闭。如果报错，请把错误内容截图发给助手。
    pause
)
