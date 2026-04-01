@echo off
setlocal
cd /d "%~dp0"
echo Serving Stitch exports at http://localhost:8080
python -m http.server 8080
endlocal
