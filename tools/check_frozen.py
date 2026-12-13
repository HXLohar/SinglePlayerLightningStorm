"""Opt-in packaged executable smoke check, isolated from player saves."""
import ctypes
import json
from pathlib import Path
import tempfile
import time
import traceback


def check(report):
    import webview
    from lightning_storm.app import GameAPI, UI
    result = {'ok': False, 'console_window': bool(ctypes.windll.kernel32.GetConsoleWindow())}
    with tempfile.TemporaryDirectory(prefix='lightning-frozen-') as directory:
        api = GameAPI(directory, seed=42)
        window = webview.create_window('Lightning Storm · Packaged check', str(UI / 'index.html'),
                                       js_api=api, width=1050, height=740)
        api._window = window

        def verify():
            try:
                deadline = time.monotonic() + 45
                while time.monotonic() < deadline:
                    ready = window.evaluate_js("typeof state !== 'undefined' && state?.active && !busy && document.querySelectorAll('[data-bet]').length > 0 && [...document.images].every(i=>i.complete && i.naturalWidth>0)")
                    if ready:
                        break
                    time.sleep(.2)
                else:
                    raise RuntimeError('Packaged UI did not finish booting')
                from lightning_storm.core import Bets, Session, ResolvedRound, read_session
                seen = set()
                with Session(Path(directory) / 'round-check') as session:
                    for index in range(1000):
                        wheel, bonus, assignments = api._model.draw()
                        resolved = bonus.resolved(wheel, 0) if bonus else ResolvedRound(wheel)
                        session.record_round(str(index), Bets(10, (1,) + (0,) * 19), resolved)
                        seen.add(wheel.bonus or 'BadBeat')
                        if len(seen) == 6:
                            break
                    path = session.path
                read_session(path)
                assert len(seen) == 6, seen
                assert not result['console_window']
                result.update(ok=True, outcomes=sorted(seen), ui_ready=True,
                              renderer='EdgeChromium', window=[1050, 740])
            except Exception:
                result['error'] = traceback.format_exc()
            finally:
                report.write_text(json.dumps(result, indent=2), encoding='utf-8')
                window.destroy()

        try:
            webview.start(verify, gui='edgechromium', private_mode=True)
        finally:
            api._close()
