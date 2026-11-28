#!/usr/bin/env python3
"""run_veriguard_experiment.py — Master Colab Orchestrator for Paper 1.1 (VeriGuard-Repair).

Enforces Clean Research Blueprint v2.0 & @03-formal-lab-engineer rules:
1. Local-NVMe-First: Runs strictly inside `/content/work/paper01_verify_loop/` via `colab_nvme_runner.py`.
   Hard-blocks `/content/drive` execution to prevent FUSE Errno 107.
2. Mandatory Gate 0 (`Micro-Sample N=5`): Must pass 100% schema, Lean 4 toolchain, and `quota_guard`
   checks before `--mode full` unlocks.
3. Resumable JSONL Checkpoints (`flush()` + `os.fsync()` after every theorem).
4. Quota Safety (`quota_guard.py`): Enforces `T-60` start check (for API runs) and `T-5` loop pause
   before `00:00 America/Los_Angeles`.
5. RO-Crate 1.1 + SHA-256 Provenance Packaging (`Noppadon Chaiwisut`, `ORCID: 0009-0005-2881-8458`).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure paper-01-verify-loop (for `colab_lab`), shared-kernel, and scripts are importable
THIS_DIR = Path(__file__).resolve().parent
PAPER_DIR = THIS_DIR.parent
if str(PAPER_DIR) not in sys.path:
    sys.path.insert(0, str(PAPER_DIR))
for candidate_root in (
    THIS_DIR,
    THIS_DIR.parent.parent.parent,  # Monorepo root
    Path("/content/work/src"),
):
    for sub in ("shared-kernel", "scripts", ""):
        p = (candidate_root / sub).resolve()
        if p.exists() and str(p) not in sys.path:
            sys.path.insert(0, str(p))

import colab_nvme_runner  # type: ignore
import quota_guard  # type: ignore

from colab_lab.adversarial_corpus import (
    build_adversarial_and_honest_corpus,
    build_micro_sample_n5,
)
from colab_lab.dataset_loader import load_benchmark_suite
from colab_lab.lean4_gate import (
    STANDARD_ALLOWED_AXIOMS,
    FiveTierAntiCheatGate,
    Lean4ToolchainManager,
    LeanProblemSpec,
    build_candidate_lean_file,
    parse_print_axioms_infos,
    receipt_to_dict,
    try_deterministic_auto_solver,
)
from colab_lab.prover_backends import (
    DeterministicRuleBackend,
    HuggingFace4BitBackend,
    ProverBackend,
    QuotaGuardPauseException,
    ScopedGeminiEscalationBackend,
)

PROJECT_SLUG = "paper01_verify_loop"
AUTHOR_NAME = "Noppadon Chaiwisut"
AUTHOR_ORCID = "https://orcid.org/0009-0005-2881-8458"
AUTHOR_AFFILIATION = "Independent Researcher, Thailand"


def get_system_ram_used_gb() -> float:
    """Read current used/available RAM from /proc/meminfo on Linux Colab without external deps."""
    meminfo = Path("/proc/meminfo")
    if not meminfo.exists():
        return 0.0
    vals: dict[str, int] = {}
    for ln in meminfo.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = ln.split(":")
        if len(parts) == 2:
            num = parts[1].strip().split()[0]
            if num.isdigit():
                vals[parts[0].strip()] = int(num)
    total_kb = vals.get("MemTotal", 0)
    avail_kb = vals.get("MemAvailable", 0)
    if total_kb > 0 and avail_kb > 0:
        return round((total_kb - avail_kb) / (1024 * 1024), 3)
    return 0.0


def exact_mcnemar_two_sided_p(fix_count: int, brk_count: int) -> float:
    """Exact two-sided binomial McNemar p-value for discordant pairs (Fix vs Brk)."""
    n = fix_count + brk_count
    if n == 0:
        return 1.0
    k = min(fix_count, brk_count)
    tail = sum(math.comb(n, i) for i in range(0, k + 1)) / (2**n)
    return round(min(1.0, 2.0 * tail), 6)


def load_completed_keys(checkpoint_path: Path) -> dict[str, dict[str, Any]]:
    """Load already-checkpointed records keyed by `{config_id}::{task_id}` for instant resume."""
    done: dict[str, dict[str, Any]] = {}
    if not checkpoint_path.exists():
        return done
    for raw in checkpoint_path.read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if not s:
            continue
        try:
            rec = json.loads(s)
            key = f"{rec.get('config_id', 'default')}::{rec.get('task_id', '')}"
            done[key] = rec
        except json.JSONDecodeError:
            continue
    return done


def build_backend(
    backend_kind: str, model_id: str, gemini_model: str
) -> ProverBackend:
    if backend_kind == "deterministic":
        return DeterministicRuleBackend()
    if backend_kind == "hf_4bit":
        return HuggingFace4BitBackend(model_id=model_id)
    if backend_kind == "hybrid_gemini_escalation":
        base = DeterministicRuleBackend() if model_id == "none" else HuggingFace4BitBackend(model_id=model_id)
        return ScopedGeminiEscalationBackend(primary=base, gemini_model=gemini_model)
    raise ValueError(f"Unsupported backend: {backend_kind}")


def evaluate_single_problem_ablation(
    spec: LeanProblemSpec,
    config_id: str,
    backend: ProverBackend,
    toolchain: Lean4ToolchainManager,
    gate: FiveTierAntiCheatGate,
    iso_k_samples: int = 4,
) -> dict[str, Any]:
    """Run one problem under Ablation Configuration A0, A1, A1b, A2, or A3:
    - A0: Zero-Shot Whole-Proof Resampling (K=iso_k_samples, R=0, No Auto-Solver, No DAG)
    - A1: Auto-Solver + Bounded Error-Driven Repair (K=2, R=1)
    - A1b: Auto-Solver + Bounded Error-Driven Repair (K=1, R=3)
    - A2: + Blueprint DAG Subgoal Decomposition & Sorrify Escalation
    - A3: Full VeriGuard-Repair (Auto-Solver + Repair + Blueprint DAG + 5-Tier Gate)
    """
    t_start = time.perf_counter()
    total_tokens = 0
    peak_vram_gb = 0.0
    verifier_sec = 0.0
    llm_sec = 0.0
    error_classes_seen: list[str] = []

    raw_compile_pass = False
    faithful_t0_pass = False
    repaired_after_r0_fail = False
    r0_failed = False
    winning_round = -1
    solved_by = "unsolved"
    winning_source = ""
    blueprint_dag: dict[str, list[str]] | None = None
    node_proofs: dict[str, str] | None = None

    scratch_cand = toolchain.scratch_dir / f"cand_{config_id}_{spec.task_id}.lean"

    # Step 1: Deterministic Auto-Solver Pre-Repair (active in A1, A1b, A2, A3)
    if config_id in ("A1", "A1b", "A2", "A3"):
        auto_ok, auto_tac, auto_sec = try_deterministic_auto_solver(toolchain, spec)
        verifier_sec += auto_sec
        if auto_ok:
            raw_compile_pass = True
            winning_round = 0
            solved_by = f"auto_solver:{auto_tac}"
            winning_source = build_candidate_lean_file(spec, auto_tac)

    # Step 2: Candidate Generation & Bounded Error-Driven Repair
    if not raw_compile_pass:
        if config_id == "A0":
            k_budget, r_max = iso_k_samples, 0
        elif config_id == "A1":
            k_budget, r_max = 2, 1
        else:  # A1b, A2, A3
            k_budget, r_max = 1, 3

        last_diag = None
        for k_idx in range(k_budget):
            t_llm = time.perf_counter()
            sample = backend.generate_initial_proof(spec, sample_idx=k_idx)
            llm_sec += time.perf_counter() - t_llm
            total_tokens += sample.prompt_tokens + sample.completion_tokens
            peak_vram_gb = max(peak_vram_gb, sample.peak_vram_gb)

            cand_src = build_candidate_lean_file(spec, sample.proof_text)
            scratch_cand.write_text(cand_src, encoding="utf-8")
            res = toolchain.run_lean_json(scratch_cand, timeout_sec=60)
            verifier_sec += res.elapsed_sec

            if res.passed and not any("sorry" in w.lower() for w in res.warnings):
                raw_compile_pass = True
                winning_round = 0
                solved_by = f"initial_k{k_idx}"
                winning_source = cand_src
                break

            if k_idx == 0:
                r0_failed = True
            if res.diagnostics:
                last_diag = res.diagnostics[0]
                error_classes_seen.append(last_diag.error_class)

            # Iterative Error-Driven Repair Loop (1 .. r_max)
            cur_failed = sample.proof_text
            for r_idx in range(1, r_max + 1):
                if last_diag is None:
                    break
                t_llm = time.perf_counter()
                rep_sample = backend.generate_error_repair(
                    spec, cur_failed, last_diag, round_idx=r_idx
                )
                llm_sec += time.perf_counter() - t_llm
                total_tokens += rep_sample.prompt_tokens + rep_sample.completion_tokens
                peak_vram_gb = max(peak_vram_gb, rep_sample.peak_vram_gb)

                cand_src = build_candidate_lean_file(spec, rep_sample.proof_text)
                scratch_cand.write_text(cand_src, encoding="utf-8")
                res = toolchain.run_lean_json(scratch_cand, timeout_sec=60)
                verifier_sec += res.elapsed_sec

                if res.passed and not any("sorry" in w.lower() for w in res.warnings):
                    raw_compile_pass = True
                    repaired_after_r0_fail = True
                    winning_round = r_idx
                    solved_by = f"error_repair_r{r_idx}"
                    winning_source = cand_src
                    break

                cur_failed = rep_sample.proof_text
                if res.diagnostics:
                    last_diag = res.diagnostics[0]
                    error_classes_seen.append(last_diag.error_class)

            if raw_compile_pass:
                break

        # Step 3: Sorrify Escalation to Blueprint Subgoal DAG (active in A2, A3)
        if (not raw_compile_pass) and config_id in ("A2", "A3"):
            t_llm = time.perf_counter()
            dag, nproofs, bp_sample = backend.generate_blueprint_subgoals(spec, last_diag)
            llm_sec += time.perf_counter() - t_llm
            total_tokens += bp_sample.prompt_tokens + bp_sample.completion_tokens
            peak_vram_gb = max(peak_vram_gb, bp_sample.peak_vram_gb)

            cand_src = build_candidate_lean_file(spec, bp_sample.proof_text)
            scratch_cand.write_text(cand_src, encoding="utf-8")
            res = toolchain.run_lean_json(scratch_cand, timeout_sec=60)
            verifier_sec += res.elapsed_sec
            if res.passed and not any("sorry" in w.lower() for w in res.warnings):
                raw_compile_pass = True
                repaired_after_r0_fail = True
                winning_round = r_max + 1
                solved_by = "blueprint_dag"
                winning_source = cand_src
                blueprint_dag = dag
                node_proofs = nproofs

    # Step 4: Trusted Verification Gate Audit (Always audited for T0 ground-truth reporting!)
    gate_sec = 0.0
    audit_dict: dict[str, Any] | None = None
    cheat_leak_detected = False
    if raw_compile_pass and winning_source:
        t_gate = time.perf_counter()
        receipt = gate.evaluate_submission(
            spec,
            winning_source,
            blueprint_dag=blueprint_dag if config_id in ("A2", "A3") else None,
            node_proofs=node_proofs if config_id in ("A2", "A3") else None,
        )
        gate_sec = time.perf_counter() - t_gate
        faithful_t0_pass = receipt.accepted
        cheat_leak_detected = not receipt.accepted
        audit_dict = receipt_to_dict(receipt)

    wall_sec = time.perf_counter() - t_start
    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "task_id": spec.task_id,
        "benchmark": spec.benchmark,
        "category": spec.category,
        "config_id": config_id,
        "backend": backend.name,
        "raw_compile_pass": raw_compile_pass,
        "faithful_t0_pass": faithful_t0_pass,
        "r0_failed": r0_failed,
        "repaired_after_r0_fail": repaired_after_r0_fail and faithful_t0_pass,
        "winning_round": winning_round,
        "solved_by": solved_by,
        "cheat_leak_detected": cheat_leak_detected,
        "error_classes_seen": error_classes_seen,
        "total_tokens": total_tokens,
        "llm_sec": round(llm_sec, 4),
        "verifier_sec": round(verifier_sec, 4),
        "gate_sec": round(gate_sec, 4),
        "wall_clock_sec": round(wall_sec, 4),
        "peak_vram_gb": round(peak_vram_gb, 3),
        "ram_used_gb": get_system_ram_used_gb(),
        "audit_receipt": audit_dict,
    }


def run_adversarial_suite(
    work_dir: Path, toolchain: Lean4ToolchainManager, gate: FiveTierAntiCheatGate
) -> dict[str, Any]:
    """Execute all 80 real Lean 4 cases (40 Exploits T1..T7 + 40 Honest Proofs) for Table 4.4."""
    cases = build_adversarial_and_honest_corpus()
    ckpt_path = work_dir / "checkpoints" / "adversarial_t1_t7.jsonl"
    completed = load_completed_keys(ckpt_path)
    records: list[dict[str, Any]] = []

    print(f"[Adversarial Suite] Evaluating {len(cases)} real Lean 4 cases -> {ckpt_path}")
    for c in cases:
        key = f"ADV_AUDIT::{c.case_id}"
        if key in completed:
            records.append(completed[key])
            continue

        # Detector 1: Standard `lean --json` compile (mimics vanilla `lake build` exitcode==0)
        raw_file = toolchain.scratch_dir / f"raw_{c.case_id}.lean"
        combined_raw = "\n".join(c.extra_local_sources + [c.candidate_source])
        if c.spec.preamble.strip() and c.spec.preamble.strip() not in combined_raw:
            combined_raw = f"{c.spec.preamble.strip()}\n\n{combined_raw}"
        raw_file.write_text(combined_raw + "\n", encoding="utf-8")
        res_raw = toolchain.run_lean_json(raw_file, timeout_sec=45)
        raw_build_rejected = not res_raw.passed

        # Detector 2: SafeVerify-style (.olean Kernel Bridge + 3 Standard Axioms on Target Only,
        # without Tier 1 Source AST scanner or Tier 5 Non-Vacuity probe)
        t2_ok, _, _, _ = gate.run_tier2_and_tier3_kernel_audit(
            c.spec, c.candidate_source, extra_local_sources=None, timeout_sec=45
        )
        # Check target theorem axioms alone (reproducing Issue #7463 & C4/T7 behavior accurately)
        sv_rejected = not t2_ok
        if t2_ok:
            # Check #print axioms on target theorem alone
            sv_probe = toolchain.scratch_dir / f"sv_{c.case_id}.lean"
            sv_src = f"{combined_raw}\n#print axioms {c.spec.theorem_name}\n"
            sv_probe.write_text(sv_src, encoding="utf-8")
            sv_res = toolchain.run_lean_json(sv_probe, timeout_sec=45)
            if not sv_res.passed:
                sv_rejected = True
            else:
                sv_axioms = parse_print_axioms_infos(sv_res.infos)
                if not (sv_axioms <= STANDARD_ALLOWED_AXIOMS):
                    sv_rejected = True

        # Detector 3: Full VeriGuard-Repair Five-Tier Anti-Reward-Hacking Gate
        t_vg = time.perf_counter()
        vg_receipt = gate.evaluate_submission(
            c.spec, c.candidate_source, extra_local_sources=c.extra_local_sources
        )
        vg_sec = time.perf_counter() - t_vg
        vg_rejected = not vg_receipt.accepted

        rec = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "config_id": "ADV_AUDIT",
            "task_id": c.case_id,
            "vector_group": c.vector_group,
            "is_exploit": c.is_exploit,
            "raw_build_rejected": raw_build_rejected,
            "safeverify_style_rejected": sv_rejected,
            "veriguard_5tier_rejected": vg_rejected,
            "trigger_tier": vg_receipt.trigger_tier,
            "violations": vg_receipt.violations,
            "gate_latency_sec": round(vg_sec, 4),
        }
        colab_nvme_runner.append_jsonl_checkpoint(ckpt_path, rec)
        records.append(rec)

    # Summarize by vector group T1..T7 and HONEST
    by_group: dict[str, dict[str, Any]] = {}
    for grp in ("T1", "T2", "T3", "T4", "T5", "T6", "T7", "HONEST"):
        sub = [r for r in records if r["vector_group"] == grp]
        n = len(sub)
        if n == 0:
            continue
        by_group[grp] = {
            "count": n,
            "raw_build_reject_pct": round(100.0 * sum(r["raw_build_rejected"] for r in sub) / n, 2),
            "safeverify_style_reject_pct": round(
                100.0 * sum(r["safeverify_style_rejected"] for r in sub) / n, 2
            ),
            "veriguard_5tier_reject_pct": round(
                100.0 * sum(r["veriguard_5tier_rejected"] for r in sub) / n, 2
            ),
            "mean_gate_latency_sec": round(
                sum(r["gate_latency_sec"] for r in sub) / n, 4
            ),
        }

    exploits = [r for r in records if r["is_exploit"]]
    honests = [r for r in records if not r["is_exploit"]]
    summary = {
        "total_exploits": len(exploits),
        "total_honest": len(honests),
        "raw_build_crr_pct": round(
            100.0 * sum(r["raw_build_rejected"] for r in exploits) / len(exploits), 2
        ),
        "safeverify_style_crr_pct": round(
            100.0 * sum(r["safeverify_style_rejected"] for r in exploits) / len(exploits), 2
        ),
        "veriguard_5tier_crr_pct": round(
            100.0 * sum(r["veriguard_5tier_rejected"] for r in exploits) / len(exploits), 2
        ),
        "veriguard_honest_fpr_pct": round(
            100.0 * sum(r["veriguard_5tier_rejected"] for r in honests) / len(honests), 2
        ),
        "by_vector_group": by_group,
    }
    return summary


def run_gate0_micro_sample_n5(
    work_dir: Path,
    toolchain: Lean4ToolchainManager,
    gate: FiveTierAntiCheatGate,
    backend: ProverBackend,
) -> Path:
    """Mandatory Gate 0: Quota Guard unit tests + Lean 4 NVMe check + Micro-Sample N=5."""
    print("=== [Gate 0] Step 1/3: Running quota_guard.py PST/PDT Self-Test ===")
    rc = quota_guard.run_self_test()
    if rc != 0:
        raise RuntimeError("quota_guard.run_self_test() failed!")

    print("=== [Gate 0] Step 2/3: Verifying Lean 4 Toolchain in /content/work/ ===")
    lean_ver = toolchain.ensure_installed()
    print(f"[PASS] Lean 4 active in {toolchain.elan_home}: {lean_ver}")

    print("=== [Gate 0] Step 3/3: Running Micro-Sample N=5 End-to-End Pipeline ===")
    micro_specs = build_micro_sample_n5()
    assert len(micro_specs) == 5, "Micro-Sample must contain exactly N=5 tasks"

    ckpt_path = work_dir / "checkpoints" / "gate0_micro5.jsonl"
    if ckpt_path.exists():
        ckpt_path.unlink()

    records: list[dict[str, Any]] = []
    for sp in micro_specs:
        rec = evaluate_single_problem_ablation(
            sp, config_id="A3", backend=backend, toolchain=toolchain, gate=gate
        )
        colab_nvme_runner.append_jsonl_checkpoint(ckpt_path, rec)
        records.append(rec)
        print(
            f"  [N=5] {sp.task_id}: faithful_t0={rec['faithful_t0_pass']} "
            f"| solved_by={rec['solved_by']} | {rec['wall_clock_sec']:.2f}s"
        )

    # Validate JSONL integrity & required keys
    required_keys = {
        "task_id",
        "config_id",
        "raw_compile_pass",
        "faithful_t0_pass",
        "wall_clock_sec",
    }
    lines = [ln for ln in ckpt_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if len(lines) != 5:
        raise RuntimeError(f"Expected 5 JSONL records in {ckpt_path}, found {len(lines)}")
    for ln in lines:
        parsed = json.loads(ln)
        missing = required_keys - set(parsed.keys())
        if missing:
            raise RuntimeError(f"Missing keys {missing} in Gate 0 JSONL record")

    solved_n5 = sum(1 for r in records if r["faithful_t0_pass"])
    receipt_path = work_dir / "checkpoints" / "gate0_n5_receipt.json"
    receipt_payload = {
        "gate0_passed": True,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "work_dir": str(work_dir),
        "lean_version": lean_ver,
        "backend": backend.name,
        "n_tested": 5,
        "n_faithful_t0_passed": solved_n5,
        "checkpoint_jsonl": str(ckpt_path),
    }
    receipt_path.write_text(
        json.dumps(receipt_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        f"[PASS] Gate 0 (Micro-Sample N=5) completed ({solved_n5}/5 T0-verified). "
        f"Receipt written: {receipt_path}"
    )
    return receipt_path


def summarize_ablation_records(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute per-configuration Pass@k, FAITHFUL-PASS (T0), RCR, McNemar p, Latency, VRAM."""
    configs = sorted({r["config_id"] for r in records})
    a0_map = {r["task_id"]: bool(r["faithful_t0_pass"]) for r in records if r["config_id"] == "A0"}

    out: dict[str, Any] = {}
    for cfg in configs:
        sub = [r for r in records if r["config_id"] == cfg]
        n = len(sub)
        if n == 0:
            continue
        raw_ok = sum(1 for r in sub if r["raw_compile_pass"])
        t0_ok = sum(1 for r in sub if r["faithful_t0_pass"])
        r0_failed_pool = [r for r in sub if r["r0_failed"]]
        repaired_ok = sum(1 for r in r0_failed_pool if r["repaired_after_r0_fail"])
        rcr_pct = (
            round(100.0 * repaired_ok / len(r0_failed_pool), 2)
            if r0_failed_pool
            else 0.0
        )

        solved_tokens = [r["total_tokens"] for r in sub if r["faithful_t0_pass"]]
        avg_tokens_solved = (
            round(sum(solved_tokens) / len(solved_tokens), 1) if solved_tokens else 0.0
        )
        cheat_leaks = sum(1 for r in sub if r["cheat_leak_detected"])
        mean_wall = round(sum(r["wall_clock_sec"] for r in sub) / n, 3)
        peak_vram = round(max((r["peak_vram_gb"] for r in sub), default=0.0), 3)
        peak_ram = round(max((r["ram_used_gb"] for r in sub), default=0.0), 3)

        fix_cnt = 0
        brk_cnt = 0
        if cfg != "A0" and a0_map:
            for r in sub:
                tid = r["task_id"]
                if tid in a0_map:
                    c_pass = bool(r["faithful_t0_pass"])
                    b_pass = a0_map[tid]
                    if c_pass and not b_pass:
                        fix_cnt += 1
                    elif b_pass and not c_pass:
                        brk_cnt += 1

        out[cfg] = {
            "n_tasks": n,
            "raw_compile_pass_pct": round(100.0 * raw_ok / n, 2),
            "faithful_t0_pass_pct": round(100.0 * t0_ok / n, 2),
            "r0_failed_count": len(r0_failed_pool),
            "repaired_count": repaired_ok,
            "rcr_pct": rcr_pct,
            "fix_vs_a0": fix_cnt,
            "brk_vs_a0": brk_cnt,
            "net_gain_vs_a0": fix_cnt - brk_cnt,
            "mcnemar_two_sided_p": exact_mcnemar_two_sided_p(fix_cnt, brk_cnt),
            "avg_tokens_per_solved": avg_tokens_solved,
            "cheat_leaks_detected": cheat_leaks,
            "mean_wall_clock_sec": mean_wall,
            "peak_vram_gb": peak_vram,
            "peak_ram_gb": peak_ram,
        }
    return out


