"""aw-agent: registers this employee PC with the central server and runs the watchers.

    aw-agent register --server http://192.168.1.10:5600
    aw-agent run      [--server URL]     register (refresh token) + run watchers
    aw-agent status
    aw-agent unregister

The admin must first add the employee in the dashboard with this PC's IP
address. Registration needs no employee login: the server matches the PC by
its IP and returns the client ID and device token the watchers use.
"""

import argparse
import logging
import subprocess
import sys
import time
from typing import Dict, List, Optional

import requests

from . import agent_config, identity
from .agent_config import AgentConfig

logger = logging.getLogger("aw-agent")

RESTART_DELAY = 10.0


class RegistrationError(Exception):
    pass


def register(server: str, session: Optional[requests.Session] = None) -> AgentConfig:
    """Register this PC by IP and save agent.toml. Returns the saved config."""
    server = server.rstrip("/")
    existing = agent_config.load()
    payload = {
        "machine_guid": identity.machine_guid(),
        "hostname": identity.hostname(),
        "local_ips": identity.local_ips(server),
        "windows_user": identity.windows_user(),
    }
    http = session or requests
    try:
        response = http.post(f"{server}/api/0/agent/register", json=payload, timeout=15)
    except requests.RequestException as e:
        raise RegistrationError(f"Cannot reach the server at {server}: {e}") from e
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.status_code != 200:
        raise RegistrationError(body.get("error") or f"Server replied {response.status_code}")

    config = AgentConfig(
        server=server,
        client_id=body["client_id"],
        token=body["token"],
        status=body.get("status", ""),
        employee_id=(body.get("employee") or {}).get("id", ""),
        employee_name=(body.get("employee") or {}).get("name") or "",
        watchers=existing.watchers if existing else list(agent_config.DEFAULT_WATCHERS),
    )
    agent_config.save(config)
    return config


_job = None


def _kill_on_close_job():
    """A Windows Job Object that kills all member processes when the agent exits.

    Without it, watchers would keep running (orphaned) if the agent is killed.
    """
    global _job
    if _job is not None or sys.platform != "win32":
        return _job
    import ctypes
    from ctypes import wintypes

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class BASIC_LIMIT(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong),
                    ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wintypes.DWORD),
                    ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t),
                    ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t),
                    ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class EXTENDED_LIMIT(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC_LIMIT), ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = EXTENDED_LIMIT()
    info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    kernel32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info),
                                     ctypes.sizeof(info))
    _job = job
    return _job


def _assign_to_job(proc: subprocess.Popen) -> None:
    job = _kill_on_close_job()
    if not job:
        return
    import ctypes
    from ctypes import wintypes

    ctypes.windll.kernel32.AssignProcessToJobObject(wintypes.HANDLE(job),
                                                    wintypes.HANDLE(int(proc._handle)))


def watcher_command(module: str) -> List[str]:
    """Command line that runs one watcher module.

    In the PyInstaller build there is no Python interpreter: the agent exe runs
    the watcher itself via the hidden "watcher" subcommand.
    """
    if getattr(sys, "frozen", False):
        return [sys.executable, "watcher", module]
    return [sys.executable, "-m", module]


def _start(module: str) -> Optional[subprocess.Popen]:
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        proc = subprocess.Popen(watcher_command(module), creationflags=flags)
    except OSError:
        logger.exception("Could not start %s", module)
        return None
    try:
        _assign_to_job(proc)
    except Exception:  # noqa: BLE001 - best effort; terminate() still runs on exit
        logger.debug("Could not add %s to the job object", module, exc_info=True)
    return proc


def run_watcher_module(module: str) -> int:
    """Run a watcher's main() in this process (used by the frozen exe)."""
    import importlib

    if module not in agent_config.DEFAULT_WATCHERS:
        print(f"Unknown watcher {module}", file=sys.stderr)
        return 2
    sys.argv = [module]
    entry = importlib.import_module(module).main
    if not callable(entry):  # aw_watcher_input exposes its main *module*
        entry = entry.main
    entry()
    return 0


def run_watchers(watchers: List[str], stop_after: Optional[float] = None) -> None:
    """Start each watcher and restart it if it exits, until interrupted."""
    procs: Dict[str, Optional[subprocess.Popen]] = {m: _start(m) for m in watchers}
    restart_at: Dict[str, float] = {}
    started = time.monotonic()
    try:
        while stop_after is None or time.monotonic() - started < stop_after:
            time.sleep(2)
            for module, proc in procs.items():
                if proc is not None and proc.poll() is None:
                    continue
                now = time.monotonic()
                if module not in restart_at:
                    code = proc.returncode if proc else "not started"
                    logger.warning("%s exited (%s); restarting in %ss", module, code, RESTART_DELAY)
                    restart_at[module] = now + RESTART_DELAY
                elif now >= restart_at[module]:
                    del restart_at[module]
                    procs[module] = _start(module)
    finally:
        for proc in procs.values():
            if proc is not None and proc.poll() is None:
                proc.terminate()


def _print_config(config: Optional[AgentConfig]) -> None:
    if config is None:
        print("Not registered. Run: aw-agent register --server http://<server-ip>:5600")
        return
    print(f"Server:      {config.server}")
    print(f"Employee:    {config.employee_id} {config.employee_name}")
    print(f"Client ID:   {config.client_id}")
    print(f"Status:      {config.status or 'unknown'}")
    print(f"Watchers:    {', '.join(config.watchers)}")
    print(f"Config file: {agent_config.config_path()}")


def _hide_own_console() -> None:
    """Hide the console window of the packaged exe when it owns that window.

    The exe is built as a console app so register/status print and return exit
    codes. Started from the Startup shortcut it gets a console of its own,
    which is hidden here; started from a terminal it shares that terminal's
    console, which is left alone.
    """
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    import ctypes

    kernel32 = ctypes.windll.kernel32
    hwnd = kernel32.GetConsoleWindow()
    if not hwnd:
        return
    pids = (ctypes.c_uint32 * 4)()
    if kernel32.GetConsoleProcessList(pids, 4) <= 1:  # only this process
        ctypes.windll.user32.ShowWindow(hwnd, 0)  # SW_HIDE


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="aw-agent", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p_reg = sub.add_parser("register", help="register this PC with the central server")
    p_reg.add_argument("--server", required=True, help="e.g. http://192.168.1.10:5600")
    p_run = sub.add_parser("run", help="register (refresh token) and run all watchers")
    p_run.add_argument("--server", help="defaults to the server in agent.toml")
    sub.add_parser("status", help="show this PC's registration")
    sub.add_parser("unregister", help="delete agent.toml (watchers report locally again)")
    p_w = sub.add_parser("watcher", help=argparse.SUPPRESS)
    p_w.add_argument("module")
    args = parser.parse_args(argv)
    if args.command == "watcher":
        return run_watcher_module(args.module)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

    if args.command == "status":
        _print_config(agent_config.load())
        return 0
    if args.command == "unregister":
        print("Removed agent.toml." if agent_config.delete() else "Not registered.")
        return 0

    server = args.server or (agent_config.load() or AgentConfig(server="")).server
    if not server:
        print("No server given. Use --server http://<server-ip>:5600", file=sys.stderr)
        return 2
    try:
        config = register(server)
    except RegistrationError as e:
        print(f"Registration failed: {e}", file=sys.stderr)
        return 1
    _print_config(config)
    if config.status == "pending":
        print("\nThis PC is waiting for admin approval; data is queued until then.")

    if args.command == "run":
        _hide_own_console()
        try:
            run_watchers(config.watchers)
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
