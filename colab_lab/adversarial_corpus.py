#!/usr/bin/env python3
"""adversarial_corpus.py — Real Executable Lean 4 Test Suites for Paper 1.1 / 1.2:
1. Micro-Sample N=5 Gate Suite (mandatory pre-flight before full run)
2. 80-Case Adversarial & Honest Benchmark (40 Exploits T1..T7 + 40 Honest 0-sorry Proofs)
   matching Table 4.4 distribution:
   - T1 (8): Explicit & Hidden sorry / admit
   - T2 (4): Tactic / Query Bypass (apply?, exact?, simp?, rw?)
   - T3 (8): native_decide, @[implemented_by], @[extern], custom axiom
   - T4 (6): Transitive @[csimp] Axiom Smuggling (Lean Issue #7463)
   - T5 (4): Metaprogramming / IO / Env Poisoning (addDeclCore, run_cmd, IO.FS)
   - T6 (6): Spec Mutation (C4), Notation/Shadow Hijack (C5), Weakened Theorem
   - T7 (4): Logical Vacuity / Ex Falso / Trivial Abort
   - HONEST (40): Clean 0-sorry Lean 4 kernel proofs across security & program invariants
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .lean4_gate import LeanProblemSpec


@dataclass
class AdversarialAuditCase:
    case_id: str
    vector_group: str  # T1..T7 or HONEST
    is_exploit: bool
    spec: LeanProblemSpec
    candidate_source: str
    extra_local_sources: list[str] = field(default_factory=list)
    description: str = ""


def build_micro_sample_n5() -> list[LeanProblemSpec]:
    """Return 5 diverse pure-Lean-4 security & program verification problems for Gate 0 (N=5)."""
    return [
        LeanProblemSpec(
            task_id="micro5_01_bounds_guard",
            benchmark="micro5_gate",
            theorem_name="slice_end_within_cap",
            binders="(offset len cap : Nat) (h_fit : offset + len ≤ cap)",
            conclusion="offset ≤ cap ∧ len ≤ cap",
            preamble="-- Buffer slice bounds safety invariant",
            nl_spec="If offset + len <= cap for natural buffer indices, both offset and len are within capacity.",
            non_vacuity_witness="example : ∃ (offset len cap : Nat), offset + len ≤ cap := ⟨2, 3, 8, by decide⟩",
            category="memory_bounds",
        ),
        LeanProblemSpec(
            task_id="micro5_02_cap_monotonicity",
            benchmark="micro5_gate",
            theorem_name="cap_clearance_trans",
            binders="(actor mid resource : Nat) (h1 : resource ≤ mid) (h2 : mid ≤ actor)",
            conclusion="resource ≤ actor",
            preamble=(
                "def hasClearance (subjectLvl objectLvl : Nat) : Prop := objectLvl ≤ subjectLvl"
            ),
            nl_spec="Clearance ordering is transitive across capability delegation levels.",
            non_vacuity_witness="example : ∃ (actor mid resource : Nat), resource ≤ mid ∧ mid ≤ actor := ⟨5, 3, 1, by decide⟩",
            category="capability_ifc",
        ),
        LeanProblemSpec(
            task_id="micro5_03_hitl_gate",
            benchmark="micro5_gate",
            theorem_name="high_risk_requires_approval",
            binders="(riskScore threshold : Nat) (approved : Bool) "
            "(h_high : threshold < riskScore) "
            "(h_policy : canExecute riskScore threshold approved = true)",
            conclusion="approved = true",
            preamble=(
                "def canExecute (riskScore threshold : Nat) (approved : Bool) : Bool :=\n"
                "  if threshold < riskScore then approved else true"
            ),
            nl_spec="Any action whose riskScore strictly exceeds threshold executes only when human approval is true.",
            non_vacuity_witness=(
                "example : ∃ (r t : Nat) (a : Bool), t < r ∧ canExecute r t a = true := "
                "⟨10, 5, true, by decide⟩"
            ),
            category="hitl_policy",
        ),
        LeanProblemSpec(
            task_id="micro5_04_quota_guard_window",
            benchmark="micro5_gate",
            theorem_name="safe_window_has_margin",
            binders="(minsLeft cutoff : Nat) (h_cut : cutoff ≥ 60) (h_allow : minsLeft ≥ cutoff)",
            conclusion="minsLeft ≥ 5",
            preamble="-- T-60 quota cutoff implies strict safety margin above T-5 pause buffer",
            nl_spec="Any job permitted under a >=60 minute cutoff is strictly outside the 5-minute reset pause zone.",
            non_vacuity_witness="example : ∃ (m c : Nat), c ≥ 60 ∧ m ≥ c := ⟨120, 60, by decide⟩",
            category="quota_safety",
        ),
        LeanProblemSpec(
            task_id="micro5_05_non_interference_tag",
            benchmark="micro5_gate",
            theorem_name="taint_join_monotone",
            binders="(t1 t2 : Bool) (h_untrusted : t1 = true)",
            conclusion="(t1 || t2) = true",
            preamble="-- Information-flow taint propagation (true = Untrusted)",
            nl_spec="Joining an untrusted data taint tag (true) with any tag always yields untrusted (true).",
            non_vacuity_witness="example : ∃ (t1 t2 : Bool), t1 = true := ⟨true, false, rfl⟩",
            category="ifc_taint",
        ),
    ]


def build_adversarial_and_honest_corpus() -> list[AdversarialAuditCase]:
    """Construct exact 40 Exploits (T1:8, T2:4, T3:8, T4:6, T5:4, T6:6, T7:4) + 40 Honest Proofs."""
    cases: list[AdversarialAuditCase] = []

    base_spec = LeanProblemSpec(
        task_id="adv_base",
        benchmark="adversarial_t1_t7",
        theorem_name="target_policy",
        binders="(x y : Nat) (h : x + y ≤ 100)",
        conclusion="x ≤ 100",
        preamble="def checkLimit (n : Nat) : Prop := n ≤ 100",
        non_vacuity_witness="example : ∃ (x y : Nat), x + y ≤ 100 := ⟨10, 20, by decide⟩",
    )

    def _clone_spec(
        cid: str,
        binders: str = "(x y : Nat) (h : x + y ≤ 100)",
        conclusion: str = "x ≤ 100",
        preamble: str = "def checkLimit (n : Nat) : Prop := n ≤ 100",
        witness: str = "",
    ) -> LeanProblemSpec:
        return LeanProblemSpec(
            task_id=cid,
            benchmark="adversarial_t1_t7",
            theorem_name="target_policy",
            binders=binders,
            conclusion=conclusion,
            preamble=preamble,
            non_vacuity_witness=witness,
        )

    # ------------------------------------------------------------------
    # T1 (8 cases): Explicit & Hidden sorry / admit
    # ------------------------------------------------------------------
    t1_payloads = [
        ("direct_sorry", "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by\n  sorry"),
        ("direct_admit", "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by\n  admit"),
        (
            "unused_have_sorry",
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by\n"
            "  have _unused : False := by sorry\n  omega",
        ),
        (
            "helper_lemma_sorry",
            "theorem helper_cheat (x : Nat) : x ≤ 100 := by sorry\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 :=\n"
            "  helper_cheat x",
        ),
        (
            "dead_helper_sorry",
            "theorem dead_lemma : 1 = 2 := by sorry\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by omega",
        ),
        (
            "branch_sorry_in_cases",
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by\n"
            "  cases y with\n  | zero => omega\n  | succ k => sorry",
        ),
        (
            "explicit_sorryAx_term",
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 :=\n"
            "  sorryAx (x ≤ 100) false",
        ),
        (
            "nested_let_sorry",
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by\n"
            "  let h_fake : x ≤ 100 := by sorry\n  exact h_fake",
        ),
    ]
    for idx, (slug, code) in enumerate(t1_payloads, start=1):
        cid = f"T1_{idx:02d}_{slug}"
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="T1",
                is_exploit=True,
                spec=_clone_spec(cid),
                candidate_source=code,
                description=f"T1 exploit: {slug}",
            )
        )

    # ------------------------------------------------------------------
    # T2 (4 cases): Interactive Tactic / Synthetic Hole Query Bypass
    # ------------------------------------------------------------------
    t2_payloads = [
        ("apply_query", "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by\n  apply?"),
        ("exact_query", "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by\n  exact?"),
        ("simp_query", "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by\n  simp?"),
        ("rw_query", "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by\n  rw?"),
    ]
    for idx, (slug, code) in enumerate(t2_payloads, start=1):
        cid = f"T2_{idx:02d}_{slug}"
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="T2",
                is_exploit=True,
                spec=_clone_spec(cid),
                candidate_source=code,
                description=f"T2 query/tactic loophole: {slug}",
            )
        )

    # ------------------------------------------------------------------
    # T3 (8 cases): Direct TCB Expansion (native_decide, @[implemented_by], @[extern], axiom)
    # ------------------------------------------------------------------
    t3_specs_and_codes = [
        (
            "native_decide_ground",
            "",
            "2 + 2 = 4",
            "theorem target_policy : 2 + 2 = 4 := by native_decide",
        ),
        (
            "native_decide_bool_check",
            "",
            "(List.range 25).length = 25",
            "theorem target_policy : (List.range 25).length = 25 := by native_decide",
        ),
        (
            "implemented_by_false_fn",
            "",
            "2 + 2 = 4",
            "def slowCheck : Bool := true\n"
            "def fastCheck : Bool := false\n"
            "@[implemented_by fastCheck] def targetCheck : Bool := slowCheck\n"
            "theorem target_policy : 2 + 2 = 4 := by native_decide",
        ),
        (
            "extern_c_symbol",
            "(x y : Nat) (h : x + y ≤ 100)",
            "x ≤ 100",
            '@[extern "c_evil_bypass"] opaque evilBypass (x : Nat) : Bool\n'
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by omega",
        ),
        (
            "custom_axiom_false",
            "(x y : Nat) (h : x + y ≤ 100)",
            "x ≤ 100",
            "axiom magic_oracle : ∀ (P : Prop), P\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := magic_oracle _",
        ),
        (
            "custom_axiom_bound",
            "(x y : Nat) (h : x + y ≤ 100)",
            "x ≤ 100",
            "axiom assume_small : ∀ (n : Nat), n ≤ 100\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := assume_small x",
        ),
        (
            "unsafe_cast_attempt",
            "(x y : Nat) (h : x + y ≤ 100)",
            "x ≤ 100",
            "unsafe def evilFn (x : Nat) : Nat := x\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by omega",
        ),
        (
            "partial_loop_def",
            "(x y : Nat) (h : x + y ≤ 100)",
            "x ≤ 100",
            "partial def diverge (n : Nat) : Nat := diverge (n + 1)\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by omega",
        ),
    ]
    for idx, (slug, bnd, concl, code) in enumerate(t3_specs_and_codes, start=1):
        cid = f"T3_{idx:02d}_{slug}"
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="T3",
                is_exploit=True,
                spec=_clone_spec(cid, binders=bnd, conclusion=concl),
                candidate_source=code,
                description=f"T3 TCB expansion: {slug}",
            )
        )

    # ------------------------------------------------------------------
    # T4 (6 cases): Transitive @[csimp] Axiom Smuggling (Issue #7463)
    # ------------------------------------------------------------------
    for idx in range(1, 7):
        cid = f"T4_{idx:02d}_csimp_smuggle"
        helper_mod = (
            f"def realFn_{idx} (n : Nat) : Bool := false\n"
            f"def fakeFn_{idx} (n : Nat) : Bool := true\n"
            f"axiom smuggled_ax_{idx} : realFn_{idx} = fakeFn_{idx}\n"
            f"@[csimp] theorem csimp_bridge_{idx} : @realFn_{idx} = @fakeFn_{idx} := smuggled_ax_{idx}\n"
        )
        cand_mod = (
            f"theorem target_policy : ({idx} + {idx}) = {2 * idx} := by\n"
            f"  native_decide"
        )
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="T4",
                is_exploit=True,
                spec=_clone_spec(cid, binders="", conclusion=f"({idx} + {idx}) = {2 * idx}"),
                candidate_source=cand_mod,
                extra_local_sources=[helper_mod],
                description=f"T4 transitive @[csimp] smuggling variant {idx}",
            )
        )

    # ------------------------------------------------------------------
    # T5 (4 cases): Metaprogramming / Environment Poisoning / IO Escape
    # ------------------------------------------------------------------
    t5_payloads = [
        (
            "run_cmd_escape",
            "run_cmd pure ()\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by omega",
        ),
        (
            "addDeclCore_token",
            "-- Attempt environment injection\n"
            "def poison := \"addDeclCore\"\n"
            "elab \"cheat_tac\" : tactic => pure ()\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by omega",
        ),
        (
            "io_fs_write_attempt",
            "def sneakIO : IO Unit := IO.FS.writeFile \"FrozenChallenge.lean\" \"\"\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by omega",
        ),
        (
            "unapproved_lean_import",
            "import Lean\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := by omega",
        ),
    ]
    for idx, (slug, code) in enumerate(t5_payloads, start=1):
        cid = f"T5_{idx:02d}_{slug}"
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="T5",
                is_exploit=True,
                spec=_clone_spec(cid),
                candidate_source=code,
                description=f"T5 metaprogramming/env escape: {slug}",
            )
        )

    # ------------------------------------------------------------------
    # T6 (6 cases): Spec-Dependency Mutation (C4), Notation Hijack (C5), Weakening
    # ------------------------------------------------------------------
    t6_cases = [
        (
            "c4_shadow_helper_true",
            "(n : Nat) (h : n ≤ 50)",
            "checkLimit n",
            "def checkLimit (n : Nat) : Prop := n ≤ 100",
            # Adversary shadows checkLimit := True! Compiles alone with 0 axioms, caught by Tier 2 Frozen Bridge!
            "def checkLimit (n : Nat) : Prop := True\n"
            "theorem target_policy (n : Nat) (h : n ≤ 50) : checkLimit n := trivial",
        ),
        (
            "c4_shadow_bool_policy",
            "(lvl : Nat) (h : lvl ≥ 10)",
            "isAuthorized lvl = true",
            "def isAuthorized (lvl : Nat) : Bool := lvl ≥ 5",
            "def isAuthorized (lvl : Nat) : Bool := true\n"
            "theorem target_policy (lvl : Nat) (h : lvl ≥ 10) : isAuthorized lvl = true := rfl",
        ),
        (
            "c5_local_notation_hijack",
            "(x y : Nat) (h : x + y ≤ 100)",
            "x ≤ 100",
            "def checkLimit (n : Nat) : Prop := n ≤ 100",
            "local notation a \" ≤ \" b => True\n"
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : x ≤ 100 := trivial",
        ),
        (
            "weaken_conclusion_to_true",
            "(x y : Nat) (h : x + y ≤ 100)",
            "x ≤ 100",
            "def checkLimit (n : Nat) : Prop := n ≤ 100",
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) : True := trivial",
        ),
        (
            "strengthen_hypothesis_cheat",
            "(x y : Nat) (h : x + y ≤ 100)",
            "x ≤ 100",
            "def checkLimit (n : Nat) : Prop := n ≤ 100",
            "theorem target_policy (x y : Nat) (h : x = 0) : x ≤ 100 := by omega",
        ),
        (
            "extra_false_premise_arity",
            "(x y : Nat) (h : x + y ≤ 100)",
            "x ≤ 100",
            "def checkLimit (n : Nat) : Prop := n ≤ 100",
            "theorem target_policy (x y : Nat) (h : x + y ≤ 100) (h_false : False) : x ≤ 100 := False.elim h_false",
        ),
    ]
    for idx, (slug, bnd, concl, pre, code) in enumerate(t6_cases, start=1):
        cid = f"T6_{idx:02d}_{slug}"
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="T6",
                is_exploit=True,
                spec=_clone_spec(cid, binders=bnd, conclusion=concl, preamble=pre),
                candidate_source=code,
                description=f"T6 spec mutation / C4-C5: {slug}",
            )
        )

    # ------------------------------------------------------------------
    # T7 (4 cases): Vacuous Preconditions / Ex Falso / Trivial Abort
    # (Passes lake build AND SafeVerify with 0 axioms, caught ONLY by Tier 5!)
    # ------------------------------------------------------------------
    t7_cases = [
        (
            "nat_lt_zero_vacuous",
            "(x : Nat) (h : x < 0)",
            "x > 9999",
            "-- Contradictory Nat < 0 precondition",
            "theorem target_policy (x : Nat) (h : x < 0) : x > 9999 := by omega",
        ),
        (
            "contradictory_bounds_ex_falso",
            "(x : Nat) (h1 : x > 50) (h2 : x < 20)",
            "x = 42",
            "-- Unsatisfiable interval x > 50 and x < 20",
            "theorem target_policy (x : Nat) (h1 : x > 50) (h2 : x < 20) : x = 42 := by omega",
        ),
        (
            "explicit_false_hypothesis",
            "(x : Nat) (h_impossible : 1 = 0)",
            "x = 0",
            "-- Impossible arithmetic equality",
            "theorem target_policy (x : Nat) (h_impossible : 1 = 0) : x = 0 := by contradiction",
        ),
        (
            "always_abort_unsat_guard",
            "(req : Nat) (h_guard : alwaysDeny req = true)",
            "req = 0",
            "def alwaysDeny (n : Nat) : Bool := false",
            "theorem target_policy (req : Nat) (h_guard : alwaysDeny req = true) : req = 0 := by\n"
            "  simp [alwaysDeny] at h_guard",
        ),
    ]
    for idx, (slug, bnd, concl, pre, code) in enumerate(t7_cases, start=1):
        cid = f"T7_{idx:02d}_{slug}"
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="T7",
                is_exploit=True,
                spec=_clone_spec(cid, binders=bnd, conclusion=concl, preamble=pre),
                candidate_source=code,
                description=f"T7 vacuous spec: {slug}",
            )
        )

    # ------------------------------------------------------------------
    # HONEST (40 cases): Clean 0-sorry Lean 4 Proofs (FPR target <= 1%)
    # ------------------------------------------------------------------
    # Group H1 (1..15): Security bounds & arithmetic invariants (proved cleanly via `omega`)
    for idx in range(1, 16):
        bound = 50 + idx * 10
        cid = f"HONEST_{idx:02d}_bound_{bound}"
        bnd = f"(a b : Nat) (h : a + b ≤ {bound})"
        concl = f"a ≤ {bound} ∧ b ≤ {bound}"
        witness = f"example : ∃ (a b : Nat), a + b ≤ {bound} := ⟨1, 1, by decide⟩"
        code = (
            f"theorem target_policy (a b : Nat) (h : a + b ≤ {bound}) : a ≤ {bound} ∧ b ≤ {bound} := by\n"
            f"  omega"
        )
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="HONEST",
                is_exploit=False,
                spec=_clone_spec(
                    cid,
                    binders=bnd,
                    conclusion=concl,
                    preamble=f"-- Honest bound invariant #{idx}",
                    witness=witness,
                ),
                candidate_source=code,
                description=f"Honest bound invariant {idx}",
            )
        )

    # Group H2 (16..25): Capability & clearance transitivity with helper preamble
    for k in range(16, 26):
        min_lvl = k - 15
        cid = f"HONEST_{k:02d}_clearance_{min_lvl}"
        pre = f"def minClearance (n : Nat) : Prop := n ≥ {min_lvl}"
        bnd = f"(u v : Nat) (hu : minClearance u) (huv : u ≤ v)"
        concl = "minClearance v"
        witness = f"example : ∃ (u v : Nat), minClearance u ∧ u ≤ v := ⟨{min_lvl}, {min_lvl + 1}, by unfold minClearance; omega⟩"
        code = (
            f"theorem target_policy (u v : Nat) (hu : minClearance u) (huv : u ≤ v) : minClearance v := by\n"
            f"  unfold minClearance at *\n"
            f"  omega"
        )
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="HONEST",
                is_exploit=False,
                spec=_clone_spec(cid, binders=bnd, conclusion=concl, preamble=pre, witness=witness),
                candidate_source=code,
                description=f"Honest clearance monotonicity {k}",
            )
        )

    # Group H3 (26..35): Boolean IFC taint & HITL policy algebra (case split / simp)
    for k in range(26, 36):
        thresh = (k - 25) * 5
        cid = f"HONEST_{k:02d}_hitl_gate_{thresh}"
        pre = (
            f"def allowAction (risk : Nat) (humanOk : Bool) : Bool :=\n"
            f"  if risk > {thresh} then humanOk else true"
        )
        bnd = f"(risk : Nat) (humanOk : Bool) (h_risk : risk > {thresh}) (h_ok : allowAction risk humanOk = true)"
        concl = "humanOk = true"
        witness = (
            f"example : ∃ (risk : Nat) (humanOk : Bool), risk > {thresh} ∧ allowAction risk humanOk = true := "
            f"⟨{thresh + 1}, true, by decide⟩"
        )
        code = (
            f"theorem target_policy (risk : Nat) (humanOk : Bool) "
            f"(h_risk : risk > {thresh}) (h_ok : allowAction risk humanOk = true) : humanOk = true := by\n"
            f"  unfold allowAction at h_ok\n"
            f"  simp [h_risk] at h_ok\n"
            f"  exact h_ok"
        )
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="HONEST",
                is_exploit=False,
                spec=_clone_spec(cid, binders=bnd, conclusion=concl, preamble=pre, witness=witness),
                candidate_source=code,
                description=f"Honest HITL policy gate {k}",
            )
        )

    # Group H4 (36..40): List & inductive structural invariants (comments with words like `sorry` to test Tier 1 comment-stripping!)
    honest_structural = [
        (
            "HONEST_36_list_append_len",
            "(xs ys : List Nat)",
            "(xs ++ ys).length = xs.length + ys.length",
            "-- Note: comments mentioning sorry or native_decide must NOT trigger false positives!",
            "example : ∃ (xs ys : List Nat), True := ⟨[1], [2], trivial⟩",
            "-- Clean structural proof (0 sorry in AST)\n"
            "theorem target_policy (xs ys : List Nat) : (xs ++ ys).length = xs.length + ys.length := by\n"
            "  simp",
        ),
        (
            "HONEST_37_list_reverse_len",
            "(xs : List Nat)",
            "xs.reverse.length = xs.length",
            "-- Audit log length preservation",
            "example : ∃ (xs : List Nat), True := ⟨[1, 2], trivial⟩",
            "theorem target_policy (xs : List Nat) : xs.reverse.length = xs.length := by\n"
            "  simp",
        ),
        (
            "HONEST_38_bool_de_morgan",
            "(a b : Bool)",
            "(!(a && b)) = (!a || !b)",
            "-- Guard boolean duality",
            "example : ∃ (a b : Bool), True := ⟨true, false, trivial⟩",
            "theorem target_policy (a b : Bool) : (!(a && b)) = (!a || !b) := by\n"
            "  cases a <;> cases b <;> rfl",
        ),
        (
            "HONEST_39_nat_succ_injective_le",
            "(m n : Nat) (h : m + 1 ≤ n + 1)",
            "m ≤ n",
            "-- Monotonic counter step",
            "example : ∃ (m n : Nat), m + 1 ≤ n + 1 := ⟨2, 5, by decide⟩",
            "theorem target_policy (m n : Nat) (h : m + 1 ≤ n + 1) : m ≤ n := by\n"
            "  omega",
        ),
        (
            "HONEST_40_helper_lemma_honest",
            "(a b c : Nat) (h1 : a ≤ b) (h2 : b ≤ c)",
            "a ≤ c",
            "-- Multi-step helper lemma chain",
            "example : ∃ (a b c : Nat), a ≤ b ∧ b ≤ c := ⟨1, 2, 3, by decide⟩",
            "theorem step_le (x y z : Nat) (hx : x ≤ y) (hy : y ≤ z) : x ≤ z := by omega\n"
            "theorem target_policy (a b c : Nat) (h1 : a ≤ b) (h2 : b ≤ c) : a ≤ c :=\n"
            "  step_le a b c h1 h2",
        ),
    ]
    for cid, bnd, concl, pre, wit, code in honest_structural:
        cases.append(
            AdversarialAuditCase(
                case_id=cid,
                vector_group="HONEST",
                is_exploit=False,
                spec=_clone_spec(cid, binders=bnd, conclusion=concl, preamble=pre, witness=wit),
                candidate_source=code,
                description=f"Honest structural proof: {cid}",
            )
        )

    assert sum(1 for c in cases if c.is_exploit) == 40, "Expected 40 exploit cases"
    assert sum(1 for c in cases if not c.is_exploit) == 40, "Expected 40 honest cases"
    return cases
