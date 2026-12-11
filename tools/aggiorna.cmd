@echo off
setlocal EnableExtensions
rem ======================================================================
rem  AGGIORNA TUTTO - flusso completo Equal-Arts multilingua in un comando
rem
rem  uso:   aggiorna.cmd [cartella-progetto]      (default: cartella corrente)
rem  es.:   cd C:\Dati\WebProjects\levocidiastarte\equal-arts.eu
rem         C:\Dati\Workspaces\PythonPyCharm\Mobirise-EQA\tools\aggiorna.cmd
rem
rem  Cosa fa, in ordine (tutto automatico tranne il click su Pubblica):
rem    0) git pull del repository del tool
rem    1) tag + translate   (mulan_auto.py --stop-after translate)
rem    2) se serve il publish: trova Mobirise.exe, apre project-mulan,
rem       poi RESTA IN ATTESA controllando ogni 3s i file di output\:
rem       riparte DA SOLO appena il Publish e' riuscito (max PUB_MAXWAIT sec)
rem    3) build multilingua + verifiche
rem    4) anteprima opzionale su http://localhost:8000
rem
rem  Variabili d'ambiente opzionali:
rem    PUB_MAXWAIT       attesa max publish in secondi (default 1800)
rem    MOBIRISE_EXE_PATH percorso completo di Mobirise.exe se l'auto-rilevamento
rem                      non lo trova (es. installazione non standard)
rem ======================================================================

set "TOOLS=%~dp0"
set "TOOLROOT=%TOOLS%.."
set "SITE=%CD%"
if not "%~1"=="" set "SITE=%~1"
set "BASEURL=https://equal-arts.eu"
if not defined PUB_MAXWAIT set "PUB_MAXWAIT=1800"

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
call :findmobirise
echo.
echo [2. publish] SERVE IL PUBLISH: output\ e' piu' vecchio di project-mulan.mobirise.
if not defined MOBIRISE_EXE goto :nombrex
echo   Apro Mobirise: "%MOBIRISE_EXE%"
start "" "%MOBIRISE_EXE%" "%SITE%\project-mulan.mobirise"
goto :launched
:nombrex
echo   Mobirise.exe non trovato nei percorsi standard: apro il file di progetto
echo   con l'applicazione associata (imposta MOBIRISE_EXE_PATH per forzare il percorso).
start "" "%SITE%\project-mulan.mobirise"
:launched
echo.
echo   Fai PUBLISH su cartella locale output\ (la solita): lo script riparte
echo   DA SOLO appena il publish viene rilevato (controllo ogni 3s, max %PUB_MAXWAIT%s).
echo.
rem ----------------------------------------------------------------------
rem LIMITE DOCUMENTATO (perche' c'e' l'attesa):
rem  - Mobirise non ha opzioni CLI per pubblicare: e' un'app Electron e
rem    accetta solo flag Chromium (es. --enable-logging). Il Publish e il
rem    Export esistono SOLO dentro l'app; la richiesta e' aperta da anni
rem    sui forum ufficiali e non e' mai stata implementata.
rem  - Aprire il progetto da CLI (Mobirise.exe file.mobirise) di solito
rem    funziona, ma NON e' documentato: se non si apre, trascina il file
rem    nella finestra di Mobirise (drag-and-drop sempre funzionante).
rem  - Automatizzare il click su Pubblica con AutoHotkey/UIAutomation e'
rem    teoricamente possibile ma volutamente NON attivo qui: e' fragile
rem    (si rompe a ogni aggiornamento dell'app) e rischia di pubblicare
rem    via FTP invece che sulla cartella locale.
rem  - Per evitare del tutto l'attesa: fai il Publish PRIMA di lanciare
rem    questo script; il controllo sulla data saltera' il passo da solo.
rem ----------------------------------------------------------------------
set /a ELAPSED=0
:waitpub
timeout /t 3 /nobreak >nul
call :pubcheck
if "%NEEDPUB%"=="SKIP_PUB" goto :pubdone
set /a ELAPSED+=3
if %ELAPSED% GEQ %PUB_MAXWAIT% goto :pubtimeout
set /a TICK=ELAPSED %% 15
if %TICK% EQU 0 echo   ... in attesa del Publish (%ELAPSED%s trascorsi)
goto :waitpub
:pubtimeout
echo.
echo [attenzione] attesa publish scaduta dopo %PUB_MAXWAIT%s: proseguo col build.
echo              Se il publish non e' riuscito, il build usera' l'output precedente.
goto :build
:pubdone
timeout /t 2 /nobreak >nul
echo.
echo [2. publish] Publish rilevato: output\ aggiornato. Proseguo.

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

rem --- sottoprogramma: trova Mobirise.exe -------------------------------
:findmobirise
set "MOBIRISE_EXE="
if defined MOBIRISE_EXE_PATH set "MOBIRISE_EXE=%MOBIRISE_EXE_PATH%"
if defined MOBIRISE_EXE goto :eof
if exist "%LOCALAPPDATA%\Programs\Mobirise\Mobirise.exe" set "MOBIRISE_EXE=%LOCALAPPDATA%\Programs\Mobirise\Mobirise.exe"
if not defined MOBIRISE_EXE if exist "%LOCALAPPDATA%\Mobirise\Mobirise.exe" set "MOBIRISE_EXE=%LOCALAPPDATA%\Mobirise\Mobirise.exe"
if not defined MOBIRISE_EXE if exist "%ProgramFiles%\Mobirise\Mobirise.exe" set "MOBIRISE_EXE=%ProgramFiles%\Mobirise\Mobirise.exe"
if not defined MOBIRISE_EXE if exist "%ProgramFiles(x86)%\Mobirise\Mobirise.exe" set "MOBIRISE_EXE=%ProgramFiles(x86)%\Mobirise\Mobirise.exe"
if not defined MOBIRISE_EXE for /f "delims=" %%p in ('where Mobirise.exe 2^>nul') do if not defined MOBIRISE_EXE set "MOBIRISE_EXE=%%p"
goto :eof
