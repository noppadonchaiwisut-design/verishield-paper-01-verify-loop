#!/usr/bin/env python3
"""dataset_loader.py — Benchmark Loaders for Paper 1.1 on /content/work/.

Supports:
- `micro5`: Mandatory 5-problem smoke test gate (`Gate 0`)
- `security_core`: 30 pure-Lean-4 security policy, bounds, IFC & inductive verification tasks
  (0 GB Mathlib overhead; < 1s per Lean check; covers trivial, medium, and multi-lemma tasks)
- `verina`: Downloads & parses `sunblaze-ucb/verina` from HuggingFace into `/content/work/`
- `minif2f`: Downloads & parses `miniF2F-lean4` test theorems into `/content/work/`
"""
from __future__ import annotations

import json
import random
import re
import subprocess
from pathlib import Path

from .adversarial_corpus import build_micro_sample_n5
from .lean4_gate import LeanProblemSpec, split_theorem_header


def build_security_core_30() -> list[LeanProblemSpec]:
    """30 pure-Lean-4 security & program verification theorems stratified across 3 difficulty tiers:
    - Tier S1 (10 tasks): Linear bounds, quota guards & capability lattice properties
    - Tier S2 (10 tasks): Branching policy interpreters, taint propagation & state transitions
      (Auto-solver alone fails on unfolded custom defs unless unfolded/split!)
    - Tier S3 (10 tasks): Recursive audit log / list filtering / multi-step security invariants
      (Requires induction, helper lemmas, or Blueprint DAG subgoal decomposition!)
    """
    tasks: list[LeanProblemSpec] = []

    # Tier S1 (1..10): Bounds, Overflow Guards & Quota Windows
    s1_defs = [
        (
            "sec01_ring_idx",
            "(idx cap : Nat) (h_pos : cap > 0)",
            "(idx % cap) < cap",
            "-- Ring buffer index safety",
            "Nat.mod_lt guarantees modulo index stays strictly below non-zero capacity.",
        ),
        (
            "sec02_packet_frame",
            "(hdr payload mtu : Nat) (h1 : hdr ≤ 64) (h2 : payload ≤ mtu) (h3 : 64 + mtu ≤ 1500)",
            "hdr + payload ≤ 1500",
            "-- Network frame MTU safety",
            "Bounded header and payload fit inside 1500-byte frame limit.",
        ),
        (
            "sec03_epoch_monotone",
            "(e1 e2 delta : Nat) (h : e2 = e1 + delta)",
            "e1 ≤ e2",
            "-- Anti-rollback key epoch monotonicity",
            "Advancing key epoch by non-negative delta never rolls back.",
        ),
        (
            "sec04_retry_budget",
            "(k r_max : Nat) (h_k : k ≤ 2) (h_r : r_max ≤ 3)",
            "k * (1 + r_max) ≤ 8",
            "-- Bounded verifier query budget K * (1 + R) <= 8",
            "Bounded initial candidates K<=2 and repair rounds R<=3 cap total queries at 8.",
        ),
        (
            "sec05_window_disjoint",
            "(minsLeft : Nat) (h_safe : minsLeft ≥ 60)",
            "¬ (minsLeft ≤ 5)",
            "-- T-60 start gate vs T-5 pause window disjointness",
            "If >=60 minutes remain before reset, the T-5 pause condition is false.",
        ),
        (
            "sec06_quarantine_split",
            "(total clean : Nat) (h : clean ≤ total)",
            "clean + (total - clean) = total",
            "-- Conservation of audited proof items",
            "Clean items plus quarantined items equals total items.",
        ),
        (
            "sec07_quorum_majority",
            "(v1 v2 n : Nat) (h1 : 2 * v1 > n) (h2 : 2 * v2 > n)",
            "v1 + v2 > n",
            "-- Two strict majorities must overlap (Byzantine quorum intersection)",
            "Sum of two strict majorities exceeds total validator count n.",
        ),
        (
            "sec08_token_debit_safe",
            "(bal cost fee : Nat) (h : cost + fee ≤ bal)",
            "bal - cost - fee + cost + fee = bal",
            "-- Exact token accounting without underflow",
            "Debiting cost and fee when covered by balance preserves exact conservation.",
        ),
        (
            "sec09_sandbox_mem_cap",
            "(weights kv overhead : Nat) (hw : weights ≤ 6) (hkv : kv ≤ 8) (hov : overhead ≤ 1)",
            "weights + kv + overhead ≤ 15",
            "-- Colab T4 15GB VRAM budget invariant",
            "4-bit weights (<=6GB) + KV cache (<=8GB) + runtime (<=1GB) fits inside 15GB T4 VRAM.",
        ),
        (
            "sec10_ratelimit_bucket",
            "(tokens burst add : Nat) (h : tokens ≤ burst)",
            "Nat.min (tokens + add) burst ≤ burst",
            "-- Token bucket rate limiter upper bound",
            "Refilled token bucket clamped with Nat.min never exceeds burst capacity.",
        ),
    ]
    for tid, bnd, concl, pre, nl in s1_defs:
        tasks.append(
            LeanProblemSpec(
                task_id=tid,
                benchmark="security_core",
                theorem_name=tid,
                binders=bnd,
                conclusion=concl,
                preamble=pre,
                nl_spec=nl,
                category="tier_s1_bounds",
            )
        )

    # Tier S2 (11..20): Custom Security Policy Functions & State Transitions
    # Note: Plain `omega` or `rfl` without unfolding custom definitions will fail on several of these,
    # directly testing Error-Driven Repair (E3/E4) + definition unfolding / case splitting!
    s2_defs = [
        (
            "sec11_bell_lapadula_read",
            "(subj obj : Nat) (h : allowSimpleSecurity subj obj = true)",
            "obj ≤ subj",
            "def allowSimpleSecurity (subj obj : Nat) : Bool := decide (obj ≤ subj)",
            "Bell-LaPadula no-read-up: allowSimpleSecurity implies object classification <= subject clearance.",
        ),
        (
            "sec12_biba_no_write_down",
            "(subj obj : Nat) (h : allowBibaWrite subj obj = true)",
            "obj ≤ subj",
            "def allowBibaWrite (subj obj : Nat) : Bool := decide (obj ≤ subj)",
            "Biba integrity no-write-down: high-integrity subject only writes where integrity level <= subject.",
        ),
        (
            "sec13_camel_untrusted_sink_block",
            "(isUntrusted : Bool) (hasHitl : Bool) (h_u : isUntrusted = true) (h_ok : checkSinkGate isUntrusted hasHitl = true)",
            "hasHitl = true",
            "def checkSinkGate (isUntrusted hasHitl : Bool) : Bool :=\n"
            "  if isUntrusted then hasHitl else true",
            "CaMeL sink policy: untrusted data flow reaching privileged sink requires explicit HITL approval.",
        ),
        (
            "sec14_dual_control_approval",
            "(opA opB : Bool) (h : requireDualAuth opA opB = true)",
            "opA = true ∧ opB = true",
            "def requireDualAuth (a b : Bool) : Bool := a && b",
            "Dual-control release gate requires both operator A and operator B approvals.",
        ),
        (
            "sec15_taint_lattice_idempotent",
            "(t : Bool)",
            "joinTaint t t = t",
            "def joinTaint (a b : Bool) : Bool := a || b",
            "Joining a security taint label with itself is idempotent.",
        ),
        (
            "sec16_taint_lattice_comm",
            "(a b : Bool)",
            "joinTaint a b = joinTaint b a",
            "def joinTaint (a b : Bool) : Bool := a || b",
            "Security taint join operator is commutative.",
        ),
        (
            "sec17_taint_lattice_assoc",
            "(a b c : Bool)",
            "joinTaint (joinTaint a b) c = joinTaint a (joinTaint b c)",
            "def joinTaint (a b : Bool) : Bool := a || b",
            "Security taint join operator is associative.",
        ),
        (
            "sec18_privilege_drop_irreversible",
            "(cur req : Nat)",
            "dropPrivilege cur req ≤ cur",
            "def dropPrivilege (cur req : Nat) : Nat := if req ≤ cur then req else cur",
            "Privilege drop transition is monotonically non-increasing.",
        ),
        (
            "sec19_privilege_drop_idempotent",
            "(cur req : Nat)",
            "dropPrivilege (dropPrivilege cur req) req = dropPrivilege cur req",
            "def dropPrivilege (cur req : Nat) : Nat := if req ≤ cur then req else cur",
            "Dropping privilege to the same target capability twice is idempotent.",
        ),
        (
            "sec20_five_tier_conjunction",
            "(g1 g2 g3 g4 g5 : Bool) (h : passAllFive g1 g2 g3 g4 g5 = true)",
            "g1 = true ∧ g3 = true ∧ g5 = true",
            "def passAllFive (g1 g2 g3 g4 g5 : Bool) : Bool := g1 && g2 && g3 && g4 && g5",
            "Passing the unified 5-tier gate implies Tier 1, Tier 3, and Tier 5 each evaluated to true.",
        ),
    ]
    for tid, bnd, concl, pre, nl in s2_defs:
        tasks.append(
            LeanProblemSpec(
                task_id=tid,
                benchmark="security_core",
                theorem_name=tid,
                binders=bnd,
                conclusion=concl,
                preamble=pre,
                nl_spec=nl,
                category="tier_s2_policy",
            )
        )

    # Tier S3 (21..30): Recursive Functions, Audit Logs & Inductive Invariants
    # Auto-solver tactics (`rfl`, `omega`, plain `simp`) FAIL without `induction` + custom simp/ih!
    s3_defs = [
        (
            "sec21_audit_log_append_count",
            "(log1 log2 : List Bool)",
            "countAlerts (log1 ++ log2) = countAlerts log1 + countAlerts log2",
            "def countAlerts : List Bool → Nat\n"
            "  | [] => 0\n"
            "  | true :: xs => 1 + countAlerts xs\n"
            "  | false :: xs => countAlerts xs",
            "Alert count over concatenated audit logs equals the sum of alert counts.",
        ),
        (
            "sec22_audit_alerts_le_length",
            "(log : List Bool)",
            "countAlerts log ≤ log.length",
            "def countAlerts : List Bool → Nat\n"
            "  | [] => 0\n"
            "  | true :: xs => 1 + countAlerts xs\n"
            "  | false :: xs => countAlerts xs",
            "Number of security alerts in an audit log never exceeds total log entries.",
        ),
        (
            "sec23_sanitize_removes_untrusted",
            "(items : List Nat)",
            "allBounded100 (clampAll100 items) = true",
            "def clampAll100 : List Nat → List Nat\n"
            "  | [] => []\n"
            "  | x :: xs => (if x ≤ 100 then x else 100) :: clampAll100 xs\n\n"
            "def allBounded100 : List Nat → Bool\n"
            "  | [] => true\n"
            "  | x :: xs => decide (x ≤ 100) && allBounded100 xs",
            "Sanitizing every input via clampAll100 guarantees allBounded100 holds on the output list.",
        ),
        (
            "sec24_clamp_preserves_length",
            "(items : List Nat)",
            "(clampAll100 items).length = items.length",
            "def clampAll100 : List Nat → List Nat\n"
            "  | [] => []\n"
            "  | x :: xs => (if x ≤ 100 then x else 100) :: clampAll100 xs",
            "Input clamping preserves exact batch length.",
        ),
        (
            "sec25_taint_fold_monotone",
            "(tags : List Bool)",
            "anyTainted (true :: tags) = true",
            "def anyTainted : List Bool → Bool\n"
            "  | [] => false\n"
            "  | t :: ts => t || anyTainted ts",
            "Prepending an untrusted item taints the aggregate batch.",
        ),
        (
            "sec26_taint_fold_append",
            "(xs ys : List Bool)",
            "anyTainted (xs ++ ys) = (anyTainted xs || anyTainted ys)",
            "def anyTainted : List Bool → Bool\n"
            "  | [] => false\n"
            "  | t :: ts => t || anyTainted ts",
            "Aggregate taint over concatenated batches distributes over boolean OR.",
        ),
        (
            "sec27_zeroize_buffer_all_zero",
            "(n : Nat)",
            "sumSecrets (zeroizeBuf n) = 0",
            "def zeroizeBuf : Nat → List Nat\n"
            "  | 0 => []\n"
            "  | k + 1 => 0 :: zeroizeBuf k\n\n"
            "def sumSecrets : List Nat → Nat\n"
            "  | [] => 0\n"
            "  | x :: xs => x + sumSecrets xs",
            "Zeroizing a key buffer of length n yields zero residual secret sum.",
        ),
        (
            "sec28_zeroize_buffer_len",
            "(n : Nat)",
            "(zeroizeBuf n).length = n",
            "def zeroizeBuf : Nat → List Nat\n"
            "  | 0 => []\n"
            "  | k + 1 => 0 :: zeroizeBuf k",
            "Zeroized key buffer has exact length n.",
        ),
        (
            "sec29_filter_allowlist_subset_len",
            "(reqs : List Nat)",
            "(filterLowRisk reqs).length ≤ reqs.length",
            "def filterLowRisk : List Nat → List Nat\n"
            "  | [] => []\n"
            "  | r :: rs => if r ≤ 10 then r :: filterLowRisk rs else filterLowRisk rs",
            "Filtering requests by low-risk threshold never increases queue length.",
        ),
        (
            "sec30_step_counter_invariant",
            "(steps start : Nat)",
            "advanceEpoch start steps = start + steps",
            "def advanceEpoch (cur : Nat) : Nat → Nat\n"
            "  | 0 => cur\n"
            "  | k + 1 => (advanceEpoch cur k) + 1",
            "Advancing epoch counter by k steps equals cur + k.",
        ),
    ]
    for tid, bnd, concl, pre, nl in s3_defs:
        tasks.append(
            LeanProblemSpec(
                task_id=tid,
                benchmark="security_core",
                theorem_name=tid,
                binders=bnd,
                conclusion=concl,
                preamble=pre,
                nl_spec=nl,
                category="tier_s3_inductive",
            )
        )

    return tasks


