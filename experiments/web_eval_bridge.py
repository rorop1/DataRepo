#!/usr/bin/env python3
"""File-queue bridge for offloading Eval Harness (Blind-Solver & Pairwise Judge) to Gemini Web.

Why this is mathematically lossless for MOO (f1..f7):
- f6 (cost/calls) and f7 (context/handoff hygiene) measure ONLY algorithm calls (Author + Algorithm Critic).
- Eval Harness (unbiased Blind-Solver & Blinded KICE Pairwise Judge) only supplies JSON fields for f1, f2, f4, f5.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Callable

from experiments.moo_eval import load_kice_benchmark_item, normalize_item_for_blind_judge

GEMINI_WEB_EVAL_MODEL = "neon medium"


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _parse_json_lenient(raw: str) -> Any:
    text = raw.strip()
    fence = re.match(r"^```(?:json)?\s*\n?(.*?)\n?\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    if fence:
        text = fence.group(1).strip()
    return json.loads(text)


def _chunk(items: list[Any], size: int) -> list[list[Any]]:
    return [items[i : i + size] for i in range(0, len(items), max(1, size))]


def _render_blind_solve_batch(
    batch_idx: int,
    entries: list[dict[str, Any]],
    data_root: Path,
    runs_dir: Path,
    allowed_b_tags: tuple[str, ...],
    allowed_pat_6way: tuple[str, ...],
) -> str:
    blocks: list[str] = [
        f"# Gemini Web Blind-Solve & Audit — Batch {batch_idx}",
        "",
        "당신은 2022 개정 통합과학 **독립 블라인드 감사자(Blind Critic)**이다.",
        "아래 각 문항은 정답과 해설이 제거된 순수 문제지이다. 각 문항을 **스스로 끝까지 직접 풀어** `solved_answer`(1~5 정수)를 도출하고, v3_19d 태그와 교과 이탈 여부를 판정하라.",
        "",
        "## 공통 태깅 규칙",
        f"- `pat_6way`: {' | '.join(allowed_pat_6way)}",
        "- `hops`: 1 | 2 | 3 (정수. `direct_concept`는 반드시 1, `entity_matching`은 2~3)",
        f"- `b_tags`: 아래 7개 중에서만 1개 이상 선택 `[{', '.join(allowed_b_tags)}]` (임의 태그 금지)",
        "- `b_multi_panel`: true/false (2개 이상 독립 패널일 때만 true)",
        "- `cross_panel_link`: true/false (true이면 `b_multi_panel=true` 및 `hops>=2` 필수)",
        "- `hidden_masking`: 0.0 | 0.5 | 1.0 (`entity_matching`이면 `>= 0.5` 필수)",
        "",
        "## `semantic_guard_violations` 엄격 작성 규칙",
        "- 문항이 실제로 교과 범위를 명백히 이탈한 경우(금지 공식·단과 심화 계산·문항에 미제시된 특정 교과서 단독 모형 요구 등)에만 위반 사유를 문자열로 기록하라.",
        '- "위반 아님", "초과 없음", "허용 범위 내", "경계 수준", "확인 필요" 같은 정상 판정·참고 메모는 절대 넣지 말고 반드시 빈 배열 `[]`로 출력하라.',
        "",
        "## 출력 형식",
        f"반드시 `responses/blind_solve_batch_{batch_idx}.json` 파일에 아래 스키마의 **JSON 배열만** 저장하라:",
        "```json",
        "[",
        "  {",
        '    "task_key": "C13::DCI_17_SP_11_refine",',
        '    "solved_answer": 3,',
        '    "ambiguity_flags": [],',
        '    "pat_6way": "entity_matching",',
        '    "hops": 2,',
        '    "b_tags": ["b_model_spatial"],',
        '    "b_multi_panel": false,',
        '    "cross_panel_link": false,',
        '    "hidden_masking": 0.5,',
        '    "semantic_guard_violations": [],',
        '    "positive_directive": ""',
        "  }",
        "]",
        "```",
        "",
        "---",
    ]

    for entry in entries:
        cid = entry["config_id"]
        cell_id = entry["cell_id"]
        task_key = entry["task_key"]
        run_dir = data_root / "stage_a" / "runs" / cell_id
        aud_ctx = _load_json(run_dir / "auditor_context.json")
        ag_path = run_dir / "context_slices" / "audit_guards_5.md"
        ag_text = ag_path.read_text(encoding="utf-8")[:2000] if ag_path.exists() else ""
        blind_input = _load_json(runs_dir / cid / cell_id / "b2_blind_input.json")

        blocks.extend(
            [
                f"## Task `{task_key}` (목표 CA: `{aud_ctx.get('target_sp')}`)",
                "",
                "### 교과 이탈 감사 가드 (`audit_guards_5.md`)",
                ag_text,
                "",
                "### 검토 대상 문항 (정답·해설 제거됨)",
                "```json",
                json.dumps(blind_input, ensure_ascii=False, indent=2),
                "```",
                "",
                "---",
            ]
        )
    return "\n".join(blocks)


def _render_judge_batch(
    batch_idx: int,
    entries: list[dict[str, Any]],
    data_root: Path,
    runs_dir: Path,
    sp_contracts: dict[str, dict[str, str]],
) -> str:
    blocks: list[str] = [
        f"# Gemini Web Blinded Pairwise KICE Judge — Batch {batch_idx}",
        "",
        "당신은 수능·평가원 통합과학 문항의 **독립 블라인드 비교 평가자(Blinded Pairwise Judge)**이다.",
        "각 Task의 **문항 A**와 **문항 B** 중 하나는 실제 평가원/학평 기출 문항이고 다른 하나는 후보 문항이나, 어느 쪽이 무엇인지 블라인드 처리되어 있다.",
        "두 문항을 오직 문항 자체의 완성도만으로 엄격히 비교 평가하라. (단순히 문장이 길거나 장황하다고 높은 점수를 주지 마라.)",
        "",
        "## 채점 척도 (각 문항별 1~5 정수)",
        "- `coherence`: 자료-발문-보기 간 논리적 정합성과 군더더기 없는 완결성",
        "- `distractor`: 오개념을 정확히 겨냥하는 매력적 오답/선지 변별력",
        "- `depth`: 단순 암기를 넘어 목표 CA·사고 단계(Hops)를 요구하는 깊이",
        "- `polish`: 평가원 기출 수준의 간결·명확한 한국어 과학 표현력",
        "",
        "## 출력 형식",
        f"반드시 `responses/judge_batch_{batch_idx}.json` 파일에 아래 스키마의 **JSON 배열만** 저장하라:",
        "```json",
        "[",
        "  {",
        '    "task_key": "C13::DCI_17_SP_11_refine",',
        '    "winner": "A",',
        '    "scores_a": {"coherence": 4, "distractor": 4, "depth": 4, "polish": 4},',
        '    "scores_b": {"coherence": 4, "distractor": 3, "depth": 4, "polish": 4},',
        '    "rationale": "두 문항의 결정적 품질 차이를 1~2문장으로 요약"',
        "  }",
        "]",
        "```",
        "",
        "---",
    ]

    for entry in entries:
        cid = entry["config_id"]
        cell_id = entry["cell_id"]
        task_key = entry["task_key"]
        cand_slot = entry["cand_slot"]

        run_dir = data_root / "stage_a" / "runs" / cell_id
        gen_ctx = _load_json(run_dir / "generator_context.json")
        aud_ctx = _load_json(run_dir / "auditor_context.json")
        meta = aud_ctx.get("meta") or {}
        target_sp = str(aud_ctx.get("target_sp") or meta.get("resolved_target_sp") or "")
        target_hops = meta.get("resolved_target_hops") or sp_contracts.get(target_sp, {}).get("target_hops") or "2"
        b2_props = (run_dir / "context_slices" / "b2_core_propositions.md").read_text(encoding="utf-8")

        b2 = _load_json(runs_dir / cid / cell_id / "b2_draft.json")
        _, ref_blind = load_kice_benchmark_item(gen_ctx, aud_ctx, data_root=data_root)
        cand_blind = normalize_item_for_blind_judge(b2, is_db_question=False)
        item_a, item_b = (cand_blind, ref_blind) if cand_slot == "A" else (ref_blind, cand_blind)

        blocks.extend(
            [
                f"## Task `{task_key}`",
                f"- 목표 CA: `{target_sp}` ({meta.get('resolved_sp_label')})",
                f"- 목표 Hops: `{target_hops}`",
                f"- 성취기준 핵심 명제 요약: {b2_props}",
                "",
                "### 문항 A",
                "```json",
                json.dumps(item_a, ensure_ascii=False, indent=2),
                "```",
                "",
                "### 문항 B",
                "```json",
                json.dumps(item_b, ensure_ascii=False, indent=2),
                "```",
                "",
                "---",
            ]
        )
    return "\n".join(blocks)


def _render_orchestrator_guide(
    queue_dir: Path,
    blind_files: list[str],
    judge_files: list[str],
    data_root: Path,
    eval_model: str = GEMINI_WEB_EVAL_MODEL,
) -> str:
    q_posix = str(queue_dir.resolve())
    root_posix = str(data_root.resolve())

    lines: list[str] = [
        f"# Gemini Web 단일 세션 Subagent 오케스트레이터 지시서 ({queue_dir.name})",
        "",
        "이 지시서는 **단일 Gemini Web 세션**에서 컨텍스트가 완전히 단절된 **독립 Subagent**들을 실행해",
        "Blind-Solve와 Blinded Pairwise KICE Judge를 교차 오염 없이 한 번에 완료하기 위한 실행 프로토콜이다.",
        "",
        f"> **Gemini Web Eval 모델 표기:** `{eval_model}`",
        "> 참고: 토큰·호출 수·컨텍스트 측정(`f6`, `f7`)이 필요한 Author / Algorithm Critic 단계는 이미 BareLM에서 완료되었으며,",
        "> 여기서는 `f1, f2, f4, f5` 산출용 Eval Harness(Blind-Solve / Pairwise Judge)만 수행한다.",
        "",
        "## 절대 규칙 (컨텍스트 단절 및 블라인드 보장)",
        "1. **부모 오케스트레이터(현재 세션)**는 `blind_solve_batch_*.md`, `judge_batch_*.md`, `manifest.json`, `runs/**/b2_draft.json`의 내용을 **직접 읽지 마라.**",
        "2. 각 배치 파일은 반드시 **서로 독립된 Subagent(`invoke_subagent`)**에 1:1로 위임하라. (Blind-Solve와 Judge는 입력이 완전히 독립적이므로 **모든 배치 Subagent를 병렬로 동시에 띄우는 것을 권장**하며, 필요 시 순차 실행해도 된다.)",
        "3. 모든 Subagent 프롬프트에는 다음 격리 규칙을 명시하라:",
        "   - 자신에게 배정된 단일 배치 `.md` 파일만 WindowsPCAgent 파일 도구로 읽고, 지정된 단일 `responses/*.json` 파일만 저장한다.",
        "   - 다른 배치 파일, 반대 역할 파일(`blind_solve_batch_*.md` ↔ `judge_batch_*.md`), `manifest.json`, `runs/**/b2_draft.json`은 **절대 읽지 않는다**.",
        "   - 완료 시 배치명·처리 Task 수·저장 경로만 간결히 보고한다.",
        "",
        "## Step 1. Subagent 병렬(또는 순차) 실행 목록",
        "",
    ]

    step_no = 1
    if blind_files:
        lines.append("### A. Blind-Solve & Audit Subagents")
        for idx, fname in enumerate(blind_files, start=1):
            in_path = f"{q_posix}\\{fname}"
            out_path = f"{q_posix}\\responses\\{fname.replace('.md', '.json')}"
            lines.extend(
                [
                    f"{step_no}. **Subagent Role**: `Blind-Solve Auditor Batch {idx}`",
                    f"   - **입력 파일 (이 파일만 읽기)**: `{in_path}`",
                    f"   - **출력 파일 (JSON 배열만 저장)**: `{out_path}`",
                    "   - **지시 요약**: WindowsPCAgent 도구로 위 입력 파일만 읽고, 지시된 스키마와 태깅·가드 규칙에 따라 모든 Task를 독립 풀이·감사한 뒤 위 출력 경로에 JSON 배열로 저장하라. `judge_batch_*.md`, `manifest.json`, `b2_draft.json` 등 다른 파일은 절대 읽지 마라.",
                ]
            )
            step_no += 1
        lines.append("")

    if judge_files:
        lines.append("### B. Blinded Pairwise KICE Judge Subagents")
        for idx, fname in enumerate(judge_files, start=1):
            in_path = f"{q_posix}\\{fname}"
            out_path = f"{q_posix}\\responses\\{fname.replace('.md', '.json')}"
            lines.extend(
                [
                    f"{step_no}. **Subagent Role**: `Pairwise KICE Judge Batch {idx}`",
                    f"   - **입력 파일 (이 파일만 읽기)**: `{in_path}`",
                    f"   - **출력 파일 (JSON 배열만 저장)**: `{out_path}`",
                    "   - **지시 요약**: WindowsPCAgent 도구로 위 입력 파일만 읽고, 모든 Task의 문항 A/B를 오직 문항 완성도만으로 엄격히 블라인드 비교 평가한 뒤 위 출력 경로에 JSON 배열로 저장하라. `blind_solve_batch_*.md`, `manifest.json`, `b2_draft.json` 등 다른 파일은 절대 읽지 마라.",
                ]
            )
            step_no += 1
        lines.append("")

    expected_outputs = [
        f"responses/{f.replace('.md', '.json')}" for f in [*blind_files, *judge_files]
    ]
    lines.extend(
        [
            "## Step 2. 결과 파일 확인 및 검증·채점·리포트 갱신",
            f"1. 모든 Subagent가 종료되면 `{q_posix}\\responses` 디렉터리에 아래 파일이 모두 생성되었는지 확인하라:",
            *[f"   - `{p}`" for p in expected_outputs],
            "2. 누락된 파일이 있으면 해당 배치만 새 Subagent로 재실행하라.",
            f"3. 모든 응답 파일이 준비되면 작업 디렉터리 `{root_posix}`에서 아래 명령을 실행해 검증·채점·리포트 갱신을 완료하라:",
            "```powershell",
            f'python experiments/moo_runner.py --import-web-eval "{q_posix}"',
            "```",
            "4. 만약 `[MISSING-*]` 또는 `[INVALID-*]` 오류가 발생하면 해당 오류가 난 배치만 새 독립 Subagent로 재생성한 뒤 위 `--import-web-eval` 명령을 다시 실행하라.",
        ]
    )
    return "\n".join(lines) + "\n"


def export_web_eval_queue(
    pending_tasks: list[dict[str, Any]],
    queue_dir: Path,
    results_path: Path,
    data_root: Path,
    runs_dir: Path,
    allowed_b_tags: tuple[str, ...],
    allowed_pat_6way: tuple[str, ...],
    sp_contracts: dict[str, dict[str, str]],
    batch_size: int = 4,
    eval_model: str = GEMINI_WEB_EVAL_MODEL,
) -> Path:
    """Export pending Blind-Solve & Pairwise Judge tasks into a self-contained Gemini Web queue folder."""
    queue_dir.mkdir(parents=True, exist_ok=True)
    (queue_dir / "responses").mkdir(parents=True, exist_ok=True)

    manifest_tasks: list[dict[str, Any]] = []
    for t in pending_tasks:
        cid = t["config_id"]
        cell_id = t["cell_id"]
        run_dir = data_root / "stage_a" / "runs" / cell_id
        gen_ctx = _load_json(run_dir / "generator_context.json")
        aud_ctx = _load_json(run_dir / "auditor_context.json")
        bench_id, _ = load_kice_benchmark_item(gen_ctx, aud_ctx, data_root=data_root)
        slot_bit = hashlib.md5(f"{cid}::{cell_id}".encode("utf-8")).digest()[0] % 2
        cand_slot = "A" if slot_bit == 0 else "B"

        trial_dir = runs_dir / cid / cell_id
        manifest_tasks.append(
            {
                "task_key": f"{cid}::{cell_id}",
                "config_id": cid,
                "generation": int(t["generation"]),
                "cell_id": cell_id,
                "axes": t["axes"],
                "cand_slot": cand_slot,
                "benchmark_id": bench_id,
                "needs_blind_solve": not (trial_dir / "cross_model_blind_solver.json").exists(),
                "needs_judge": not (trial_dir / "judge.json").exists(),
            }
        )

    blind_entries = [t for t in manifest_tasks if t["needs_blind_solve"]]
    judge_entries = [t for t in manifest_tasks if t["needs_judge"]]

    blind_files: list[str] = []
    for idx, chunk in enumerate(_chunk(blind_entries, batch_size), start=1):
        fname = f"blind_solve_batch_{idx}.md"
        (queue_dir / fname).write_text(
            _render_blind_solve_batch(idx, chunk, data_root, runs_dir, allowed_b_tags, allowed_pat_6way),
            encoding="utf-8",
        )
        blind_files.append(fname)

    judge_files: list[str] = []
    for idx, chunk in enumerate(_chunk(judge_entries, batch_size), start=1):
        fname = f"judge_batch_{idx}.md"
        (queue_dir / fname).write_text(
            _render_judge_batch(idx, chunk, data_root, runs_dir, sp_contracts),
            encoding="utf-8",
        )
        judge_files.append(fname)

    manifest = {
        "batch_id": queue_dir.name,
        "created_at": dt.datetime.now().isoformat(timespec="seconds"),
        "results_path": str(results_path.resolve()),
        "runs_dir": str(runs_dir.resolve()),
        "execution_mode": "gemini_web_subagent_orchestrator",
        "eval_model": eval_model,
        "orchestrator_guide": "GEMINI_WEB_ORCHESTRATOR.md",
        "blind_solve_batches": blind_files,
        "judge_batches": judge_files,
        "tasks": manifest_tasks,
    }
    _save_json(queue_dir / "manifest.json", manifest)

    (queue_dir / "GEMINI_WEB_ORCHESTRATOR.md").write_text(
        _render_orchestrator_guide(queue_dir, blind_files, judge_files, data_root, eval_model=eval_model),
        encoding="utf-8",
    )

    q_posix = str(queue_dir.resolve())
    (queue_dir / "GEMINI_WEB_BLIND_SOLVE.md").write_text(
        "\n".join(
            [
                f"# Gemini Web 실행 지시서 — Blind-Solve ({queue_dir.name})",
                "",
                "이 채팅에서는 **Blind-Solve & Audit만** 수행한다. (`judge_batch_*.md`는 절대 읽지 마라.)",
                "",
                "## 실행 절차",
                *[
                    f"{i}. `{q_posix}\\{f}`를 읽고 모든 Task를 직접 풀이·감사한 뒤 `{q_posix}\\responses\\{f.replace('.md', '.json')}`에 JSON 배열로 저장하라."
                    for i, f in enumerate(blind_files, start=1)
                ],
                "",
                "모든 `responses/blind_solve_batch_*.json` 저장을 마치면 완료 보고만 출력하라.",
            ]
        ),
        encoding="utf-8",
    )

    (queue_dir / "GEMINI_WEB_JUDGE.md").write_text(
        "\n".join(
            [
                f"# Gemini Web 실행 지시서 — Pairwise KICE Judge ({queue_dir.name})",
                "",
                "이 채팅에서는 **Blinded Pairwise KICE Judge만** 수행한다. (`blind_solve_batch_*.md`는 읽지 마라.)",
                "",
                "## 실행 절차",
                *[
                    f"{i}. `{q_posix}\\{f}`를 읽고 모든 Task의 문항 A/B를 블라인드 비교 평가한 뒤 `{q_posix}\\responses\\{f.replace('.md', '.json')}`에 JSON 배열로 저장하라."
                    for i, f in enumerate(judge_files, start=1)
                ],
                f"{len(judge_files) + 1}. `responses/blind_solve_batch_*.json`도 이미 저장되어 있다면 아래 명령을 실행해 검증·채점·리포트 갱신을 완료하라:",
                "```powershell",
                f"python experiments/moo_runner.py --import-web-eval \"{q_posix}\"",
                "```",
            ]
        ),
        encoding="utf-8",
    )
    return queue_dir


def _collect_response_map(resp_dir: Path, prefix: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not resp_dir.exists():
        return out
    for p in sorted(resp_dir.glob(f"{prefix}*.json")):
        parsed = _parse_json_lenient(p.read_text(encoding="utf-8"))
        if isinstance(parsed, list):
            for item in parsed:
                if isinstance(item, dict) and item.get("task_key"):
                    out[str(item["task_key"])] = item
        elif isinstance(parsed, dict):
            if parsed.get("task_key"):
                out[str(parsed["task_key"])] = parsed
            else:
                for k, v in parsed.items():
                    if isinstance(v, dict):
                        out[str(k)] = v
    return out


def import_web_eval_responses(
    queue_dir: Path,
    runs_dir: Path,
    validate_critic: Callable[[Any], dict[str, Any]],
    validate_judge: Callable[[Any], dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    """Validate and write Gemini Web responses into trial checkpoints.

    Returns (manifest, ready_tasks, errors).
    """
    manifest = _load_json(queue_dir / "manifest.json")
    eff_runs_dir = Path(manifest["runs_dir"]) if manifest.get("runs_dir") else runs_dir
    eval_model = str(manifest.get("eval_model") or GEMINI_WEB_EVAL_MODEL)
    resp_dir = queue_dir / "responses"
    blind_map = _collect_response_map(resp_dir, "blind_solve")
    judge_map = _collect_response_map(resp_dir, "judge")

    ready_tasks: list[dict[str, Any]] = []
    errors: list[str] = []

    for task in manifest.get("tasks", []):
        task_key = task["task_key"]
        cid = task["config_id"]
        cell_id = task["cell_id"]
        trial_dir = eff_runs_dir / cid / cell_id
        unbiased_path = trial_dir / "cross_model_blind_solver.json"
        critic_path = trial_dir / "blind_critic.json"
        judge_path = trial_dir / "judge.json"

        task_ok = True

        if not unbiased_path.exists():
            raw_b = blind_map.get(task_key)
            if raw_b is None:
                errors.append(f"[MISSING-BLIND] {task_key}")
                task_ok = False
            else:
                try:
                    clean_b = {k: v for k, v in raw_b.items() if k != "task_key"}
                    unbiased = validate_critic(clean_b)
                    unbiased["eval_model"] = eval_model
                    _save_json(unbiased_path, unbiased)
                except Exception as exc:
                    errors.append(f"[INVALID-BLIND] {task_key}: {exc}")
                    task_ok = False

        if task_ok and unbiased_path.exists():
            unbiased = _load_json(unbiased_path)
            algo_critic_path = trial_dir / "algo_critic.json"
            critic = _load_json(algo_critic_path) if algo_critic_path.exists() else {}
            critic["solved_answer"] = unbiased["solved_answer"]
            critic["ambiguity_flags"] = unbiased.get("ambiguity_flags") or []
            critic["semantic_guard_violations"] = unbiased.get("semantic_guard_violations") or []
            critic["pat_6way"] = unbiased["pat_6way"]
            critic["hops"] = unbiased["hops"]
            critic["b_tags"] = unbiased["b_tags"]
            critic["b_multi_panel"] = unbiased.get("b_multi_panel", False)
            critic["cross_panel_link"] = unbiased.get("cross_panel_link", False)
            critic["hidden_masking"] = unbiased.get("hidden_masking", 0.0)
            critic["eval_model"] = str(unbiased.get("eval_model") or eval_model)
            _save_json(critic_path, critic)

        if not judge_path.exists():
            raw_j = judge_map.get(task_key)
            if raw_j is None:
                errors.append(f"[MISSING-JUDGE] {task_key}")
                task_ok = False
            else:
                try:
                    clean_j = {k: v for k, v in raw_j.items() if k != "task_key"}
                    judge = validate_judge(clean_j)
                    judge["cand_slot"] = task["cand_slot"]
                    judge["benchmark_id"] = task["benchmark_id"]
                    judge["eval_model"] = eval_model
                    _save_json(judge_path, judge)
                except Exception as exc:
                    errors.append(f"[INVALID-JUDGE] {task_key}: {exc}")
                    task_ok = False

        if task_ok and critic_path.exists() and judge_path.exists():
            ready_tasks.append(task)

    return manifest, ready_tasks, errors
