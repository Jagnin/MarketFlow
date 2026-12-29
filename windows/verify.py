"""Exercise the *actual* installer without writing normal shortcuts, registry or user data."""

import ctypes
import http.client
import json
import os
import queue
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from release import check_source, digest, validate_installer

from build import HERE, NAME, OUT, ROOT, VERSION, audit

HOST = "127.0.0.1"


def check(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def isolated(folder: Path) -> dict[str, str]:
    # Emulate a user without Python, pip, Node.js, Git or an existing workspace.
    keep = {"WINDIR", "SYSTEMROOT", "COMSPEC", "SYSTEMDRIVE", "PROCESSOR_ARCHITECTURE"}
    env = {k: v for k, v in os.environ.items() if k.upper() in keep}
    system = Path(env["SYSTEMROOT"])
    env["PATH"] = os.pathsep.join([str(system / "System32"), str(system)])
    for key in ("USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP"):
        path = folder / key
        path.mkdir(exist_ok=True)
        env[key] = str(path)
    return env


def run(exe: Path, env: dict[str, str], *args: str, success: bool = True) -> str:
    completed = subprocess.run(
        [exe, *args],
        cwd=exe.parent,
        env=env,
        timeout=100,
        capture_output=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    text = completed.stdout.decode("utf-8", errors="replace").strip()
    check(
        (completed.returncode == 0) == success,
        f"{exe.name} returned {completed.returncode}: {text[:80]}",
    )
    return text


def get(port: int, endpoint: str):
    conn = http.client.HTTPConnection(HOST, port, timeout=8)
    try:
        conn.request("GET", endpoint)
        response = conn.getresponse()
        check(response.status == 200, f"{endpoint} was unavailable")
        return json.loads(response.read())
    finally:
        conn.close()


@contextmanager
def server(app: Path, env: dict[str, str]):
    child = subprocess.Popen(
        [app / "runtime/python.exe", "-I", "-B", "-u", app / "desktop.py"],
        cwd=app,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    lines = queue.Queue()
    threading.Thread(target=lambda: lines.put(child.stdout.readline()), daemon=True).start()
    try:
        line = lines.get(timeout=40).decode("ascii").strip()
        check(line.startswith("READY "), "No ready signal from embedded server: " + line[:40])
        port = int(line.split()[1])
        check(get(port, "/api/health")["status"] == "ok", "Wrong service")
        yield port
    finally:
        if child.poll() is None:
            # Closing the lifetime pipe emulates a tray process exiting unexpectedly.
            child.stdin.close()
        code = child.wait(timeout=40)
        child.stdout.close()
        check(code == 0, f"Unclean server exit: {code}")


def test_locked(installer: Path, launcher: Path, env: dict[str, str]):
    win = ctypes.WinDLL("kernel32", use_last_error=True)
    win.CreateMutexW.restype = ctypes.c_void_p
    handle = win.CreateMutexW(None, True, "Local\\MarketFlow.Desktop.1")
    existing = ctypes.get_last_error() == 183
    check(bool(handle), "Could not reserve desktop mutex")
    try:
        check(not existing, "Close MarketFlow from its tray icon before verifying the build")
        check(
            run(launcher, env, "--smoke-test", success=False) == "ERROR running",
            "A second desktop instance did not detect the first",
        )
        run(installer, env, "/S", "/VERIFY", success=False)
    finally:
        if not existing:
            win.ReleaseMutex(ctypes.c_void_p(handle))
        win.CloseHandle(ctypes.c_void_p(handle))


def test(folder: Path):
    env = isolated(folder)
    installer = folder / NAME
    expected = validate_installer(ROOT, check_source(ROOT), OUT / NAME)
    shutil.copyfile(OUT / NAME, installer)
    check(digest(installer) == expected, "Installer checksum mismatch")
    install = folder / "InstallTest"
    app = install / "app"
    launcher = app / "MarketFlow.exe"
    home = Path(env["LOCALAPPDATA"]) / "MarketFlow/UserData"
    print("Testing installer in a temporary Windows profile...", flush=True)
    run(installer, env, "/S", "/VERIFY")
    for name in (
        "verify.sandbox",
        "Uninstall.exe",
        "Desktop/MarketFlow.lnk",
        "Menu/MarketFlow.lnk",
        "app/MarketFlow.exe",
        "app/.env.example",
        "app/THIRD-PARTY-NOTICES.txt",
        "app/runtime/LICENSE.txt",
    ):
        check((install / name).is_file(), f"Missing {name}")
    check(
        (app / "marketflow.package").read_text().strip() == VERSION,
        "Unexpected application version",
    )
    audit(app)
    test_locked(installer, launcher, env)
    with socket.socket() as occupied:
        try:
            occupied.bind((HOST, 17860))
            occupied.listen()
        except OSError:
            pass  # The port is already in use or reserved.
        status = run(launcher, env, "--smoke-test")
        check(status.startswith("READY ") and status != "READY 17860", "Port fallback failed")
    print(
        "Native launcher: single instance, upgrade guard, fallback and graceful shutdown passed.",
        flush=True,
    )
    check(
        (home / ".env.example").is_file() and not (home / ".env").exists(),
        "Invalid initial profile",
    )
    with server(app, env) as port:
        check(not get(port, "/api/products/1/drafts")["enabled"], "Unexpected model")
        subprocess.run(
            ["node.exe", HERE / "verify_ui.cjs", str(port), ROOT / "build/windows-welcome.png"],
            cwd=ROOT,
            check=True,
            timeout=80,
        )
    (home / ".env").write_text("MARKETFLOW_GENERATOR=mock\nMARKETFLOW_DAILY_BUDGET=2.50\n", "ascii")
    database = home / "var/marketflow.sqlite3"
    before = digest(database)
    run(installer, env, "/S", "/VERIFY")
    check(digest(database) == before, "Upgrade modified user data")
    with server(app, env) as port:
        desk = get(port, "/api/products/1/drafts")
        check(
            len(desk["drafts"]) == 2 and desk["budget"]["daily_limit"] == 2500000,
            "Upgrade lost data or settings",
        )
    (home / ".env").write_text("MARKETFLOW_DAILY_BUDGET=invalid\n", "ascii")
    check(
        run(launcher, env, "--smoke-test", success=False) == "ERROR config",
        "Missing configuration diagnostic",
    )
    before = digest(database)
    run(install / "Uninstall.exe", env, "/S")
    for _ in range(150):
        if not install.exists():
            break
        time.sleep(0.2)
    check(not install.exists(), "Uninstaller left application files")
    check(digest(database) == before and (home / ".env").exists(), "Uninstall modified user data")
    print("Reinstall, invalid config, data retention and uninstall passed.", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT / "build", prefix="安装 验收-") as root:
        test(Path(root))
