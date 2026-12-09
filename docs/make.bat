@echo off
setlocal
if /i "%~1"=="html" goto html
echo make.bat html - build docs/api with Pydoctor
if "%~1"=="" exit /b 0
if /i "%~1"=="help" exit /b 0
exit /b 1

:html
pushd "%~dp0.." || exit /b 1
python -m pydoctor
set "result=%errorlevel%"
popd
exit /b %result%
