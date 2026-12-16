"""Real Chromium (CDP) end-to-end GUI smoke test clicking every button across all tabs."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import threading
import time
import urllib.request
import winreg
from pathlib import Path

import pytest
import websockets

STUDIO_ROOT = Path(r"C:\Workspace\rank4_studio")
if str(STUDIO_ROOT) not in sys.path:
    sys.path.insert(0, str(STUDIO_ROOT))

import agent_bridge
import core_store
import server


def _find_chromium() -> str | None:
    for exe in ("chrome.exe", "msedge.exe"):
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                    val, _ = winreg.QueryValueEx(k, "")
                    if val and Path(val).exists():
                        return val
            except OSError:
                pass
    return None


class _CDPClient:
    def __init__(self, ws) -> None:
        self.ws = ws
        self.id = 0
        self.exceptions: list[dict] = []
        self.console_errors: list[dict] = []

    async def send(self, method: str, params: dict | None = None) -> dict:
        self.id += 1
        req_id = self.id
        await self.ws.send(json.dumps({"id": req_id, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("method") == "Runtime.exceptionThrown":
                self.exceptions.append(msg["params"])
            elif msg.get("method") == "Runtime.consoleAPICalled" and msg["params"].get("type") == "error":
                self.console_errors.append(msg["params"])
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP error on {method}: {msg['error']}")
                return msg.get("result", {})

    async def eval(self, expr: str):
        res = await self.send(
            "Runtime.evaluate",
            {"expression": expr, "awaitPromise": True, "returnByValue": True},
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    async def wait_for(self, js_cond: str, timeout: float = 8.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if await self.eval(f"Boolean({js_cond})"):
                return
            await asyncio.sleep(0.08)
        raise TimeoutError(f"Timed out waiting for: {js_cond}")

    async def click(self, selector: str) -> None:
        await self.wait_for(f"document.querySelector({json.dumps(selector)})")
        ok = await self.eval(
            f"""(() => {{
                const el = document.querySelector({json.dumps(selector)});
                if (!el || el.disabled) return false;
                el.click();
                return true;
            }})()"""
        )
        assert ok, f"Click failed or disabled: {selector}"


def test_full_gui_smoke_all_buttons_real_chromium(tmp_path: Path) -> None:
    browser_exe = _find_chromium()
    if not browser_exe:
        pytest.skip("No Chromium browser available for CDP GUI smoke test")

    async def _run() -> None:
        data_dir = tmp_path / "data"
        profile_dir = tmp_path / "chrome_profile"
        store = core_store.CoreStore.load()

        # Pre-enqueue 1 mixed31 AI item via agent_bridge
        bundle = agent_bridge.prepare_batch(store, data_dir=data_dir, count=1, dci="DCI_02", seed=9)
        slot0 = bundle["slots"][0]
        draft_path = tmp_path / "draft.json"
        draft_path.write_text(
            json.dumps(
                [
                    {
                        "dci_id": slot0["dci_id"],
                        "past_item_ids": slot0["eval_past_item_ids"],
                        "prompt_version": "v1",
                        "model_id": "gemini-smoke",
                        "ai_item": {
                            "item_id": "ai_smoke_01",
                            "stem": "표는 스모크테스트용 물리량 X와 Y의 관계를 나타낸 것이다. 옳은 것은?",
                            "stimuli": [{"kind": "table", "rows": [{"X": 1, "Y": 3}, {"X": 2, "Y": 6}]}],
                            "bogi": ["ㄱ. Y는 X에 비례한다.", "ㄴ. X=4일 때 Y=12이다."],
                            "choices": ["① ㄱ", "② ㄴ", "③ ㄱ, ㄴ", "④ ㄱ, ㄷ", "⑤ ㄴ, ㄷ"],
                            "answer": "③",
                        },
                        "blind_solve": {
                            "passed": True,
                            "predicted_answer": "③",
                            "answer_match": True,
                            "ambiguity_free": True,
                            "forbidden_ok": True,
                        },
                        "ai_diagnostics": {
                            "author_intent": {"hops": 2, "reasoning_type": "causal_mech", "stimulus_type": "table"},
                            "blind_solve_pred": {"hops": 1, "reasoning_type": "direct_concept", "stimulus_type": "table"},
                        },
                    }
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        enq = agent_bridge.enqueue_batch(store, data_dir=data_dir, input_path=draft_path)
        assert enq["enqueued"] == 1

        app = server.StudioApp(store=store, data_dir=data_dir)
        httpd = server.create_http_server(app, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base_url = f"http://127.0.0.1:{port}"

        cdp_port = 19222
        proc = subprocess.Popen(
            [
                browser_exe,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                f"--remote-debugging-port={cdp_port}",
                f"--user-data-dir={profile_dir}",
                base_url,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            ws_url = None
            for _ in range(60):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json", timeout=1) as r:
                        targets = json.loads(r.read().decode("utf-8"))
                        pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
                        if pages:
                            ws_url = pages[0]["webSocketDebuggerUrl"]
                            break
                except Exception:
                    await asyncio.sleep(0.15)
            assert ws_url, "Failed to connect to Chromium CDP"

            async with websockets.connect(ws_url, max_size=20 * 1024 * 1024) as ws:
                cdp = _CDPClient(ws)
                await cdp.send("Runtime.enable")
                await cdp.send("Page.enable")
                await cdp.eval("window.confirm = () => true; window.alert = (m) => { window.__lastAlert = m; };")

                # 1) Initial load defaults to blind_search (first option in #modeSelect), images visible & text hidden by default
                await cdp.wait_for("document.querySelectorAll('.card[data-slot]').length === 4")
                assert await cdp.eval("state.activeSession.mode") == "blind_search"
                assert await cdp.eval("document.querySelector('#modeSelect option').value") == "blind_search"
                await cdp.wait_for(
                    "document.querySelectorAll('.card[data-slot] .reveal-img').length === 4 && Array.from(document.querySelectorAll('.card[data-slot] .reveal-img')).every(img => img.complete && img.naturalWidth > 0)"
                )
                assert await cdp.eval("document.querySelectorAll('.card[data-slot] .stem').length") == 0

                # Switch to past4 for strict-blind + image-first + text-toggle flow
                await cdp.eval(
                    "(() => { const s=document.querySelector('#modeSelect'); s.value='past4'; s.dispatchEvent(new Event('change')); })()"
                )
                await cdp.wait_for("state.activeSession && state.activeSession.mode === 'past4'")
                await cdp.wait_for(
                    "document.querySelectorAll('.card[data-slot] .reveal-img').length === 4 && document.querySelectorAll('.card[data-slot] .stem').length === 0"
                )

                # 2) Inspect & 2-card side-by-side compare modal (including unlocked past4 PNGs)
                await cdp.click('[data-testid="inspect-A"]')
                await cdp.wait_for("document.querySelector('#compareSelect')")
                await cdp.wait_for(
                    "document.querySelector('#inspectContent .reveal-img')?.complete && document.querySelector('#inspectContent .reveal-img').naturalWidth > 0"
                )
                await cdp.eval(
                    "(() => { const s=document.querySelector('#compareSelect'); s.value='B'; s.dispatchEvent(new Event('change')); })()"
                )
                await cdp.wait_for("document.querySelectorAll('.compare-grid .card').length === 2")
                await cdp.click("#btnCloseModal")
                await cdp.wait_for("!document.querySelector('#inspectModal').classList.contains('open') && document.querySelector('#inspectContent').innerHTML === ''")

                # 3) Image-first default: no image-hide buttons in blind_search/past4; toggle text ON/OFF (single + all)
                assert await cdp.eval("document.querySelector('[data-testid=\"img-btn-A\"]')") is None
                assert await cdp.eval("document.querySelector('#btnToggleAllImages')") is None
                await cdp.click('[data-testid="text-btn-A"]')
                await cdp.wait_for("Boolean(document.querySelector('.card[data-slot=\"A\"] .stem'))")
                assert "숨기기" in await cdp.eval("document.querySelector('[data-testid=\"text-btn-A\"]').innerText")
                await cdp.click('[data-testid="text-btn-A"]')
                await cdp.wait_for("!document.querySelector('.card[data-slot=\"A\"] .stem')")
                await cdp.click("#btnToggleAllText")
                await cdp.wait_for("document.querySelectorAll('.card[data-slot] .stem').length === 4")
                await cdp.click("#btnToggleAllText")
                await cdp.wait_for("document.querySelectorAll('.card[data-slot] .stem').length === 0")
                await cdp.click('[data-testid="answer-A"]')
                assert "정답:" in await cdp.eval("document.querySelector('[data-testid=\"answer-A\"]').innerText")
                await cdp.click('[data-testid="answer-A"]')
                await cdp.click('[data-testid="gem-A"]')
                await cdp.click('[data-testid="trash-D"]')
                await cdp.click('[data-testid="report-C"]')
                await cdp.eval(
                    "(() => { const i=document.querySelector('[data-testid=\"review-pos-A\"]'); i.value='스모크테스트 1줄평'; i.dispatchEvent(new Event('input')); })()"
                )

                # 4) Click-to-rank, Tie (=), Reset Ranks, re-rank
                await cdp.click('[data-testid="rank-A"]')
                await cdp.click('[data-testid="rank-B"]')
                await cdp.click("#btnTie")
                await cdp.click('[data-testid="rank-C"]')
                await cdp.click('[data-testid="rank-D"]')
                assert "2.5위(=)" in await cdp.eval("document.querySelector('[data-testid=\"rank-B\"]').innerText")
                await cdp.click("#btnResetRanks")
                assert (await cdp.eval("document.querySelector('[data-testid=\"rank-A\"]').innerText")).strip() == "순위"
                await cdp.click('[data-testid="rank-A"]')
                await cdp.click('[data-testid="rank-B"]')
                await cdp.click("#btnTie")
                await cdp.click('[data-testid="rank-C"]')
                await cdp.click('[data-testid="rank-D"]')

                # 5) Navigate to Leaderboard -> press Back (#btnBack) -> active draft preserved!
                await cdp.click('button[data-route="#/leaderboard"]')
                await cdp.wait_for("document.body.innerText.includes('기출 Bradley-Terry 서열')")
                await cdp.click("#btnBack")
                await cdp.wait_for("document.querySelector('[data-testid=\"review-pos-A\"]')")
                assert await cdp.eval("document.querySelector('[data-testid=\"review-pos-A\"]').value") == "스모크테스트 1줄평"
                assert "1위" in await cdp.eval("document.querySelector('[data-testid=\"rank-A\"]').innerText")

                # 6) Submit past4 -> Reveal + PNG loaded + lightbox + post-reveal note
                await cdp.click("#btnSubmit")
                await cdp.wait_for(
                    "window.location.hash.startsWith('#/reveal/') && document.querySelector('#postNoteInput') && document.querySelectorAll('.reveal-img').length === 4"
                )
                await cdp.wait_for(
                    "document.querySelector('.reveal-img').complete && document.querySelector('.reveal-img').naturalWidth > 0"
                )
                await cdp.click(".reveal-img")
                await cdp.wait_for("document.querySelector('#inspectModal').classList.contains('open')")
                await cdp.click("#btnCloseModal")
                await cdp.eval("document.querySelector('#postNoteInput').value = '공개 후 확인 메모 테스트'")
                await cdp.click("#btnSavePostNote")
                await cdp.wait_for("document.querySelector('#postNotesList').innerText.includes('공개 후 확인 메모 테스트')")

                # 7) Next session -> Skip button
                await cdp.click("#btnNextSession")
                await cdp.wait_for("document.querySelector('#btnSkip')")
                await cdp.click("#btnSkip")
                await cdp.wait_for("document.querySelector('[data-testid=\"rank-A\"]')")

                # 8) Switch to mixed31 -> rank & submit -> AI no-image & 3-item diagnostics reveal
                await cdp.eval(
                    "(() => { const s=document.querySelector('#modeSelect'); s.value='mixed31'; s.dispatchEvent(new Event('change')); })()"
                )
                await cdp.wait_for(
                    "document.querySelector('[data-testid=\"rank-A\"]') && state.activeSession && state.activeSession.mode === 'mixed31'"
                )
                assert await cdp.eval("document.querySelector('[data-testid=\"img-btn-A\"]').disabled") is True
                for s in ("A", "B", "C", "D"):
                    await cdp.click(f'[data-testid="rank-{s}"]')
                await cdp.eval(
                    "(() => { const i=document.querySelector('[data-testid=\"review-pos-A\"]'); i.value='mixed31 평가 메모'; i.dispatchEvent(new Event('input')); })()"
                )
                await cdp.click("#btnSubmit")
                await cdp.wait_for(
                    "document.body.innerText.includes('AI 생성 문항 — 원본 이미지 없음') && document.body.innerText.includes('AI 3항목 진단 비교') && document.body.innerText.includes('Blind-Solve 검증 결과')"
                )
                assert await cdp.eval("document.querySelectorAll('table.stim-table').length >= 1") is True
                assert await cdp.eval("document.querySelectorAll('ul.choices-list.circled').length === 4") is True

                # 9) History tab filters + click row to revisit + Back/Forward
                # V2: skipped sessions are also clickable, so total clickable rows = 3 (2 submitted + 1 skipped)
                await cdp.click('button[data-route="#/history"]')
                await cdp.wait_for("document.querySelectorAll('tbody tr.clickable').length === 3")
                await cdp.eval(
                    "(() => { const s=document.querySelector('#hfFlag'); s.value='gem'; s.dispatchEvent(new Event('change')); })()"
                )
                await cdp.wait_for("document.querySelectorAll('tbody tr.clickable').length === 1")
                await cdp.click("#btnHistoryReset")
                await cdp.wait_for("document.querySelectorAll('tbody tr.clickable').length === 3")
                await cdp.click("tbody tr.clickable")
                await cdp.wait_for("document.body.innerText.includes('방문기록 재열람')")
                await cdp.click("#btnBack")
                await cdp.wait_for("document.body.innerText.includes('방문기록 (')")
                await cdp.click("#btnForward")
                await cdp.wait_for("document.body.innerText.includes('방문기록 재열람')")

                # 10) Leaderboard tab shows AI scorecard + Past BT rankings
                await cdp.click('button[data-route="#/leaderboard"]')
                await cdp.wait_for(
                    "document.body.innerText.includes('gemini-smoke') && document.querySelectorAll('table.data-table')[1]?.querySelectorAll('tbody tr').length >= 4"
                )

                # 11) Settings tab -> review_nudge_threshold=1 -> Notification banners + Copy button
                await cdp.click('button[data-route="#/settings"]')
                await cdp.wait_for("document.querySelector('#btnSaveSettings')")
                await cdp.eval("document.querySelector('#setRevNudge').value = '1'")
                await cdp.click("#btnSaveSettings")
                await cdp.wait_for(
                    "document.querySelector('[data-notif-type=\"review_nudge\"]') && document.querySelector('[data-notif-type=\"ai_queue_low\"]')"
                )
                await cdp.click('[data-notif-type="review_nudge"] button')
                await cdp.wait_for("document.querySelector('#toast').classList.contains('show')")

                # 12) agent_bridge dump-reviews -> apply-playbook -> HUD v1 & counter reset
                dump = agent_bridge.dump_reviews(data_dir=data_dir, since_last_version=True)
                assert len(dump["new_reviews"]) == 2
                pb_file = tmp_path / "pb_v1.md"
                pb_file.write_text("# Playbook v1\n- 스모크테스트 완료\n", encoding="utf-8")
                agent_bridge.apply_playbook(data_dir=data_dir, file_path=pb_file, note="smoke")
                await cdp.click('button[data-route="#/leaderboard"]')
                await cdp.wait_for(
                    "document.querySelector('#hudPlaybook').innerText.trim() === 'v1' && document.querySelector('#hudReviews').innerText.trim() === '0/1'"
                )

                # 13) Playbook tab: manual prompt copy buttons, v1 snapshot viewer, and flagged items table
                await cdp.click('button[data-route="#/playbook"]')
                await cdp.wait_for(
                    "document.querySelector('#pbContentBox')?.innerText.includes('스모크테스트 완료') && document.body.innerText.includes('텍스트/그림 설명 부족 신고 목록 (1건 누적')"
                )
                await cdp.click("#btnCopyAiPrompt")
                await cdp.wait_for("document.querySelector('#toast').classList.contains('show')")
                await cdp.click("#btnCopyPlaybookPrompt")
                await cdp.wait_for("document.querySelector('#toast').classList.contains('show')")

                assert cdp.exceptions == [], f"JS exceptions: {cdp.exceptions}"
                assert cdp.console_errors == [], f"Console errors: {cdp.console_errors}"
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
            httpd.shutdown()
            httpd.server_close()

    asyncio.run(_run())


def test_v2_gui_blind_search_skipped_history_and_copy_history_real_chromium(tmp_path: Path) -> None:
    browser_exe = _find_chromium()
    if not browser_exe:
        pytest.skip("No Chromium browser available for CDP GUI smoke test")

    async def _run() -> None:
        data_dir = tmp_path / "data_v2"
        profile_dir = tmp_path / "chrome_profile_v2"
        store = core_store.CoreStore.load()

        app = server.StudioApp(store=store, data_dir=data_dir)
        httpd = server.create_http_server(app, host="127.0.0.1", port=0)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base_url = f"http://127.0.0.1:{port}"

        cdp_port = 19223
        proc = subprocess.Popen(
            [
                browser_exe,
                "--headless=new",
                "--disable-gpu",
                "--no-first-run",
                "--no-default-browser-check",
                f"--remote-debugging-port={cdp_port}",
                f"--user-data-dir={profile_dir}",
                base_url,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            ws_url = None
            for _ in range(60):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{cdp_port}/json", timeout=1) as r:
                        targets = json.loads(r.read().decode("utf-8"))
                        pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
                        if pages:
                            ws_url = pages[0]["webSocketDebuggerUrl"]
                            break
                except Exception:
                    await asyncio.sleep(0.15)
            assert ws_url, "Failed to connect to Chromium CDP"

            async with websockets.connect(ws_url, max_size=20 * 1024 * 1024) as ws:
                cdp = _CDPClient(ws)
                await cdp.send("Runtime.enable")
                await cdp.send("Page.enable")
                await cdp.eval("window.confirm = () => true; window.alert = (m) => { window.__lastAlert = m; };")

                # 1) Initial load defaults to blind_search + verify 3-field review labels (긍정/부정/중립), then switch to past4 for defer->resume->leaderboard flow
                await cdp.wait_for("document.querySelectorAll('.card[data-slot]').length === 4")
                assert await cdp.eval("state.activeSession.mode") == "blind_search"
                labels = await cdp.eval(
                    "Array.from(document.querySelectorAll('.card[data-slot=\"A\"] .review-label')).map(e => e.innerText.trim())"
                )
                assert labels == ["긍정", "부정", "중립"]
                await cdp.eval(
                    "(() => { const s=document.querySelector('#modeSelect'); s.value='past4'; s.dispatchEvent(new Event('change')); })()"
                )
                await cdp.wait_for("state.activeSession && state.activeSession.mode === 'past4'")

                # 2) Defer (유보) session with draft review -> zero "건너뛰/건너뜀" wording -> Back (#btnBack) resumes in Play view!
                btn_skip_text = await cdp.eval("document.querySelector('#btnSkip').innerText")
                assert "유보" in btn_skip_text and "건너뛰" not in btn_skip_text
                first_sid = await cdp.eval("state.activeSession.session_id")
                await cdp.eval(
                    "(() => { const i=document.querySelector('[data-testid=\"review-pos-A\"]'); i.value='유보 전 작성 메모'; i.dispatchEvent(new Event('input')); })()"
                )
                await cdp.click("#btnSkip")
                await cdp.wait_for(f"state.activeSession && state.activeSession.session_id !== {json.dumps(first_sid)}")
                await cdp.click("#btnBack")
                await cdp.wait_for(
                    f"state.activeSession && state.activeSession.session_id === {json.dumps(first_sid)} && document.querySelector('[data-testid=\"review-pos-A\"]')?.value === '유보 전 작성 메모'"
                )

                # Re-defer, go to History tab -> verify "유보" tag & zero "건너뜀" -> click row -> resumes in Play view -> rank & submit!
                await cdp.click("#btnSkip")
                await cdp.wait_for(f"state.activeSession && state.activeSession.session_id !== {json.dumps(first_sid)}")
                await cdp.click('button[data-route="#/history"]')
                await cdp.wait_for("document.querySelectorAll('tbody tr.clickable').length === 1")
                hist_text = await cdp.eval("document.body.innerText")
                assert "유보" in hist_text and "건너뜀" not in hist_text and "건너뛰" not in hist_text
                await cdp.click("tbody tr.clickable")
                await cdp.wait_for(
                    f"state.activeSession && state.activeSession.session_id === {json.dumps(first_sid)} && document.querySelector('[data-testid=\"rank-A\"]')"
                )
                for s in ("A", "B", "C", "D"):
                    await cdp.click(f'[data-testid="rank-{s}"]')
                await cdp.click("#btnSubmit")
                await cdp.wait_for(f"window.location.hash.includes({json.dumps(first_sid)}) && document.querySelectorAll('.prop-list').length === 4")

                # 3) Switch to blind_search mode
                await cdp.click('button[data-route="#/play"]')
                await cdp.wait_for("document.querySelector('#modeSelect')")
                await cdp.eval(
                    "(() => { const s=document.querySelector('#modeSelect'); s.value='blind_search'; s.dispatchEvent(new Event('change')); })()"
                )
                await cdp.wait_for(
                    "state.activeSession && state.activeSession.mode === 'blind_search' && document.querySelector('[data-testid=\"open-card-A\"]')"
                )

                # 4) Open Card A individually -> top row is question_text (blind text + answer JSON), no source_tier row, item_id has NO Korean, dci_sp has NO [object Object]
                await cdp.click('[data-testid="open-card-A"]')
                await cdp.wait_for("document.querySelector('[data-testid=\"prop-key-A-question_text\"]')")
                first_prop_field = await cdp.eval(
                    "document.querySelector('.card[data-slot=\"A\"] .prop-row .prop-key-name').innerText.trim()"
                )
                assert first_prop_field == "question_text"
                assert await cdp.eval("document.querySelector('[data-testid=\"prop-key-A-source_tier\"]')") is None
                assert await cdp.eval("document.querySelector('[data-testid=\"prop-val-A-standards_enriched\"]')") is None
                assert await cdp.eval("Boolean(document.querySelector('[data-testid=\"prop-val-A-standards_gen\"]'))") is True
                dci_sp_text = await cdp.eval("document.querySelector('[data-testid=\"prop-val-A-dci_sp\"]').innerText")
                assert "[object Object]" not in dci_sp_text
                # Explicitly test formatting helper on a real dict-form dci_secondary
                formatted_sec = await cdp.eval(
                    "formatDciSecondary([{cluster: 'DCI_21', label: 'DCI_21 (물질과 규칙성 · 1-02-01)', weight: 0.4386}])"
                )
                assert "[object Object]" not in formatted_sec and "DCI_21" in formatted_sec and "0.44" in formatted_sec

                # Verify item_id value has ZERO Korean characters
                await cdp.click('[data-testid="prop-val-A-item_id"]')
                await cdp.wait_for("state.copyHistory.length === 1")
                item_id_payload = await cdp.eval("state.copyHistory[0].payload")
                assert not any("\uac00" <= ch <= "\ud7a3" for ch in item_id_payload), f"item_id had Korean: {item_id_payload}"

                # Verify top question_text K+V copy is valid JSON with single key, one lump content + answer number, zero metadata
                await cdp.click('[data-testid="prop-val-A-question_text"]')
                await cdp.wait_for("state.copyHistory.length === 2")
                qt_payload = await cdp.eval("state.copyHistory[0].payload")
                parsed_qt = json.loads("{" + qt_payload + "}")
                assert list(parsed_qt.keys()) == ["question_text"]
                assert isinstance(parsed_qt["question_text"]["content"], str) and len(parsed_qt["question_text"]["content"]) > 10
                assert parsed_qt["question_text"]["answer"] in (1, 2, 3, 4, 5)
                assert "dci_primary" not in qt_payload and "block_a" not in qt_payload

                # Reset copyHistory for remaining copy-history tests
                await cdp.eval("state.copyHistory = []; saveCopyHistory([]);")
                await cdp.click('[data-testid="open-card-A"]')
                await cdp.click('[data-testid="open-card-A"]')
                await cdp.wait_for("document.querySelector('[data-testid=\"prop-key-A-item_id\"]')")

                # 5) 1-click Key copy vs 1-click Key+Value copy -> populates copyHistory
                await cdp.click('[data-testid="prop-key-A-item_id"]')
                await cdp.wait_for("state.copyHistory.length === 1")
                h1 = await cdp.eval("state.copyHistory[0]")
                assert h1["schema"] == [{"fieldKey": "item_id", "mode": "key"}]

                await cdp.click('[data-testid="prop-val-A-block_c"]')
                await cdp.wait_for("state.copyHistory.length === 2")
                h2 = await cdp.eval("state.copyHistory[0]")
                assert h2["schema"] == [{"fieldKey": "block_c", "mode": "full"}]
                assert '"block_c"' in h2["payload"]

                # 6) Multi-select mode on Card A -> select standards_gen (Key) + block_a (K+V) -> copy selected
                await cdp.click('[data-testid="prop-select-A"]')
                await cdp.click('[data-testid="prop-key-A-standards_gen"]')
                await cdp.click('[data-testid="prop-val-A-block_a"]')
                await cdp.click('[data-testid="prop-copy-selected-A"]')
                await cdp.wait_for("state.copyHistory.length === 3")
                h3 = await cdp.eval("state.copyHistory[0]")
                assert h3["schema"] == [
                    {"fieldKey": "block_a", "mode": "full"},
                    {"fieldKey": "standards_gen", "mode": "key"},
                ]

                # 7) Open Card B -> apply last pattern (지정) -> apply last pattern (복사) -> verify Card B's item_id used
                await cdp.click('[data-testid="open-card-B"]')
                await cdp.wait_for("document.querySelector('[data-testid=\"prop-last-select-B\"]')")
                await cdp.click('[data-testid="prop-last-select-B"]')
                await cdp.wait_for("document.querySelector('[data-testid=\"prop-copy-selected-B\"]')")
                sel_b = await cdp.eval("state.propUi[state.activeSession.session_id + ':B'].selected")
                assert sel_b == {"block_a": "full", "standards_gen": "key"}

                await cdp.click('[data-testid="prop-last-copy-B"]')
                await cdp.wait_for("state.copyHistory.length === 4")
                h4 = await cdp.eval("state.copyHistory[0]")
                assert h4["slot"] == "B"
                assert h4["schema"] == h3["schema"]

                # 8) Open Card B's in-card History popover -> apply 3rd-oldest (전전전, idx=3 -> item_id Key)
                await cdp.click('[data-testid="prop-history-btn-B"]')
                await cdp.wait_for("document.querySelector('[data-testid=\"hist-copy-B-3\"]')")
                await cdp.click('[data-testid="hist-copy-B-3"]')
                await cdp.wait_for("state.copyHistory.length === 5")
                h5 = await cdp.eval("state.copyHistory[0]")
                assert h5["slot"] == "B"
                assert h5["schema"] == [{"fieldKey": "item_id", "mode": "key"}]

                # 8b) Multi-card target buttons (1~4, 모두) in copy toolbar AND select banner:
                #     Verify ZERO scroll jump (both window.scrollY and .card-body.scrollTop preserved!)
                await cdp.wait_for("document.querySelector('[data-testid=\"prop-target-A-B\"]')")
                await cdp.eval(
                    """(() => {
                        window.scrollTo(0, 260);
                        const bodyA = document.querySelector('.card[data-slot="A"] .card-body');
                        if (bodyA) bodyA.scrollTop = 180;
                    })()"""
                )
                before_scroll = await cdp.eval(
                    """({
                        winY: window.scrollY,
                        cardTop: document.querySelector('.card[data-slot="A"] .card-body').scrollTop,
                    })"""
                )
                await cdp.click('[data-testid="prop-target-A-B"]')
                after_target_scroll = await cdp.eval(
                    """({
                        winY: window.scrollY,
                        cardTop: document.querySelector('.card[data-slot="A"] .card-body').scrollTop,
                    })"""
                )
                assert abs(after_target_scroll["winY"] - before_scroll["winY"]) <= 4, (
                    f"Window jumped on 2·B click: {before_scroll} -> {after_target_scroll}"
                )
                assert abs(after_target_scroll["cardTop"] - before_scroll["cardTop"]) <= 4, (
                    f"Card body jumped on 2·B click: {before_scroll} -> {after_target_scroll}"
                )

                # Also verify non-property card buttons (gem / answer) preserve window & card scroll
                await cdp.click('[data-testid="gem-A"]')
                await cdp.click('[data-testid="answer-A"]')
                after_card_btn_scroll = await cdp.eval(
                    """({
                        winY: window.scrollY,
                        cardTop: document.querySelector('.card[data-slot="A"] .card-body').scrollTop,
                    })"""
                )
                assert abs(after_card_btn_scroll["winY"] - before_scroll["winY"]) <= 4, (
                    f"Window jumped on gem/answer click: {before_scroll} -> {after_card_btn_scroll}"
                )
                assert abs(after_card_btn_scroll["cardTop"] - before_scroll["cardTop"]) <= 4, (
                    f"Card body jumped on gem/answer click: {before_scroll} -> {after_card_btn_scroll}"
                )
                # Reset gem/answer back to clean state
                await cdp.click('[data-testid="gem-A"]')
                await cdp.click('[data-testid="answer-A"]')

                await cdp.click('[data-testid="prop-target-A-C"]')
                await cdp.click('[data-testid="prop-target-A-A"]')  # deselect A -> targets are [B, C]
                await cdp.click('[data-testid="prop-last-copy-A"]')
                await cdp.wait_for("state.copyHistory.length === 6")
                h6 = await cdp.eval("state.copyHistory[0]")
                assert h6["targetSlots"] == ["B", "C"]
                assert "[2번 · 카드 B" in h6["payload"] and "[3번 · 카드 C" in h6["payload"]
                assert "[1번 · 카드 A" not in h6["payload"]

                # Click [모두] on Card A toolbar -> copies 1~4번 모두 (A, B, C, D)
                await cdp.click('[data-testid="prop-target-all-A"]')
                await cdp.click('[data-testid="prop-last-copy-A"]')
                await cdp.wait_for("state.copyHistory.length === 7")
                h7 = await cdp.eval("state.copyHistory[0]")
                assert h7["targetSlots"] == ["A", "B", "C", "D"]
                for marker in ("[1번 · 카드 A", "[2번 · 카드 B", "[3번 · 카드 C", "[4번 · 카드 D"):
                    assert marker in h7["payload"]

                # Select-mode banner (지정툴바) also has 1~4 / 모두 target buttons and copies selected targets
                await cdp.click('[data-testid="prop-select-A"]')
                await cdp.wait_for("document.querySelector('[data-testid=\"prop-sel-target-all-A\"]')")
                await cdp.click('[data-testid="prop-sel-target-all-A"]')  # toggle off all -> resets to [A]
                await cdp.click('[data-testid="prop-sel-target-A-B"]')
                await cdp.click('[data-testid="prop-sel-target-A-C"]')
                await cdp.click('[data-testid="prop-sel-target-A-A"]')  # targets = [B, C]
                await cdp.click('[data-testid="prop-val-A-item_id"]')
                await cdp.click('[data-testid="prop-copy-selected-A"]')
                await cdp.wait_for("state.copyHistory.length === 8")
                h8 = await cdp.eval("state.copyHistory[0]")
                assert h8["targetSlots"] == ["B", "C"]
                assert "[2번 · 카드 B" in h8["payload"] and "[3번 · 카드 C" in h8["payload"]

                # 9) Enter 3-field reviews (긍정/부정/중립) and submit blind_search WITHOUT ranking any card
                await cdp.eval(
                    """(() => {
                        const p = document.querySelector('[data-testid="review-pos-A"]');
                        const n = document.querySelector('[data-testid="review-neg-A"]');
                        const u = document.querySelector('[data-testid="review-neu-A"]');
                        p.value = '원형 후보 좋음'; p.dispatchEvent(new Event('input'));
                        n.value = '표가 김'; n.dispatchEvent(new Event('input'));
                        u.value = '중화 메모'; u.dispatchEvent(new Event('input'));
                    })()"""
                )
                assert await cdp.eval("document.querySelector('#btnSubmit').disabled") is False
                await cdp.click("#btnSubmit")
                await cdp.wait_for(
                    "window.location.hash.startsWith('#/reveal/') && document.body.innerText.includes('원형 후보 좋음') && document.body.innerText.includes('표가 김') && document.body.innerText.includes('중화 메모')"
                )

                # 10) Verify Leaderboard has ONLY the 4 items from the resumed past4 session (blind_search excluded from pure-blind BT)
                await cdp.click('button[data-route="#/leaderboard"]')
                await cdp.wait_for("document.body.innerText.includes('총 4문항 평가됨')")

                # 11) Verify 31-standard + 22-DCI + 11-SP filter dropdowns on Play view
                await cdp.click('button[data-route="#/play"]')
                await cdp.wait_for("document.querySelector('#standardSelect') && document.querySelector('#spSelect')")
                counts = await cdp.eval(
                    """({
                        std: document.querySelector('#standardSelect').options.length,
                        dci: document.querySelector('#dciSelect').options.length,
                        sp: document.querySelector('#spSelect').options.length,
                    })"""
                )
                assert counts["std"] == 32, f"Expected 32 standard options (all + 31), got {counts}"
                assert counts["dci"] == 23, f"Expected 23 DCI options (all + 22), got {counts}"
                assert counts["sp"] == 12, f"Expected 12 SP options (all + 11), got {counts}"
                old_sid = await cdp.eval("state.activeSession && state.activeSession.session_id")
                await cdp.eval(
                    """(() => {
                        const sel = document.querySelector('#standardSelect');
                        sel.value = '10통과1-03-06';
                        sel.dispatchEvent(new Event('change'));
                    })()"""
                )
                await cdp.wait_for(
                    f"state.activeSession && state.activeSession.session_id !== {json.dumps(old_sid)} && document.querySelector('.dci-badge').textContent.includes('10통과1-03-06')"
                )
                assert await cdp.eval("state.selectedDci") == ""

                assert cdp.exceptions == [], f"JS exceptions: {cdp.exceptions}"
                assert cdp.console_errors == [], f"Console errors: {cdp.console_errors}"
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except Exception:
                proc.kill()
            httpd.shutdown()
            httpd.server_close()

    asyncio.run(_run())

