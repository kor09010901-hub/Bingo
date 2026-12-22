@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ==== Setup: Shorts Agent ====

where py >nul 2>nul
if errorlevel 1 (
  echo [1/4] Installing Python...
  winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
  echo.
  echo Python was installed. Close this window and double-click setup.bat again.
  pause
  exit /b
)
echo [1/4] Python OK

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [2/4] Installing ffmpeg...
  winget install -e --id Gyan.FFmpeg --accept-package-agreements --accept-source-agreements
  echo.
  echo ffmpeg was installed. Close this window and double-click setup.bat again.
  pause
  exit /b
)
echo [2/4] ffmpeg OK

echo [3/4] Installing Python packages (this can take a few minutes)...
py -m pip install --upgrade pip >nul
py -m pip install -r requirements.txt
if errorlevel 1 (
  echo Package install failed. Check your internet connection and try again.
  pause
  exit /b 1
)

echo [4/4] API key
if defined ANTHROPIC_API_KEY (
  echo API key is already set.
) else (
  py -m agent.launcher --setup-key
)
echo.
echo Setup finished. Use run.bat from now on.
pause
