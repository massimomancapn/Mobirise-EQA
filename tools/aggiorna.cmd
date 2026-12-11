@echo off
setlocal EnableExtensions
rem ======================================================================
rem  AGGIORNA TUTTO - flusso completo Equal-Arts multilingua in un comando
rem
rem  uso:   aggiorna.cmd [cartella-progetto]      (default: cartella corrente)
rem  es.:   cd C:\Dati\WebProjects\levocidiastarte\equal-arts.eu
rem         C:\Dati\Workspaces\PythonPyCharm\Mobirise-EQA\tools\aggiorna.cmd
rem
rem  Cosa fa, in ordine:
rem    0) git pull del repository del tool
rem    1) tag + translate   (mulan_auto.py --stop-after translate)
rem    2) PUBLISH da Mobirise - SOLO se serve: confronta la data di
rem       project-mulan.mobirise con output\index.html; se output e' gia'
rem       aggiornato salta il passo (e la pausa) del tutto
rem    3) build multilingua + verifiche
rem    4) anteprima opzionale su http://localhost:8000
rem ======================================================================

set "TOOLS=%~dp0"
set "TOOLROOT=%TOOLS%.."
set "SITE=%CD%"
if not "%~1"=="" set "SITE=%~1"
set "BASEURL=https://equal-arts.eu"

echo ======================================================================
echo  AGGIORNA TUTTO
echo    tool     : %TOOLROOT%
echo    progetto : %SITE%
echo    base-url : %BASEURL%
echo ======================================================================

if not exist "%SITE%\project.mobirise" goto :noproj

rem --- 0) aggiorna il tool da GitHub ------------------------------------
echo.
echo [0. pull] aggiornamento tool da GitHub...
cd /d "%TOOLROOT%"
git pull --ff-only
if errorlevel 1 echo [warn] git pull fallito: proseguo con la versione locale del tool.

rem --- 1) tag + translate ------------------------------------------------
echo.
echo [1. tag+translate] raccolta stringhe e traduzioni...
cd /d "%SITE%"
python "%TOOLS%mulan_auto.py" --base-url %BASEURL% --stop-after translate --skip-checks
if errorlevel 1 goto :err

rem --- 2) publish da Mobirise, solo se davvero necessario ---------------
call :pubcheck
if "%NEEDPUB%"=="NEED_PUB" goto :dopublish
echo.
echo [2. publish] output\ risulta gia' aggiornato: passo diretto al build.
goto :build

:dopublish
echo.
echo [2. publish] SERVE IL PUBLISH: output\ e' piu' vecchio di project-mulan.mobirise.
echo   Apro Mobirise su project-mulan: fai PUBLISH nella cartella locale output\
echo   (Pubblica/Esporta - la stessa cartella di sempre), poi torna qui e premi un tasto.
start "" "%SITE%\project-mulan.mobirise"
pause >nul
call :pubcheck
if "%NEEDPUB%"=="NEED_PUB" echo [attenzione] output risulta ANCORA vecchio: se il publish non e' riuscito, il build usera' la versione precedente.

:build
rem --- 3) build multilingua + verifiche ---------------------------------
echo.
echo [3. build] output multilingua + verifiche...
python "%TOOLS%mulan_auto.py" --base-url %BASEURL% --skip-tag --skip-translate
if errorlevel 1 goto :err

rem --- 4) anteprima opzionale -------------------------------------------
echo.
set "ANTEPRIMA=S"
set /p ANTEPRIMA=Avviare l'anteprima su http://localhost:8000 ? [S/n] 
if /i "%ANTEPRIMA%"=="n" goto :fine
start "anteprima Equal-Arts" cmd /k python -m http.server 8000 -d output-multilingua
start http://localhost:8000/it/

:fine
echo.
echo ======================================================================
echo  AGGIORNA TUTTO: COMPLETATO
echo ======================================================================
goto :eof

:noproj
echo [ERRORE] project.mobirise non trovato in %SITE%
echo          lancia il comando dalla cartella del progetto (o passala come argomento).
exit /b 1

:err
echo [ERRORE] flusso interrotto: controlla l'output qui sopra.
exit /b 1

rem --- sottoprogramma: output piu' vecchio di project-mulan? ------------
:pubcheck
set "NEEDPUB=NEED_PUB"
python -c "import os;pm='%SITE%/project-mulan.mobirise';out='%SITE%/output/index.html';print('NEED_PUB' if (not os.path.exists(out)) or os.path.getmtime(out)<os.path.getmtime(pm) else 'SKIP_PUB')" > "%TEMP%\ea_pub_check.txt" 2>nul
set /p NEEDPUB=<"%TEMP%\ea_pub_check.txt"
goto :eof
