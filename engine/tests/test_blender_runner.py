import threading
import time

import pytest

from assetforge_engine import blender

INSTALLS = blender.detect()
pytestmark = pytest.mark.skipif(not INSTALLS, reason="Blender not installed")


def _sleep_script(tmp_path):
    p = tmp_path / "sleep.py"
    p.write_text("import time\nprint('started', flush=True)\ntime.sleep(60)\n")
    return p


def test_cancel_kills_blender(tmp_path):
    cancel = threading.Event()
    threading.Timer(3.0, cancel.set).start()
    t0 = time.time()
    with pytest.raises(blender.Canceled):
        blender.run_script(INSTALLS[0].path, _sleep_script(tmp_path), [], cwd=tmp_path, timeout=120,
                           on_line=lambda _l: None, cancel=cancel)
    assert time.time() - t0 < 20


def test_timeout_kills_blender(tmp_path):
    t0 = time.time()
    with pytest.raises(blender.BlenderRunError, match="timeout"):
        blender.run_script(INSTALLS[0].path, _sleep_script(tmp_path), [], cwd=tmp_path, timeout=4,
                           on_line=lambda _l: None, cancel=threading.Event())
    assert time.time() - t0 < 20


def test_detect_reports_version():
    assert INSTALLS[0].major >= 3 and INSTALLS[0].version.count(".") == 2
