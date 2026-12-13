# Build with: .venv\Scripts\python.exe -m PyInstaller --clean --noconfirm LightningStorm.spec
from pathlib import Path

root = Path(SPECPATH)
a = Analysis(
    [str(root / 'desktop_launcher.py')], pathex=[str(root)],
    binaries=[], datas=[(str(root / 'lightning_storm' / 'ui'), 'lightning_storm/ui'),
                        (str(root / 'lightning_storm' / 'achievements.csv'), 'lightning_storm'),
                        (str(root / 'data'), 'data')],
    hiddenimports=['webview.platforms.edgechromium'],
    hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='LightningStorm',
          debug=False, bootloader_ignore_signals=False, strip=False, upx=False,
          console=False, disable_windowed_traceback=True)
