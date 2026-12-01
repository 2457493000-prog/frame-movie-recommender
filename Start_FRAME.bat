@echo off
rem AI-assisted Windows launcher for the FRAME course project.
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1

rem Use an activated course environment or a previously configured local Conda prefix.
set "FRAME_PYTHON="
if /i "%CONDA_DEFAULT_ENV%"=="p4ml" if exist "%CONDA_PREFIX%\conda-meta\history" set "FRAME_PYTHON=%CONDA_PREFIX%\python.exe"
if /i "%CONDA_DEFAULT_ENV%"=="p4ml_project" if exist "%CONDA_PREFIX%\conda-meta\history" set "FRAME_PYTHON=%CONDA_PREFIX%\python.exe"
if defined FRAME_PYTHON goto run_python
if exist ".venv\conda-meta\history" if exist ".venv\python.exe" (
    set "FRAME_PYTHON=.venv\python.exe"
    set "PATH=%CD%\.venv;%CD%\.venv\Library\bin;%CD%\.venv\Scripts;%PATH%"
    goto run_python
)

rem Explorer may not inherit the Conda Prompt's PATH. Check common install locations too.
if defined CONDA_EXE if exist "%CONDA_EXE%" (
    set "FRAME_CONDA=%CONDA_EXE%"
    goto run_conda
)
for %%C in (conda.exe conda.bat) do (
    if not "%%~$PATH:C"=="" (
        set "FRAME_CONDA=%%~$PATH:C"
        goto run_conda
    )
)
for %%B in ("%USERPROFILE%" "%LOCALAPPDATA%" "%ProgramData%") do (
    for %%D in (miniconda3 anaconda3 miniforge3) do (
        if exist "%%~B\%%D\condabin\conda.bat" (
            set "FRAME_CONDA=%%~B\%%D\condabin\conda.bat"
            goto run_conda
        )
    )
)
echo Open Anaconda Prompt and follow the Conda setup in README.md.
set "FRAME_STATUS=1"
goto finish

:run_conda
call "%FRAME_CONDA%" run --no-capture-output -n p4ml python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless false
set "FRAME_STATUS=%ERRORLEVEL%"
goto finish

:run_python
"%FRAME_PYTHON%" -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --server.headless false
set "FRAME_STATUS=%ERRORLEVEL%"
:finish
popd
if not "%FRAME_STATUS%"=="0" pause
exit /b %FRAME_STATUS%
