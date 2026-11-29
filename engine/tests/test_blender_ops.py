import json
import subprocess

import pytest

from assetforge_engine import blender
from assetforge_engine.config import TOOLKIT_DIR

INSTALLS = blender.detect()


@pytest.mark.skipif(not INSTALLS, reason="Blender not installed")
def test_every_op_builds_healthy_geometry(tmp_path):
    out = tmp_path / "smoke.json"
    script = TOOLKIT_DIR.parent / "tests" / "blender_ops_smoke.py"
    subprocess.run([INSTALLS[0].path, "-b", "--factory-startup", "--python-exit-code", "3", "--python", str(script), "--", str(TOOLKIT_DIR), str(out)],
                   capture_output=True, timeout=600, check=True)
    results = json.loads(out.read_text())
    bad = [r for r in results if not r["ok"]]
    assert not bad, bad[:3]
    assert len({r["op"] for r in results}) >= 28
