"""Windowed entry point for the standalone Windows distribution."""
import ctypes
import os
from pathlib import Path
import sys
import traceback


def main():
    directory = Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'SinglePlayerLightningStorm'
    try:
        if len(sys.argv) == 3 and sys.argv[1] == '--smoke-test':
            from tools.check_frozen import check
            check(Path(sys.argv[2]))
        else:
            from lightning_storm.app import run
            run(directory / 'saves')
    except Exception:
        directory.mkdir(parents=True, exist_ok=True)
        log = directory / 'startup-error.log'
        log.write_text(traceback.format_exc(), encoding='utf-8')
        ctypes.windll.user32.MessageBoxW(
            None, f'Lightning Storm could not start.\n\nInstall Microsoft Edge WebView2 Runtime and try again.\n\nError details: {log}',
            'Lightning Storm', 0x10)
        raise SystemExit(1)


if __name__ == '__main__':
    main()
