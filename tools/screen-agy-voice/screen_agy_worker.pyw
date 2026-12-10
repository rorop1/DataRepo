"""
screen_agy_worker.pyw
Background GUI-less worker for AutoHotkey v2 (screen_agy_voice.ahk).

- Runs via pythonw.exe with zero visible windows (even when invoking agy.exe).
- Listens on Win32 Named Events (0% CPU while idle, no sockets/firewall prompts):
    * Local\\ScreenAgyVoice_TRIGGER : Capture current monitor -> ask agy -> speak via SAPI5
    * Local\\ScreenAgyVoice_RESET   : Immediately abort ANY stage (capture / agy / TTS) and return to IDLE
    * Local\\ScreenAgyVoice_QUIT    : Clean shutdown
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wintypes
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from PIL import ImageGrab
import pythoncom
import win32com.client


# ==============================================================================
# Configuration
# ==============================================================================
EVENT_TRIGGER_NAME = r"Local\ScreenAgyVoice_TRIGGER"
EVENT_RESET_NAME = r"Local\ScreenAgyVoice_RESET"
EVENT_QUIT_NAME = r"Local\ScreenAgyVoice_QUIT"
MUTEX_NAME = r"Local\ScreenAgyVoice_MUTEX"

AGY_EFFORT = "low"          # low | medium | high
AGY_MODEL = None            # e.g. None (default) or a specific model name
AGY_TIMEOUT_SEC = 120       # Max wait time for agy response

REFERENCE_DIR = Path(r"C:\Users\rorop1\Downloads\심리학의이해")

TTS_RATE = 1                # SAPI5 rate: -10 (slow) .. 0 (normal) .. +10 (fast)
TTS_VOLUME = 100            # 0 .. 100
TTS_PREFER_LANG = "Korean"  # Preferred SAPI5 voice substring

AGY_PROMPT_TEMPLATE = (
    "다음 스크린샷 이미지({image_path})를 읽고, "
    "참고 자료 폴더({reference_dir})에 있는 심리학 강의 PDF 자료를 근거로 하여 "
    "화면에 보이는 질문이나 핵심 내용에 대해 한국어로 간결하고 명확하게 답해줘. "
    "이전 대화 컨텍스트가 있다면 이어서 일관성 있게 답하고, "
    "음성(TTS)으로 바로 읽을 것이므로 마크다운 기호, 파일 경로, 링크, "
    "코드 블록, 특수기호 없이 자연스러운 한국어 문장으로만 답해줘."
)

SCRIPT_DIR = Path(__file__).resolve().parent
LOG_PATH = SCRIPT_DIR / "screen_agy_voice.log"
TMP_DIR = Path(tempfile.gettempdir()) / "screen_agy_voice"


# ==============================================================================
# Win32 Constants & Helpers
# ==============================================================================
kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32

WAIT_OBJECT_0 = 0x00000000
WAIT_TIMEOUT = 0x00000102
INFINITE = 0xFFFFFFFF
ERROR_ALREADY_EXISTS = 183

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200

SVSFlagsAsync = 1
SVSFPurgeBeforeSpeak = 2
MONITOR_DEFAULTTONEAREST = 2


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def setup_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # Per-monitor DPI aware
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def setup_logging() -> None:
    logging.basicConfig(
        filename=str(LOG_PATH),
        filemode="a",
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        encoding="utf-8",
    )


def find_agy_exe() -> str:
    found = shutil.which("agy") or shutil.which("agy.exe")
    if found:
        return found
    candidate = Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe"
    if candidate.is_file():
        return str(candidate)
    return "agy.exe"


def capture_active_monitor(dest_path: Path) -> Path:
    """Capture the monitor currently containing the mouse cursor."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    bbox = None
    try:
        pt = wintypes.POINT()
        if user32.GetCursorPos(ctypes.byref(pt)):
            hmon = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
            if hmon:
                mi = MONITORINFO()
                mi.cbSize = ctypes.sizeof(MONITORINFO)
                if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    r = mi.rcMonitor
                    if r.right > r.left and r.bottom > r.top:
                        bbox = (r.left, r.top, r.right, r.bottom)
    except Exception as exc:
        logging.warning("Monitor lookup failed, falling back to primary screen: %s", exc)

    img = None
    if bbox is not None:
        try:
            img = ImageGrab.grab(bbox=bbox, all_screens=True)
        except Exception as exc:
            logging.warning("Active monitor grab failed (%s), falling back to full grab", exc)
    if img is None:
        try:
            img = ImageGrab.grab(all_screens=True)
        except Exception:
            img = ImageGrab.grab()
    img.save(str(dest_path), format="PNG")
    return dest_path


