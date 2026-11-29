import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from assetforge_engine import providers as _prov  # noqa: E402


@pytest.fixture(autouse=True)
def _no_real_providers(monkeypatch, request):
    """Tests must never reach a real AI CLI or API: every real adapter reports itself unavailable.
    Tests that need AI register fakes explicitly via monkeypatch.setitem(PROVIDER_CLASSES, ...)."""
    if request.node.get_closest_marker("real_problems"):
        return  # test inspects configuration messages only; it never calls a provider
    for cls in list(_prov.PROVIDER_CLASSES.values()):
        monkeypatch.setattr(cls, "problems", lambda self: ["disabled in tests"])


def pytest_configure(config):
    config.addinivalue_line("markers", "real_problems: keep real provider problems() (configuration checks only)")
