import json, os, sys, urllib.request

LS = os.environ["ANTIGRAVITY_LS_ADDRESS"]
CSRF = os.environ["ANTIGRAVITY_CSRF_TOKEN"]
PROJ = os.environ["ANTIGRAVITY_PROJECT_ID"]

with open(r"C:\Data\work\reference\rubric_json\v1\standards.json", encoding="utf-8") as f:
    stds = json.load(f)

sids = [s["id"] for s in stds]
target_sids = sys.argv[1:] if len(sys.argv) > 1 else sids

def build_prompt(sid: str, domain: str) -> str:
    return (
        f"[S0.33 Algo B — {sid} ({domain})]\n"
        f"아래 3단계를 순서대로 실행해 성취기준 `{sid}`의 보강 샤드 JSON과 프리뷰를 생성하고 TDD 테스트를 통과시켜라.\n\n"
        f"1. 전처리 실행 (PowerShell):\n"
        f"   `python C:\\Data\\work\\reference\\rubric_json\\v1\\scripts\\prep_standard.py {sid}`\n"
        f"2. Algo B 워크플로우 실행 (`run_workflow` 도구 호출):\n"
        f"   - `ScriptPath`: `C:\\Data\\work\\reference\\rubric_json\\v1\\scripts\\run_algo_b_workflow.py`\n"
        f"   - `Cwd`: `C:\\Data`\n"
        f"   - `Description`: `S0.33 Algo B for {sid}`\n"
        f"   - `Args`: `{{\"sid\": \"{sid}\", \"scratch_dir\": \"C:\\\\Data\\\\work\\\\reference\\\\rubric_json\\\\v1\\\\tmp_s033\", \"shard_out\": \"C:\\\\Data\\\\work\\\\reference\\\\rubric_json\\\\v1\\\\enriched_shards\\\\{sid}.json\", \"preview_out\": \"C:\\\\Data\\\\work\\\\reference\\\\rubric_json\\\\v1\\\\preview\\\\{sid}.md\"}}`\n"
        f"3. TDD pytest 검증 (PowerShell):\n"
        f"   `$env:S033_SID=\"{sid}\"; pytest C:\\Data\\work\\reference\\rubric_json\\v1\\tests\\test_s033_rubric.py -v`\n"
        f"   - Fail 항목이 있으면 원인에 맞게 샤드 JSON을 보정 후 pytest가 전부 PASS(Green)될 때까지 재검증하라.\n"
        f"4. 최종 보고: 샤드 경로, 프리뷰 경로, `ring_concepts` / `consensus_semi_verbs` / `textbook_exceeds_warnings` 건수, pytest 결과를 3줄로 요약 보고하고 종료하라."
    )

std_map = {s["id"]: s["domain_name"] for s in stds}
url = f"http://{LS}/product.v1.ConversationService/CreateConversation"
created = []

for sid in target_sids:
    body = json.dumps({
        "projectId": PROJ,
        "title": f"[S0.33] {sid} ({std_map[sid]})",
        "model": "flash",
        "tags": ["s033-rubric"],
        "prompt": [{"text": build_prompt(sid, std_map[sid])}]
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": CSRF,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        res = json.loads(resp.read().decode("utf-8"))
        conv = res.get("conversation", {})
        cid = conv.get("id") or conv.get("conversationId") or res
        created.append({"sid": sid, "conversation_id": cid})
        print(f"CREATED {sid} -> {cid}")

out_log = r"C:\Data\work\reference\rubric_json\v1\tmp_s033\launched_sessions.jsonl"
os.makedirs(os.path.dirname(out_log), exist_ok=True)
with open(out_log, "a", encoding="utf-8") as f:
    for row in created:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
print(f"Total created in this call: {len(created)}")