def clean_text_for_tts(text: str) -> str:
    """Strip markdown, file links, URLs, and symbols so SAPI5 reads naturally."""
    if not text:
        return ""
    # Replace markdown links [label](url) -> label (unless label looks like a filename)
    def _replace_md_link(match: re.Match[str]) -> str:
        label = match.group(1).strip()
        if re.search(r"\.(png|jpg|jpeg|webp|bmp)$", label, re.IGNORECASE):
            return ""
        return label

    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _replace_md_link, text)
    # Remove raw URLs and file:/// links
    s = re.sub(r"(?:https?|file)://\S+", "", s)
    # Remove fenced code markers and inline backticks
    s = re.sub(r"```[\w-]*", "", s)
    s = s.replace("`", "")
    # Remove markdown headings, bold/italic markers, bullet prefixes
    s = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", s)
    s = re.sub(r"(?m)^\s*[-*•]\s+", "", s)
    s = re.sub(r"[*_~]+", "", s)
    # Collapse whitespace
    s = re.sub(r"\s+", " ", s).strip()
    return s


def kill_process_tree(proc: subprocess.Popen | None) -> None:
    """Terminate a process and all its children without flashing any console window."""
    if proc is None:
        return
    pid = proc.pid
    if proc.poll() is not None:
        return
    try:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            startupinfo=si,
            creationflags=CREATE_NO_WINDOW,
            timeout=5,
        )
    except Exception:
        pass
    try:
        if proc.poll() is None:
            proc.kill()
    except Exception:
        pass


