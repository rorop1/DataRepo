"""Vector Toolkit Viewer Control TUI.

Easy toggle for:
- Local Vector Toolkit Viewer HTTP server (127.0.0.1:8765)
- Public Mobile HTTPS proxy via Tailscale Funnel (:8443 -> 127.0.0.1:8765)

Never touches other Tailscale Serve/Funnel ports (e.g., :443).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

if os.name == "nt":
    import msvcrt

TOOLKIT_DIR = Path(__file__).resolve().parent
SERVER_SCRIPT = TOOLKIT_DIR / "viewer_server.py"
LOCAL_HOST = "127.0.0.1"
LOCAL_PORT = 8765
FUNNEL_PORT = 8443
DEFAULT_TS_HOST = os.getenv("VECTOR_VIEWER_TS_HOST", "localhost")

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

console = Console()


def _run(cmd: list[str], timeout: float = 10.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", f"Command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return 124, "", f"Timeout running: {' '.join(cmd)}"


def get_tailscale_host() -> str:
    rc, out, _ = _run(["tailscale", "status", "--json"], timeout=5.0)
    if rc == 0 and out:
        try:
            data = json.loads(out)
            dns_name = (data.get("Self") or {}).get("DNSName") or ""
            dns_name = dns_name.rstrip(".")
            if dns_name:
                return dns_name
        except Exception:
            pass
    return DEFAULT_TS_HOST


def get_server_pids() -> list[int]:
    if os.name != "nt":
        return []
    ps_cmd = (
        "Get-CimInstance Win32_Process | "
        "Where-Object { $_.Name -like 'python*' -and $_.CommandLine -like '*vector_toolkit*viewer_server.py*' } | "
        "Select-Object -ExpandProperty ProcessId"
    )
    rc, out, _ = _run(["powershell", "-NoProfile", "-Command", ps_cmd], timeout=6.0)
    if rc != 0 or not out:
        return []
    pids: list[int] = []
    for line in out.splitlines():
        line = line.strip()
        if line.isdigit():
            pids.append(int(line))
    return pids


def check_http(url: str, timeout: float = 3.0) -> tuple[bool, int | None, int | None, str]:
    start = time.perf_counter()
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            ms = int((time.perf_counter() - start) * 1000)
            return True, resp.status, ms, f"{len(body)} bytes"
    except urllib.error.HTTPError as exc:
        ms = int((time.perf_counter() - start) * 1000)
        return False, exc.code, ms, str(exc)
    except Exception as exc:
        ms = int((time.perf_counter() - start) * 1000)
        return False, None, ms, str(exc)


def get_funnel_8443_status() -> bool:
    rc, out, err = _run(["tailscale", "funnel", "status"], timeout=5.0)
    combined = f"{out}\n{err}"
    return f":{FUNNEL_PORT}" in combined and f":{LOCAL_PORT}" in combined


def get_status() -> dict[str, Any]:
    ts_host = get_tailscale_host()
    pids = get_server_pids()
    local_ok, local_code, local_ms, _ = check_http(
        f"http://{LOCAL_HOST}:{LOCAL_PORT}/api/health", timeout=1.5
    )
    funnel_on = get_funnel_8443_status()
    return {
        "pids": pids,
        "server_on": bool(pids) or local_ok,
        "local_ok": local_ok,
        "local_code": local_code,
        "local_ms": local_ms,
        "funnel_on": funnel_on,
        "local_url": f"http://{LOCAL_HOST}:{LOCAL_PORT}/",
        "mobile_url": f"https://{ts_host}:{FUNNEL_PORT}/",
    }


def start_server() -> str:
    pids = get_server_pids()
    if pids:
        return f"로컬 서버가 이미 실행 중입니다 (PID: {', '.join(map(str, pids))})."

    creationflags = 0
    if os.name == "nt":
        creationflags = (
            subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.CREATE_NO_WINDOW
        )

    subprocess.Popen(
        [sys.executable, str(SERVER_SCRIPT), "--host", LOCAL_HOST, "--port", str(LOCAL_PORT)],
        cwd=str(TOOLKIT_DIR.parent),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
    )

    for _ in range(25):
        ok, _, ms, _ = check_http(f"http://{LOCAL_HOST}:{LOCAL_PORT}/api/health", timeout=1.0)
        if ok:
            pids = get_server_pids()
            pid_str = ", ".join(map(str, pids)) if pids else "?"
            return f"로컬 서버 시작 완료 (PID: {pid_str}, {ms} ms)."
        time.sleep(0.2)

    return "로컬 서버 프로세스를 시작했지만 아직 응답이 없습니다. 잠시 후 [r]로 확인해 주세요."


def stop_server() -> str:
    pids = get_server_pids()
    if not pids:
        return "실행 중인 로컬 서버가 없습니다."
    stopped: list[str] = []
    for pid in pids:
        rc, _, _ = _run(
            ["powershell", "-NoProfile", "-Command", f"Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue"],
            timeout=5.0,
        )
        if rc == 0:
            stopped.append(str(pid))
    for _ in range(15):
        if not get_server_pids():
            break
        time.sleep(0.15)
    return f"로컬 서버 종료 완료 (PID: {', '.join(stopped)})."


def start_funnel() -> str:
    rc, out, err = _run(
        ["tailscale", "funnel", "--bg", f"--https={FUNNEL_PORT}", f"http://{LOCAL_HOST}:{LOCAL_PORT}"],
        timeout=10.0,
    )
    if rc == 0:
        return f"모바일 HTTPS (Funnel :{FUNNEL_PORT}) 활성화 완료."
    return f"Funnel 활성화 실패 (code={rc}): {err or out}"


def stop_funnel() -> str:
    rc, out, err = _run(
        ["tailscale", "funnel", f"--https={FUNNEL_PORT}", "off"],
        timeout=10.0,
    )
    if rc == 0:
        return f"모바일 HTTPS (Funnel :{FUNNEL_PORT}) 비활성화 완료."
    return f"Funnel 비활성화 실패 (code={rc}): {err or out}"


def restart_services(st: dict[str, Any]) -> str:
    lines: list[str] = []
    if st["funnel_on"]:
        lines.append(stop_funnel())
        if st["server_on"]:
            lines.append(stop_server())
        lines.append(start_server())
        lines.append(start_funnel())
    elif st["server_on"]:
        lines.append(stop_server())
        lines.append(start_server())
    else:
        lines.append("실행 중인 서비스가 없어 로컬 서버를 시작합니다.")
        lines.append(start_server())
    return "\n".join(lines)


def copy_to_clipboard(text: str) -> str:
    if os.name != "nt":
        return "클립보드 복사는 Windows에서만 지원됩니다."
    try:
        proc = subprocess.run(
            ["clip"],
            input=text,
            text=True,
            encoding="utf-8",
            timeout=3.0,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if proc.returncode == 0:
            return f"클립보드에 복사됨: {text}"
    except Exception as exc:
        return f"클립보드 복사 실패: {exc}"
    return "클립보드 복사 실패."


def run_smoke_test(st: dict[str, Any]) -> str:
    lines: list[str] = []
    for label, url in [
        ("로컬 /", f"http://{LOCAL_HOST}:{LOCAL_PORT}/"),
        ("로컬 /api/health", f"http://{LOCAL_HOST}:{LOCAL_PORT}/api/health"),
    ]:
        ok, code, ms, detail = check_http(url, timeout=3.0)
        mark = "OK" if ok else "FAIL"
        lines.append(f"{label}: {mark} ({code}, {ms}ms, {detail})")

    if st["funnel_on"]:
        base = st["mobile_url"].rstrip("/")
        for label, path in [("모바일 /", "/"), ("모바일 /api/health", "/api/health")]:
            ok, code, ms, detail = check_http(f"{base}{path}", timeout=8.0)
            mark = "OK" if ok else "FAIL"
            lines.append(f"{label}: {mark} ({code}, {ms}ms, {detail})")
    else:
        lines.append("모바일 HTTPS: OFF 상태라 생략됨")
    return "\n".join(lines)


def render_ui(st: dict[str, Any], message: str) -> None:
    console.clear()

    server_badge = (
        f"[bold green]● ON[/] (PID: {', '.join(map(str, st['pids'])) or '?'}, {st['local_ms']}ms)"
        if st["server_on"]
        else "[bold red]○ OFF[/]"
    )
    funnel_badge = (
        "[bold green]● ON[/] [yellow](인터넷 공개 중 — 미사용 시 끄기 권장)[/]"
        if st["funnel_on"]
        else "[bold dim]○ OFF[/] (외부 차단됨)"
    )

    table = Table(box=box.ROUNDED, show_header=False, expand=True, padding=(0, 1))
    table.add_column("항목", style="bold cyan", width=22)
    table.add_column("상태 / 주소")
    table.add_row("로컬 서버 (8765)", server_badge)
    table.add_row("모바일 HTTPS (8443)", funnel_badge)
    table.add_row("PC 접속 주소", f"[link={st['local_url']}]{st['local_url']}[/link]")
    table.add_row(
        "모바일 접속 주소",
        f"[bold underline green]{st['mobile_url']}[/]" if st["funnel_on"] else f"[dim]{st['mobile_url']} (꺼짐)[/]",
    )

    console.print(
        Panel(
            table,
            title="[bold white]Vector Toolkit 4문항 탐색기 제어 TUI[/]",
            subtitle="[dim]Tailscale :443 등 다른 포트는 건드리지 않음[/]",
            border_style="bright_blue",
        )
    )

    all_on = st["server_on"] and st["funnel_on"]
    toggle_label = "전체 끄기 (서버 + 모바일 HTTPS)" if all_on else "전체 켜기 (서버 + 모바일 HTTPS)"
    restart_label = (
        "재시작 (로컬 서버 + 모바일 HTTPS 껐다 켜기)"
        if st["funnel_on"]
        else ("재시작 (로컬 서버만 껐다 켜기)" if st["server_on"] else "로컬 서버 시작 (현재 꺼짐)")
    )

    menu = Text()
    menu.append("  [1] ", style="bold yellow")
    menu.append(f"{toggle_label}\n")
    menu.append("  [2 / l] ", style="bold cyan")
    menu.append(f"로컬 서버만 {'끄기' if st['server_on'] else '켜기'} (127.0.0.1:8765)\n")
    menu.append("  [3 / m] ", style="bold cyan")
    menu.append(f"모바일 HTTPS만 {'끄기' if st['funnel_on'] else '켜기'} (Funnel :8443)\n")
    menu.append("  [4] ", style="bold magenta")
    menu.append("모바일 URL 클립보드 복사\n")
    menu.append("  [5] ", style="bold magenta")
    menu.append("스모크 테스트 실행\n")
    menu.append("  [6] ", style="bold green")
    menu.append(f"{restart_label}\n")
    menu.append("  [r] ", style="bold white")
    menu.append("상태 새로고침   ")
    menu.append("[x] ", style="bold red")
    menu.append("다 끄고 종료   ")
    menu.append("[q] ", style="bold dim")
    menu.append("상태 유지하고 TUI만 종료")

    console.print(Panel(menu, title="[bold]단축키 (Enter 없이 바로 입력)[/]", border_style="dim"))

    if message:
        console.print(Panel(message, title="[bold]최근 결과[/]", border_style="green"))


def read_key() -> str:
    if os.name == "nt" and sys.stdin.isatty():
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            msvcrt.getwch()
            return ""
        return ch.lower()
    try:
        return input("\n키 입력 > ").strip().lower()[:1]
    except (EOFError, KeyboardInterrupt):
        return "q"


def run_tui() -> int:
    message = "준비 완료. [1]을 누르면 로컬 서버와 모바일 HTTPS를 한 번에 켜고 끌 수 있습니다."
    while True:
        st = get_status()
        render_ui(st, message)
        key = read_key()
        if key == "1":
            if st["server_on"] and st["funnel_on"]:
                m1 = stop_funnel()
                m2 = stop_server()
                message = f"{m1}\n{m2}"
            else:
                m1 = start_server()
                m2 = start_funnel()
                message = f"{m1}\n{m2}"
        elif key in ("2", "l"):
            message = stop_server() if st["server_on"] else start_server()
        elif key in ("3", "m"):
            message = stop_funnel() if st["funnel_on"] else start_funnel()
        elif key == "4":
            message = copy_to_clipboard(st["mobile_url"])
        elif key == "5":
            message = run_smoke_test(st)
        elif key == "6":
            message = restart_services(st)
        elif key == "r":
            message = "상태를 새로고침했습니다."
        elif key == "x":
            m1 = stop_funnel() if st["funnel_on"] else "Funnel 이미 꺼짐."
            m2 = stop_server() if st["server_on"] else "로컬 서버 이미 꺼짐."
            console.print(f"\n[yellow]{m1}[/]\n[yellow]{m2}[/]\n[bold]종료합니다.[/]")
            return 0
        elif key in ("q", "\x03"):
            console.print("\n[dim]현재 서버/Funnel 상태를 유지하고 TUI를 종료합니다.[/]")
            return 0
        else:
            message = "알 수 없는 키입니다. [1~6, r, x, q] 중에서 눌러주세요."


def main() -> int:
    parser = argparse.ArgumentParser(description="Vector Toolkit Viewer TUI & Quick Controller")
    parser.add_argument(
        "action",
        nargs="?",
        choices=[
            "tui",
            "on",
            "off",
            "local-on",
            "local-off",
            "mobile-on",
            "mobile-off",
            "restart",
            "status",
            "smoke",
        ],
        default="tui",
        help="tui (default), on, off, local-on, local-off, mobile-on, mobile-off, restart, status, smoke",
    )
    args = parser.parse_args()

    if args.action == "tui":
        return run_tui()
    if args.action == "on":
        print(start_server())
        print(start_funnel())
        st = get_status()
        print(f"Mobile URL: {st['mobile_url']}")
        return 0
    if args.action == "off":
        print(stop_funnel())
        print(stop_server())
        return 0
    if args.action == "local-on":
        print(start_server())
        return 0
    if args.action == "local-off":
        print(stop_server())
        return 0
    if args.action == "mobile-on":
        print(start_funnel())
        st = get_status()
        print(f"Mobile URL: {st['mobile_url']}")
        return 0
    if args.action == "mobile-off":
        print(stop_funnel())
        return 0
    if args.action == "restart":
        st = get_status()
        print(restart_services(st))
        return 0
    if args.action == "status":
        st = get_status()
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0
    if args.action == "smoke":
        st = get_status()
        print(run_smoke_test(st))
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
