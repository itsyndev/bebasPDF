@echo off
REM Buat installer BebasPDF untuk Windows. Klik dua kali file ini.
REM Butuh: Python 3.10+ (https://www.python.org/downloads/, centang "Add Python to PATH")
REM Opsional: Inno Setup 6 (https://jrsoftware.org/isinfo.php) untuk file setup .exe
cd /d "%~dp0"
python -m venv .venv-build || goto :error
call .venv-build\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements-dev.txt || goto :error
python packaging\make_icons.py
pyinstaller packaging\bebaspdf.spec --noconfirm || goto :error
if not exist release mkdir release
powershell -NoProfile -Command "Compress-Archive -Force -Path dist\BebasPDF -DestinationPath release\BebasPDF-1.0.0-windows-portable.zip"
set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist %ISCC% (
  %ISCC% packaging\windows\bebaspdf.iss || goto :error
) else (
  echo Inno Setup tidak ditemukan: hanya versi portable .zip yang dibuat.
)
echo.
echo Selesai! Hasil ada di folder "release".
explorer release
pause
exit /b 0
:error
echo Terjadi kesalahan. Lihat pesan di atas.
pause
exit /b 1