class ScreenAgyWorker:
    def __init__(self) -> None:
        self.agy_exe = find_agy_exe()
        self.lock = threading.Lock()
        self.generation = 0
        self.current_proc: subprocess.Popen | None = None
        self.current_shot: Path | None = None
        self.pending_speech: tuple[int, str] | None = None
        self.conversation_id: str | None = None

        # Win32 named events (auto-reset, initially non-signaled)
        self.h_trigger = kernel32.CreateEventW(None, False, False, EVENT_TRIGGER_NAME)
        self.h_reset = kernel32.CreateEventW(None, False, False, EVENT_RESET_NAME)
        self.h_quit = kernel32.CreateEventW(None, False, False, EVENT_QUIT_NAME)
        # Internal unnamed event to wake the main STA thread when speech text is ready
        self.h_speak = kernel32.CreateEventW(None, False, False, None)

        # Initialize SAPI5 on main STA thread
        pythoncom.CoInitialize()
        self.voice = win32com.client.Dispatch("SAPI.SpVoice")
        self.voice.Rate = TTS_RATE
        self.voice.Volume = TTS_VOLUME
        self._select_preferred_voice()

    def _select_preferred_voice(self) -> None:
        try:
            voices = self.voice.GetVoices()
            for i in range(voices.Count):
                v = voices.Item(i)
                if TTS_PREFER_LANG.lower() in v.GetDescription().lower():
                    self.voice.Voice = v
                    logging.info("Selected TTS voice: %s", v.GetDescription())
                    return
        except Exception as exc:
            logging.warning("Could not select preferred voice: %s", exc)

    def stop_speech(self) -> None:
        try:
            self.voice.Speak("", SVSFlagsAsync | SVSFPurgeBeforeSpeak)
        except Exception as exc:
            logging.warning("stop_speech error: %s", exc)

    def speak_async(self, text: str) -> None:
        if not text:
            return
        try:
            self.voice.Speak(text, SVSFlagsAsync | SVSFPurgeBeforeSpeak)
        except Exception as exc:
            logging.error("speak_async error: %s", exc)

    def _cleanup_file(self, path: Path | None) -> None:
        if path is None:
            return
        try:
            if path.exists():
                path.unlink()
        except Exception:
            pass

    def reset_all(self, reason: str = "double-click") -> int:
        """Abort every active stage (capture, agy subprocess, TTS) and return to IDLE."""
        with self.lock:
            self.generation += 1
            new_gen = self.generation
            proc = self.current_proc
            self.current_proc = None
            shot = self.current_shot
            self.current_shot = None
            self.pending_speech = None

        self.stop_speech()
        kill_process_tree(proc)
        self._cleanup_file(shot)
        logging.info("Reset complete (%s). generation=%d", reason, new_gen)
        return new_gen

    def start_capture_and_ask(self) -> None:
        """Reset any previous run, then start capture -> agy -> speak for the new generation."""
        gen = self.reset_all(reason="new-trigger")
        t = threading.Thread(target=self._worker_pipeline, args=(gen,), daemon=True)
        t.start()

    def _is_stale(self, gen: int) -> bool:
        with self.lock:
            return gen != self.generation

    def _worker_pipeline(self, gen: int) -> None:
        shot_path = TMP_DIR / f"shot_{gen}_{int(time.time() * 1000)}.png"
        proc: subprocess.Popen | None = None
        try:
            # Stage 1: Capture screenshot
            if self._is_stale(gen):
                return
            logging.info("[gen=%d] Capturing screenshot...", gen)
            capture_active_monitor(shot_path)
            with self.lock:
                if gen != self.generation:
                    self._cleanup_file(shot_path)
                    return
                self.current_shot = shot_path

            # Stage 2: Ask agy (completely hidden, no console window, keeping context session)
            ref_dir_str = str(REFERENCE_DIR)
            prompt = AGY_PROMPT_TEMPLATE.format(
                image_path=str(shot_path),
                reference_dir=ref_dir_str,
            )

            with self.lock:
                conv_id = self.conversation_id

            raw_out, raw_err, rc, timed_out = self._run_agy_once(gen, prompt, shot_path, conv_id)
            if timed_out or self._is_stale(gen):
                return

            # If resuming a conversation failed, clear session and retry once as a fresh session
            if rc != 0 and conv_id is not None:
                logging.warning("[gen=%d] Resuming session %s failed (rc=%d); retrying fresh session.", gen, conv_id, rc)
                with self.lock:
                    if self.conversation_id == conv_id:
                        self.conversation_id = None
                raw_out, raw_err, rc, timed_out = self._run_agy_once(gen, prompt, shot_path, None)
                if timed_out or self._is_stale(gen):
                    return

            if rc != 0:
                logging.error("[gen=%d] agy exited %d: %s", gen, rc, raw_err)
                self._queue_speech(gen, "응답을 가져오는 중 오류가 발생했습니다.")
                return

            response_text = raw_out
            try:
                payload = json.loads(raw_out)
                new_conv_id = payload.get("conversation_id")
                if new_conv_id:
                    with self.lock:
                        self.conversation_id = new_conv_id
                response_text = str(payload.get("response") or "")
            except Exception as exc:
                logging.warning("[gen=%d] JSON parse fallback: %s", gen, exc)

            cleaned = clean_text_for_tts(response_text)
            logging.info("[gen=%d] agy response (conv=%s): %s", gen, self.conversation_id, cleaned[:200])
            if cleaned:
                self._queue_speech(gen, cleaned)

        except Exception as exc:
            logging.exception("[gen=%d] Pipeline exception: %s", gen, exc)
            if not self._is_stale(gen):
                self._queue_speech(gen, "화면 분석 중 오류가 발생했습니다.")
        finally:
            with self.lock:
                self.current_proc = None
                if self.current_shot == shot_path:
                    self.current_shot = None
            self._cleanup_file(shot_path)

    def _run_agy_once(
        self,
        gen: int,
        prompt: str,
        shot_path: Path,
        conv_id: str | None,
    ) -> tuple[str, str, int, bool]:
        """Run agy once with hidden console window. Returns (stdout, stderr, returncode, timed_out)."""
        cmd = [
            self.agy_exe,
            "--dangerously-skip-permissions",
            "--disable-slash-commands",
            "--effort",
            AGY_EFFORT,
            "--output-format",
            "json",
        ]
        if REFERENCE_DIR.is_dir():
            cmd.extend(["--add-dir", str(REFERENCE_DIR)])
        if conv_id:
            cmd.extend(["--conversation", conv_id])
        if AGY_MODEL:
            cmd.extend(["--model", AGY_MODEL])
        cmd.extend(["-p", prompt])

        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE

        run_cwd = str(REFERENCE_DIR) if REFERENCE_DIR.is_dir() else str(SCRIPT_DIR)
        logging.info("[gen=%d] Launching agy (conv=%s)...", gen, conv_id or "new")
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            cwd=run_cwd,
            startupinfo=si,
            creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP,
        )

        with self.lock:
            if gen != self.generation:
                kill_process_tree(proc)
                self._cleanup_file(shot_path)
                return "", "", -1, False
            self.current_proc = proc

        try:
            stdout_bytes, stderr_bytes = proc.communicate(timeout=AGY_TIMEOUT_SEC)
        except subprocess.TimeoutExpired:
            logging.warning("[gen=%d] agy timed out after %ds", gen, AGY_TIMEOUT_SEC)
            kill_process_tree(proc)
            if not self._is_stale(gen):
                self._queue_speech(gen, "응답 시간이 초과되었습니다.")
            return "", "", -1, True

        raw_out = stdout_bytes.decode("utf-8", errors="replace").strip()
        raw_err = stderr_bytes.decode("utf-8", errors="replace").strip()
        return raw_out, raw_err, proc.returncode, False

    def _queue_speech(self, gen: int, text: str) -> None:
        with self.lock:
            if gen != self.generation:
                return
            self.pending_speech = (gen, text)
        kernel32.SetEvent(self.h_speak)

    def run_forever(self) -> None:
        logging.info("ScreenAgyWorker started (pid=%d, agy=%s)", os.getpid(), self.agy_exe)
        handles = (wintypes.HANDLE * 4)(
            self.h_reset,
            self.h_trigger,
            self.h_speak,
            self.h_quit,
        )
        try:
            while True:
                res = kernel32.WaitForMultipleObjects(4, handles, False, INFINITE)
                if res == WAIT_OBJECT_0:  # RESET (highest priority)
                    self.reset_all(reason="event-reset")
                elif res == WAIT_OBJECT_0 + 1:  # TRIGGER
                    self.start_capture_and_ask()
                elif res == WAIT_OBJECT_0 + 2:  # SPEAK_READY
                    with self.lock:
                        item = self.pending_speech
                        self.pending_speech = None
                        cur_gen = self.generation
                    if item is not None and item[0] == cur_gen:
                        self.speak_async(item[1])
                elif res == WAIT_OBJECT_0 + 3:  # QUIT
                    logging.info("Quit event received.")
                    self.reset_all(reason="quit")
                    break
                else:
                    logging.warning("WaitForMultipleObjects returned %s", res)
                    time.sleep(0.1)
        finally:
            for h in (self.h_trigger, self.h_reset, self.h_quit, self.h_speak):
                if h:
                    kernel32.CloseHandle(h)
            pythoncom.CoUninitialize()
            logging.info("ScreenAgyWorker exited cleanly.")


def main() -> int:
    setup_dpi_awareness()
    setup_logging()

    # Ensure single instance
    h_mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        logging.info("Another ScreenAgyWorker instance is already running. Exiting.")
        if h_mutex:
            kernel32.CloseHandle(h_mutex)
        return 0

    try:
        worker = ScreenAgyWorker()
        worker.run_forever()
    finally:
        if h_mutex:
            kernel32.CloseHandle(h_mutex)
    return 0


if __name__ == "__main__":
    sys.exit(main())
