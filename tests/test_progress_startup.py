"""Run the real GUI entry point from start to exit, with and without a phone."""
import os
import subprocess
import sys
from pathlib import Path

import pytest


def test_progress_counts_and_finished_state():
    from adware_scanner.progress import ProgressTracker

    t = ProgressTracker()
    t.begin("Test")
    t.update("Downloading", 20, 60, 25, 100)
    s = t.snapshot()
    assert s.overall == 30
    assert s.current == 0.25
    t.update("Installing", 60, 100)
    assert t.snapshot().current is None
    t.finish("Done")
    assert t.snapshot().overall == 100
    assert not t.snapshot().active


@pytest.mark.parametrize("mode", ["phone", "none"])
def test_gui_startup_smoke(mode):
    pytest.importorskip("PySide6")
    if os.name == "nt":
        pytest.skip("The fake ADB executable used here is for POSIX.")
    script = Path(__file__).with_name("smoke_startup.py")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    result = subprocess.run([sys.executable, str(script), mode], capture_output=True, text=True, timeout=60, env=env)
    assert result.returncode == 0, result.stdout[-4000:] + chr(10) + result.stderr[-4000:]
