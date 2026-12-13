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

STUDIO_ROOT = Path(r"C:\Data\rank4_studio")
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

                # 1) Initial past4 4 cards loaded
                await cdp.wait_for("document.querySelectorAll('.card[data-slot]').length === 4")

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

                # 3) Answer toggle, unlocked past4 image toggle (single + toggle-off + all-4 toggle), gem/trash flags, report checkbox, 1-line review
                await cdp.click('[data-testid="img-btn-A"]')
                await cdp.wait_for("document.querySelector('.card[data-slot=\"A\"] .reveal-img')?.complete && document.querySelector('.card[data-slot=\"A\"] .reveal-img').naturalWidth > 0")
                assert "숨기기" in await cdp.eval("document.querySelector('[data-testid=\"img-btn-A\"]').innerText")
                await cdp.click('[data-testid="img-btn-A"]')
                await cdp.wait_for("!document.querySelector('.card[data-slot=\"A\"] .reveal-img')")
                assert "원본 이미지" in await cdp.eval("document.querySelector('[data-testid=\"img-btn-A\"]').innerText")

                # Toggle ALL 4 PNGs ON and then OFF
                await cdp.click("#btnToggleAllImages")
                await cdp.wait_for(
                    "document.querySelectorAll('.card[data-slot] .reveal-img').length === 4 && Array.from(document.querySelectorAll('.card[data-slot] .reveal-img')).every(img => img.complete && img.naturalWidth > 0)"
                )
                assert "모두 숨기기" in await cdp.eval("document.querySelector('#btnToggleAllImages').innerText")
                await cdp.click("#btnToggleAllImages")
                await cdp.wait_for("document.querySelectorAll('.card[data-slot] .reveal-img').length === 0")
                assert "모두 보기" in await cdp.eval("document.querySelector('#btnToggleAllImages').innerText")
                await cdp.click('[data-testid="answer-A"]')
                assert "정답:" in await cdp.eval("document.querySelector('[data-testid=\"answer-A\"]').innerText")
                await cdp.click('[data-testid="answer-A"]')
                await cdp.click('[data-testid="gem-A"]')
                await cdp.click('[data-testid="trash-D"]')
                await cdp.click('[data-testid="report-C"]')
                await cdp.eval(
                    "(() => { const i=document.querySelector('[data-testid=\"review-A\"]'); i.value='스모크테스트 1줄평'; i.dispatchEvent(new Event('input')); })()"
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
                await cdp.wait_for("document.querySelector('[data-testid=\"review-A\"]')")
                assert await cdp.eval("document.querySelector('[data-testid=\"review-A\"]').value") == "스모크테스트 1줄평"
                assert "1위" in await cdp.eval("document.querySelector('[data-testid=\"rank-A\"]').innerText")

                # 6) Submit past4 -> Reveal + PNG loaded + lightbox + post-reveal note
                await cdp.click("#btnSubmit")
                await cdp.wait_for("document.querySelectorAll('.reveal-img').length === 4")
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
                    "(() => { const i=document.querySelector('[data-testid=\"review-A\"]'); i.value='mixed31 평가 메모'; i.dispatchEvent(new Event('input')); })()"
                )
                await cdp.click("#btnSubmit")
                await cdp.wait_for(
                    "document.body.innerText.includes('AI 생성 문항 — 원본 이미지 없음') && document.body.innerText.includes('AI 3항목 진단 비교') && document.body.innerText.includes('Blind-Solve 검증 결과')"
                )
                assert await cdp.eval("document.querySelectorAll('table.stim-table').length >= 1") is True
                assert await cdp.eval("document.querySelectorAll('ul.choices-list.circled').length === 4") is True

                # 9) History tab filters + click row to revisit + Back/Forward
                await cdp.click('button[data-route="#/history"]')
                await cdp.wait_for("document.querySelectorAll('tbody tr.clickable').length === 2")
                await cdp.eval(
                    "(() => { const s=document.querySelector('#hfFlag'); s.value='gem'; s.dispatchEvent(new Event('change')); })()"
                )
                await cdp.wait_for("document.querySelectorAll('tbody tr.clickable').length === 1")
                await cdp.click("#btnHistoryReset")
                await cdp.wait_for("document.querySelectorAll('tbody tr.clickable').length === 2")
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
