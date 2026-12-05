"""Process helpers shared by desktop and background entry points."""
import shutil
import subprocess
import sys
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
WINDOWS_NO_WINDOW = 0x08000000


def pythonw():
    """Find an interpreter, avoiding the bundled executable in frozen builds."""
    if getattr(sys, "frozen", False):
        for name in ("pythonw", "python"):
            exe = shutil.which(name)
            if not exe:
                continue
            if name == "python":
                candidate = Path(exe).with_name("pythonw.exe")
                if candidate.exists():
                    return str(candidate)
            return exe
        return ""
    candidate = Path(sys.executable).with_name("pythonw.exe")
    return str(candidate) if candidate.exists() else sys.executable


def terminate(proc, timeout=5, windows=None):
    """Stop the Windows process tree as before; terminate a Unix child gracefully."""
    if windows is None:
        windows = sys.platform == "win32"
    if windows:
        try:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           capture_output=True, timeout=15, creationflags=NO_WINDOW)
        except Exception:
            proc.kill()
        return
    proc.terminate()
    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