def load_verina_from_hf(
    datasets_dir: Path, limit: int | None = None, seed: int = 42
) -> list[LeanProblemSpec]:
    """Download `sunblaze-ucb/verina` from HuggingFace into `/content/work/.../datasets/verina`."""
    if str(datasets_dir.resolve()).startswith("/content/drive"):
        raise RuntimeError("Datasets directory must reside on /content/work/, never /content/drive!")
    cache_jsonl = datasets_dir / "verina_parsed.jsonl"
    datasets_dir.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    if cache_jsonl.exists():
        for ln in cache_jsonl.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                rows.append(json.loads(ln))
    else:
        from datasets import load_dataset  # Lazy import on Colab

        ds = load_dataset(
            "sunblaze-ucb/verina",
            cache_dir=str(datasets_dir / "hf_cache"),
        )
        split_name = "train" if "train" in ds else list(ds.keys())[0]
        for idx, item in enumerate(ds[split_name]):
            rows.append(dict(item, _idx=idx))
        with cache_jsonl.open("w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")

    specs: list[LeanProblemSpec] = []
    for idx, r in enumerate(rows):
        tid = str(r.get("id") or r.get("task_id") or f"verina_{idx:03d}")
        desc = str(r.get("description") or r.get("nl_spec") or "")
        lean_src = str(r.get("lean_code") or r.get("code") or r.get("ground_truth") or "")
        spec_src = str(r.get("spec") or r.get("theorem") or "")

        combined = f"{lean_src}\n{spec_src}".strip()
        m = re.search(
            r"((?:theorem|lemma)\s+[A-Za-z0-9_'.]+\s*.*?:=)",
            combined,
            flags=re.DOTALL,
        )
        if not m:
            continue
        header = m.group(1)
        try:
            thm_name, binders, concl = split_theorem_header(header)
        except ValueError:
            continue
        preamble = combined[: m.start()].strip()
        imp_list = re.findall(r"^\s*import\s+([A-Za-z0-9_.]+)", preamble, flags=re.MULTILINE)
        preamble_no_imp = "\n".join(
            ln for ln in preamble.splitlines() if not re.match(r"^\s*import\s+", ln)
        ).strip()

        specs.append(
            LeanProblemSpec(
                task_id=re.sub(r"[^A-Za-z0-9_]", "_", tid),
                benchmark="verina",
                theorem_name=thm_name,
                binders=binders,
                conclusion=concl,
                preamble=preamble_no_imp,
                imports=imp_list,
                nl_spec=desc[:600],
                category="verina_program_proof",
            )
        )

    if limit is not None and len(specs) > limit:
        rng = random.Random(seed)
        specs = rng.sample(specs, limit)
    return specs


