# Windows standalone release

Download `LightningStorm.exe` from the public GitHub Release and double-click it.
Python and the game assets are embedded. The executable uses the Windows GUI
subsystem (`console=False`) so launching it does not create a command prompt.
Windows 10/11 x64 and Microsoft Edge WebView2 Runtime are required.

Saves, achievements and preferences live in
`%LOCALAPPDATA%\SinglePlayerLightningStorm\saves`, independent of the working
directory. Existing source-checkout saves are not moved automatically. Startup
exceptions display a message box and write `startup-error.log` in the parent
application data directory. The executable is not code signed.

## Rebuild

From the project root with Python 3.13 x64:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm LightningStorm.spec
```

Output: `dist/LightningStorm.exe`. No player saves are bundled.
The opt-in smoke check uses temporary saves and closes its test window:

```powershell
.\dist\LightningStorm.exe --smoke-test C:\absolute\path\report.json
```

The report checks the actual frozen executable's lack of a console, EdgeChromium
UI boot at 1050×740, loaded local images, all six sampled outcomes and a reconciled
SQLite ledger. This is a startup/core smoke check, not a full animation walkthrough.
