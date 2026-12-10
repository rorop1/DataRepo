#Requires AutoHotkey v2.0
#SingleInstance Force
#NoTrayIcon
Persistent

; ==============================================================================
; screen_agy_voice.ahk
; Completely invisible AutoHotkey v2 listener for screen_agy_worker.pyw
;
; Controls:
;   - Hold Left Click for 2 seconds : Screenshot current monitor -> agy -> Korean TTS
;   - Double Left Click             : Immediately reset ANY stage (capture / agy / TTS) to IDLE
;   - Ctrl + Alt + Shift + Q        : Exit both AHK and the background .pyw worker
; ==============================================================================

global HOLD_MS := 2000
global DBLCLICK_MS := Min(DllCall("GetDoubleClickTime", "UInt"), 450)
global MAX_DRAG_PX := 0  ; 0 = allow any mouse movement during 2s hold; set e.g. 25 to ignore drags

global EVENT_TRIGGER := "Local\ScreenAgyVoice_TRIGGER"
global EVENT_RESET   := "Local\ScreenAgyVoice_RESET"
global EVENT_QUIT    := "Local\ScreenAgyVoice_QUIT"
global EVENT_MODIFY_STATE := 0x0002

global WORKER_SCRIPT := A_ScriptDir "\screen_agy_worker.pyw"
global PYTHONW_EXE   := ResolvePythonw()

global lastDownTick := 0
global downX := 0
global downY := 0

OnExit(OnScriptExit)
EnsureWorkerRunning()

; ------------------------------------------------------------------------------
; Mouse Hooks (passthrough ~ so normal clicking/dragging still works)
; ------------------------------------------------------------------------------
~LButton:: {
    global lastDownTick, downX, downY, HOLD_MS, DBLCLICK_MS, EVENT_RESET

    now := A_TickCount
    if (lastDownTick > 0 && (now - lastDownTick) <= DBLCLICK_MS) {
        ; Double-click detected -> immediately reset any in-progress stage
        SetTimer(OnHold2Sec, 0)
        lastDownTick := 0
        SignalWorker(EVENT_RESET, false)
        return
    }

    lastDownTick := now
    CoordMode("Mouse", "Screen")
    MouseGetPos(&downX, &downY)
    SetTimer(OnHold2Sec, -HOLD_MS)
}

~LButton Up:: {
    SetTimer(OnHold2Sec, 0)
}

OnHold2Sec() {
    global downX, downY, MAX_DRAG_PX, EVENT_TRIGGER

    if !GetKeyState("LButton", "P") {
        return
    }
    if (MAX_DRAG_PX > 0) {
        CoordMode("Mouse", "Screen")
        MouseGetPos(&curX, &curY)
        if (Abs(curX - downX) > MAX_DRAG_PX || Abs(curY - downY) > MAX_DRAG_PX) {
            return
        }
    }
    SignalWorker(EVENT_TRIGGER, true)
}

; Hidden emergency exit hotkey: Ctrl + Alt + Shift + Q
^!+q::ExitApp

; ------------------------------------------------------------------------------
; Worker Process & Win32 Named Event IPC (zero console windows)
; ------------------------------------------------------------------------------
ResolvePythonw() {
    ; 1. Search PATH via Win32 SearchPathW (no cmd.exe / where.exe flash)
    buf := Buffer(65536, 0)
    len := DllCall("SearchPathW", "Ptr", 0, "Str", "pythonw.exe", "Ptr", 0, "UInt", 32768, "Ptr", buf, "Ptr", 0, "UInt")
    if (len > 0) {
        return StrGet(buf, "UTF-16")
    }
    ; 2. Known local fallback
    fallback := EnvGet("USERPROFILE") "\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\pythonw.exe"
    if FileExist(fallback) {
        return fallback
    }
    return "pythonw.exe"
}

OpenNamedEvent(eventName) {
    global EVENT_MODIFY_STATE
    return DllCall("OpenEventW", "UInt", EVENT_MODIFY_STATE, "Int", 0, "Str", eventName, "Ptr")
}

EnsureWorkerRunning() {
    global EVENT_TRIGGER, PYTHONW_EXE, WORKER_SCRIPT

    h := OpenNamedEvent(EVENT_TRIGGER)
    if (h) {
        DllCall("CloseHandle", "Ptr", h)
        return true
    }

    if !FileExist(WORKER_SCRIPT) {
        return false
    }

    try {
        Run('"' PYTHONW_EXE '" "' WORKER_SCRIPT '"', A_ScriptDir, "Hide")
    } catch {
        return false
    }

    ; Wait up to 2.5 seconds for the worker to create its named events
    loop 25 {
        Sleep(100)
        h := OpenNamedEvent(EVENT_TRIGGER)
        if (h) {
            DllCall("CloseHandle", "Ptr", h)
            return true
        }
    }
    return false
}

SignalWorker(eventName, autoStart := true) {
    h := OpenNamedEvent(eventName)
    if (!h && autoStart) {
        if EnsureWorkerRunning() {
            h := OpenNamedEvent(eventName)
        }
    }
    if (h) {
        DllCall("SetEvent", "Ptr", h)
        DllCall("CloseHandle", "Ptr", h)
        return true
    }
    return false
}

OnScriptExit(exitReason, exitCode) {
    global EVENT_QUIT
    h := OpenNamedEvent(EVENT_QUIT)
    if (h) {
        DllCall("SetEvent", "Ptr", h)
        DllCall("CloseHandle", "Ptr", h)
    }
}