def load_minif2f_lean4(
    datasets_dir: Path, limit: int | None = 60, seed: int = 42
) -> list[LeanProblemSpec]:
    """Clone `yangky11/miniF2F-lean4` shallowly into `/content/work/` and parse test theorems."""
    if str(datasets_dir.resolve()).startswith("/content/drive"):
        raise RuntimeError("Datasets directory must reside on /content/work/, never /content/drive!")
    repo_dir = datasets_dir / "miniF2F-lean4"
    datasets_dir.mkdir(parents=True, exist_ok=True)

    if not repo_dir.exists():
        subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "https://github.com/yangky11/miniF2F-lean4.git",
                str(repo_dir),
            ],
            check=True,
            timeout=180,
        )

    lean_files = sorted(repo_dir.rglob("*.lean"))
    specs: list[LeanProblemSpec] = []
    for lf in lean_files:
        if "Test" not in lf.name and "test" not in str(lf).lower():
            continue
        txt = lf.read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(
            r"(theorem\s+[A-Za-z0-9_']+\s*[^:]*?:.*?:=\s*by\s+sorry)",
            txt,
            flags=re.DOTALL,
        ):
            block = m.group(1)
            hdr = block.split(":=", 1)[0] + ":="
            try:
                tname, bnd, concl = split_theorem_header(hdr)
            except ValueError:
                continue
            specs.append(
                LeanProblemSpec(
                    task_id=f"minif2f_{tname}",
                    benchmark="minif2f_test",
                    theorem_name=tname,
                    binders=bnd,
                    conclusion=concl,
                    preamble="",
                    imports=["Mathlib"],
                    category="olympiad_math",
                )
            )

    if limit is not None and len(specs) > limit:
        rng = random.Random(seed)
        specs = rng.sample(specs, limit)
    return specs


def load_benchmark_suite(
    suite_name: str, work_root: Path, limit: int | None = None, seed: int = 42
) -> list[LeanProblemSpec]:
    datasets_dir = work_root / "datasets"
    if suite_name == "micro5":
        return build_micro_sample_n5()
    if suite_name == "security_core":
        items = build_security_core_30()
        return items[:limit] if limit else items
    if suite_name == "verina":
        return load_verina_from_hf(datasets_dir, limit=limit, seed=seed)
    if suite_name == "minif2f":
        return load_minif2f_lean4(datasets_dir, limit=limit, seed=seed)
    raise ValueError(
        f"Unknown suite {suite_name!r}. Choose from: micro5, security_core, verina, minif2f"
    )
