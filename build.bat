@echo off
setlocal
set "CONFIG=%~1"
set "PLATFORM=%~2"
if not defined CONFIG set "CONFIG=Release"
if not defined PLATFORM set "PLATFORM=x64"
if /I not "%CONFIG%"=="Debug" if /I not "%CONFIG%"=="Release" exit /b 2
if /I not "%PLATFORM%"=="x64" if /I not "%PLATFORM%"=="Win32" exit /b 2
set "MSBUILD="
if exist "%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" (
  for /f "usebackq delims=" %%I in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -version "[17.0,18.0)" -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -find MSBuild\Current\Bin\MSBuild.exe`) do if not defined MSBUILD set "MSBUILD=%%I"
)
if not defined MSBUILD (
  echo Visual Studio 2022 with the v143 C++ toolset and Windows SDK 10.0.17763.0 is required.
  exit /b 1
)
rem Build product projects.
rem The x64 launcher also needs the matching Win32 helper and DLL.
if /I "%PLATFORM%"=="x64" (
  call :products Win32
  if errorlevel 1 exit /b 1
)
call :products %PLATFORM%
exit /b %ERRORLEVEL%

:products
for %%P in (client launcher accounts catalog server) do (
  "%MSBUILD%" "%~dp0%%P\%%P.vcxproj" /t:Build /m:2 /nologo /verbosity:minimal /p:Configuration=%CONFIG% /p:Platform=%~1 /p:PlatformToolset=v143 /p:WindowsTargetPlatformVersion=10.0.17763.0
  if errorlevel 1 exit /b 1
)
if /I "%~1"=="Win32" (
  "%MSBUILD%" "%~dp0inject32\inject32.vcxproj" /t:Build /m:2 /nologo /verbosity:minimal /p:Configuration=%CONFIG% /p:Platform=Win32 /p:PlatformToolset=v143 /p:WindowsTargetPlatformVersion=10.0.17763.0
  if errorlevel 1 exit /b 1
)
exit /b 0
