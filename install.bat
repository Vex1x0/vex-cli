@echo off
setlocal
cd /d "%~dp0"

echo Installing VEX CLI as a global command...
python -m pip install -e .
if errorlevel 1 goto failed

for /f "delims=" %%S in ('python -c "import os, site; print(os.path.join(os.path.dirname(site.getusersitepackages()), 'Scripts'))"') do set "SCRIPTDIR=%%S"
if not defined SCRIPTDIR goto noscripts

where Vex-CLI >nul 2>nul
if errorlevel 1 goto addpath

echo.
echo OK: "Vex-CLI" command is available.
echo Test it from any folder:
echo   cd %USERPROFILE%\Desktop
echo   Vex-CLI
goto done

:addpath
echo.
echo Adding Python Scripts folder to your user PATH:
echo   %SCRIPTDIR%
powershell -NoProfile -Command "$s='%SCRIPTDIR%'; $p=[Environment]::GetEnvironmentVariable('Path','User'); if (-not $p) { $p='' }; if (($p -split ';') -notcontains $s) { [Environment]::SetEnvironmentVariable('Path', ($p.TrimEnd(';') + ';' + $s).TrimStart(';'), 'User') }"
if errorlevel 1 goto failed
set "PATH=%PATH%;%SCRIPTDIR%"

where Vex-CLI >nul 2>nul
if errorlevel 1 goto notfound

echo.
echo OK: "Vex-CLI" command is available.
echo Open a NEW CMD window, then test it from any folder:
echo   cd %USERPROFILE%\Desktop
echo   Vex-CLI
goto done

:noscripts
echo Could not find the Python Scripts folder.
goto failed

:notfound
echo.
echo "Vex-CLI" is still not on PATH. Add this folder manually:
echo   %SCRIPTDIR%
goto failed

:failed
echo Install did not finish.
exit /b 1

:done
exit /b 0
