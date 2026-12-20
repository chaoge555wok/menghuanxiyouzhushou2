@echo off
chcp 65001 >nul
title 梦幻跑商助手 - 一键打包
echo ============================================
echo    梦幻跑商助手 - 一键打包成 exe
echo ============================================
echo.
echo 这个脚本会自动：安装依赖 -^> 打包成 exe -^> 复制数据文件
echo 整个过程可能需要 10-20 分钟，请耐心等待。
echo.

REM 检查 Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 没有检测到 Python！
    echo.
    echo 请先安装 Python：
    echo   1. 打开 https://www.python.org/downloads/
    echo   2. 下载 Python 3.10 或更高版本
    echo   3. 安装时【务必勾选 Add Python to PATH】
    echo   4. 装完后重新双击本脚本
    echo.
    pause
    exit /b 1
)

echo [1/4] 安装依赖（第一次较慢，要下载识别模型）...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [错误] 依赖安装失败，请检查网络后重试
    pause
    exit /b 1
)

echo [2/4] 安装打包工具 PyInstaller...
python -m pip install pyinstaller
if errorlevel 1 (
    echo [错误] PyInstaller 安装失败
    pause
    exit /b 1
)

echo [3/4] 打包 exe（这一步最慢，请耐心等）...
REM --onedir 比单文件启动快、问题少；--windowed 不弹黑色命令行窗
pyinstaller --onedir --windowed --name 跑商助手 --clean --noconfirm main.py
if errorlevel 1 (
    echo [错误] 打包失败
    pause
    exit /b 1
)

echo [4/4] 复制数据文件到 exe 旁边...
if not exist "dist\跑商助手\跑商助手数据" mkdir "dist\跑商助手\跑商助手数据"
xcopy /E /I /Y "商品模板" "dist\跑商助手\跑商助手数据\商品模板" >nul
xcopy /E /I /Y "profiles" "dist\跑商助手\跑商助手数据\profiles" >nul

echo.
echo ============================================
echo    打包完成！
echo ============================================
echo.
echo 软件位置：dist\跑商助手\跑商助手.exe
echo.
echo 请把整个 dist\跑商助手 文件夹复制到任意位置，
echo 然后双击里面的【跑商助手.exe】即可运行。
echo 注意：exe 和「跑商助手数据」文件夹要放在一起。
echo.
pause
