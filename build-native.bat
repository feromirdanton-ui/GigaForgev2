@echo off
setlocal
cd /d "%~dp0"
where cmake >nul 2>&1 || (echo CMake not found on PATH. & exit /b 1)
if not "%~1"=="" set "CMAKE_PREFIX_PATH=%~1"
echo Build Apotheosis with a Qt SDK matching the application's PySide6 Qt version and architecture.
cmake -S native/apotheosis -B build-native -DGF_BUILD_QT_PREVIEW=OFF -DGF_BUILD_GPU_PREVIEW=OFF -DGF_BUILD_APP_PLUGIN=ON -DCMAKE_BUILD_TYPE=Release
if errorlevel 1 exit /b 1
cmake --build build-native --config Release
if errorlevel 1 exit /b 1
ctest --test-dir build-native -C Release --output-on-failure
if errorlevel 1 exit /b 1
echo Build complete. Start GigaForge, select Jubilee and System / Renderer / native.
endlocal
