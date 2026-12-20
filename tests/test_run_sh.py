import os
import shutil
import stat
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_run_sh_explains_when_python_is_too_old(tmp_path):
    """No uv and only an old python3: stop with a clear message instead of crashing on import later."""
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin" / "python3"
    fake.write_text("#!/bin/sh\n[ \"$1\" = \"--version\" ] && echo 'Python 3.9.6'\nexit 1\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    for name in ("run.sh", "requirements.txt", ".env.example"):
        shutil.copy(ROOT / name, tmp_path / name)
    env = {"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "HOME": str(tmp_path)}
    r = subprocess.run(["bash", str(tmp_path / "run.sh")], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert r.returncode != 0
    assert "Python 3.10" in r.stdout + r.stderr
    assert not (tmp_path / ".venv").exists()