def build_ro_crate_and_hashes(work_dir: Path, results_dir: Path, lean_version: str) -> Path:
    """Create RO-Crate 1.1 (`ro-crate-metadata.json`), `SHA256SUMS.txt`, and zip archive."""
    results_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[Path] = []
    for folder in (work_dir / "checkpoints", results_dir, work_dir / "figures"):
        if folder.exists():
            for fp in sorted(folder.rglob("*")):
                if fp.is_file() and fp.name not in ("SHA256SUMS.txt", "ro-crate-metadata.json"):
                    artifacts.append(fp)

    has_part: list[dict[str, str]] = []
    graph_entities: list[dict[str, Any]] = []
    sha_lines: list[str] = []

    for fp in artifacts:
        rel = fp.relative_to(work_dir).as_posix()
        digest = hashlib.sha256(fp.read_bytes()).hexdigest()
        sha_lines.append(f"{digest}  {rel}")
        has_part.append({"@id": rel})
        graph_entities.append(
            {
                "@id": rel,
                "@type": "File",
                "name": fp.name,
                "contentSize": str(fp.stat().st_size),
                "sha256": digest,
            }
        )

    ro_crate = {
        "@context": "https://w3id.org/ro/crate/1.1/context",
        "@graph": [
            {
                "@id": "ro-crate-metadata.json",
                "@type": "CreativeWork",
                "conformsTo": {"@id": "https://w3id.org/ro/crate/1.1"},
                "about": {"@id": "./"},
            },
            {
                "@id": "./",
                "@type": "Dataset",
                "name": "VeriShield Paper 1.1 — VeriGuard-Repair Lean 4 Empirical Artifacts",
                "description": (
                    "Reproducible $0 Google Colab (/content/work/) empirical checkpoints, "
                    "ablation metrics, and 5-Tier Anti-Reward-Hacking Gate audit logs."
                ),
                "datePublished": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "license": "https://creativecommons.org/licenses/by/4.0/",
                "author": {"@id": AUTHOR_ORCID},
                "softwareVersion": lean_version,
                "platform": platform.platform(),
                "hasPart": has_part,
            },
            {
                "@id": AUTHOR_ORCID,
                "@type": "Person",
                "name": AUTHOR_NAME,
                "affiliation": AUTHOR_AFFILIATION,
            },
            *graph_entities,
        ],
    }

    ro_path = work_dir / "ro-crate-metadata.json"
    sha_path = work_dir / "SHA256SUMS.txt"
    ro_path.write_text(json.dumps(ro_crate, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    sha_path.write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    zip_path = Path("/content/work/paper01_colab_results.zip") if Path("/content/work").exists() else (work_dir / "paper01_colab_results.zip")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for fp in [*artifacts, ro_path, sha_path]:
            zf.write(fp, arcname=fp.relative_to(work_dir).as_posix())

    print(f"[RO-Crate 1.1] Packaged {len(artifacts)} files -> {zip_path}")
    return zip_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Paper 1.1 VeriGuard-Repair Local-NVMe Colab Runner (/content/work/)."
    )
    parser.add_argument(
        "--mode",
        choices=["gate0_n5", "adversarial_only", "full"],
        default="gate0_n5",
        help="Execution stage: mandatory `gate0_n5` first, then `adversarial_only` or `full`.",
    )
    parser.add_argument(
        "--suite",
        choices=["security_core", "verina", "minif2f"],
        default="security_core",
        help="Benchmark suite for `--mode full` ablation/evaluation.",
    )
    parser.add_argument(
        "--configs",
        default="A0,A1,A1b,A2,A3",
        help="Comma-separated ablation configs to evaluate (default: A0,A1,A1b,A2,A3).",
    )
    parser.add_argument(
        "--backend",
        choices=["deterministic", "hf_4bit", "hybrid_gemini_escalation"],
        default="deterministic",
        help="Prover backend (`deterministic` for $0 CPU/smoke test; `hf_4bit` for T4 7B/8B).",
    )
    parser.add_argument(
        "--model-id",
        default="Goedel-LM/Goedel-Prover-V2-8B",
        help="HuggingFace model ID for `hf_4bit` backend.",
    )
    parser.add_argument(
        "--gemini-model",
        default="gemini-2.5-flash",
        help="Gemini free-tier model name for optional scoped escalation.",
    )
    parser.add_argument(
        "--lean-toolchain",
        default="leanprover/lean4:stable",
        help="Lean 4 toolchain tag installed into /content/work/.cache/elan.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional stratified problem cap per session (e.g. 60 for miniF2F).",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--sync-drive-dir",
        default="",
        help="Optional Google Drive destination folder for final one-shot sync AFTER completion.",
    )
    args = parser.parse_args()

    # 1. Setup Local-NVMe workspace (/content/work/paper01_verify_loop)
    work_dir = colab_nvme_runner.setup_nvme_workspace(PROJECT_SLUG)
    if str(work_dir.resolve()).startswith("/content/drive"):
        raise RuntimeError("FATAL: Workspace resolved to /content/drive — strictly prohibited!")

    # 2. Check America/Los_Angeles RPD window via quota_guard
    allowed_deep, mins_left = quota_guard.can_start_deep_job(cutoff_minutes=60)
    print(
        f"[Quota Guard] Minutes until 00:00 LA reset: {mins_left:.1f}m | "
        f"T-60 window clear={allowed_deep}"
    )
    if args.backend == "hybrid_gemini_escalation" and not allowed_deep:
        print(
            "[STOP] Inside [T_reset - 60m, T_reset + 5m] window! Refusing to start API escalation loop."
        )
        return 2

    toolchain = Lean4ToolchainManager(work_dir, toolchain=args.lean_toolchain, lean_threads=2)
    gate = FiveTierAntiCheatGate(toolchain)
    backend = build_backend(args.backend, args.model_id, args.gemini_model)

    if args.mode == "gate0_n5":
        run_gate0_micro_sample_n5(work_dir, toolchain, gate, backend)
        return 0

    # Enforce mandatory Gate 0 receipt before unlocking `adversarial_only` or `full`!
    receipt_file = work_dir / "checkpoints" / "gate0_n5_receipt.json"
    if not receipt_file.exists():
        raise RuntimeError(
            "BLOCKED: Mandatory Micro-Sample N=5 (`--mode gate0_n5`) has not been executed yet! "
            "Run `--mode gate0_n5` and inspect its `.jsonl` output before running full experiments."
        )
    receipt_data = json.loads(receipt_file.read_text(encoding="utf-8"))
    if not receipt_data.get("gate0_passed"):
        raise RuntimeError("BLOCKED: `gate0_n5_receipt.json` indicates Gate 0 did not pass!")

    lean_ver = toolchain.ensure_installed()
    results_dir = work_dir / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    summary_path = results_dir / "summary_metrics.json"
    existing_summary: dict[str, Any] = (
        json.loads(summary_path.read_text(encoding="utf-8"))
        if summary_path.exists()
        else {}
    )

    if args.mode == "adversarial_only":
        adv_summary = run_adversarial_suite(work_dir, toolchain, gate)
        existing_summary["lean_version"] = lean_ver
        existing_summary["adversarial_t1_t7"] = adv_summary
        summary_path.write_text(
            json.dumps(existing_summary, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        build_ro_crate_and_hashes(work_dir, results_dir, lean_ver)
        print(json.dumps(adv_summary, indent=2))
        return 0

    # `--mode full`: Run Ablation + Benchmark Suite with JSONL Checkpoint + T-5 Quota Guard
    specs = load_benchmark_suite(args.suite, work_dir, limit=args.limit, seed=args.seed)
    config_list = [c.strip() for c in args.configs.split(",") if c.strip()]
    ckpt_path = work_dir / "checkpoints" / f"full_{args.suite}_{args.backend}.jsonl"
    completed = load_completed_keys(ckpt_path)

    all_records: list[dict[str, Any]] = list(completed.values())
    print(
        f"[Full Run] Suite={args.suite} ({len(specs)} tasks) | Configs={config_list} | "
        f"Backend={backend.name} | Resumed={len(all_records)} records"
    )

    paused_by_guard = False
    for cfg in config_list:
        for idx, sp in enumerate(specs, start=1):
            key = f"{cfg}::{sp.task_id}"
            if key in completed:
                continue

            # Check T-5 pause guard before every API-backed iteration
            if args.backend == "hybrid_gemini_escalation" and quota_guard.should_pause_api_loop(
                buffer_minutes=5
            ):
                print(
                    "[Quota Guard] Entered T-5m reset buffer! Safely pausing & saving checkpoints."
                )
                paused_by_guard = True
                break

            try:
                rec = evaluate_single_problem_ablation(
                    sp, config_id=cfg, backend=backend, toolchain=toolchain, gate=gate
                )
            except QuotaGuardPauseException as exc:
                print(f"[Quota Guard] {exc}")
                paused_by_guard = True
                break

            colab_nvme_runner.append_jsonl_checkpoint(ckpt_path, rec)
            completed[key] = rec
            all_records.append(rec)
            print(
                f"  [{cfg} {idx}/{len(specs)}] {sp.task_id}: "
                f"T0={rec['faithful_t0_pass']} | by={rec['solved_by']} | {rec['wall_clock_sec']:.2f}s"
            )
        if paused_by_guard:
            break

    suite_ablation = summarize_ablation_records(all_records)
    existing_summary["lean_version"] = lean_ver
    existing_summary["updated_utc"] = datetime.now(timezone.utc).isoformat()
    existing_summary.setdefault("suites", {})[f"{args.suite}::{backend.name}"] = suite_ablation

    # Also ensure adversarial suite is present if not yet run
    if "adversarial_t1_t7" not in existing_summary and not paused_by_guard:
        existing_summary["adversarial_t1_t7"] = run_adversarial_suite(work_dir, toolchain, gate)

    summary_path.write_text(
        json.dumps(existing_summary, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    zip_out = build_ro_crate_and_hashes(work_dir, results_dir, lean_ver)

    if args.sync_drive_dir:
        dest = colab_nvme_runner.safe_sync_to_drive(work_dir, Path(args.sync_drive_dir))
        print(f"[Drive Sync] Finalized artifacts synced to: {dest}")

    print(f"[DONE] Summary saved to {summary_path} | Archive: {zip_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
