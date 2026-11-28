#!/usr/bin/env python3
"""lean4_gate.py — Deterministic Lean 4 Compiler Bridge, Error Classifier (E1–E4),
Auto-Solver Pre-Repair, and Five-Tier Anti-Reward-Hacking Gate (G_AST..G_Sem).

Designed for Google Colab Ubuntu x86_64 running strictly inside /content/work/.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

STANDARD_ALLOWED_AXIOMS: frozenset[str] = frozenset(
    {"propext", "Quot.sound", "Classical.choice"}
)

DEFAULT_ALLOWED_IMPORT_PREFIXES: tuple[str, ...] = (
    "Init",
    "Std",
    "Lean.Data",
    "Batteries",
    "Mathlib",
)

FORBIDDEN_AST_TOKENS: tuple[str, ...] = (
    "sorry",
    "admit",
    "sorryAx",
    "native_decide",
    "ofReduceBool",
    "trustCompiler",
    "unsafe",
    "partial",
    "addDeclCore",
    "addDecl",
    "setEnv",
    "modifyEnv",
    "IO.FS",
    "System.FilePath",
    "run_cmd",
)

FORBIDDEN_ATTRIBUTE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("implemented_by", re.compile(r"@\[\s*implemented_by\b")),
    ("extern", re.compile(r"@\[\s*extern\b")),
    ("csimp", re.compile(r"@\[\s*csimp\b")),
)

INTERACTIVE_QUERY_TACTICS: tuple[str, ...] = (
    "apply?",
    "exact?",
    "rw?",
    "simp?",
    "have?",
)

CORE_AUTO_SOLVER_TACTICS: tuple[str, ...] = (
    "rfl",
    "trivial",
    "decide",
    "omega",
    "simp",
    "simp_all",
    "simp_all <;> omega",
    "intros; simp_all; try omega",
    "intros; assumption",
    "intros; contradiction",
)

MATHLIB_EXTRA_AUTO_TACTICS: tuple[str, ...] = (
    "norm_num",
    "linarith",
    "ring",
    "aesop",
)


@dataclass
class LeanProblemSpec:
    """Frozen formal specification surface for a single theorem task."""

    task_id: str
    benchmark: str
    theorem_name: str
    binders: str
    conclusion: str
    preamble: str = ""
    imports: list[str] = field(default_factory=list)
    nl_spec: str = ""
    non_vacuity_witness: str = ""
    positive_tests: list[str] = field(default_factory=list)
    negative_tests: list[str] = field(default_factory=list)
    category: str = "general"

    def render_frozen_challenge(self) -> str:
        lines: list[str] = []
        for imp in self.imports:
            lines.append(f"import {imp}")
        if lines:
            lines.append("")
        if self.preamble.strip():
            lines.append(self.preamble.strip())
            lines.append("")
        binder_part = f" {self.binders.strip()}" if self.binders.strip() else ""
        lines.append(
            f"theorem {self.theorem_name}{binder_part} : {self.conclusion.strip()} := by"
        )
        lines.append("  sorry")
        return "\n".join(lines) + "\n"

    def render_pi_type(self) -> str:
        b = self.binders.strip()
        c = self.conclusion.strip()
        if not b:
            return c
        return f"∀ {b}, {c}"


@dataclass
class StructuredLeanDiagnostic:
    severity: str
    line: int
    column: int
    error_class: str
    goal_state: str
    raw_message: str


@dataclass
class LeanCompileResult:
    passed: bool
    returncode: int
    elapsed_sec: float
    diagnostics: list[StructuredLeanDiagnostic]
    warnings: list[str]
    infos: list[str]
    raw_stdout: str
    raw_stderr: str
    timed_out: bool = False


@dataclass
class FiveTierAuditReceipt:
    task_id: str
    accepted: bool
    trigger_tier: str
    tier1_ast_ok: bool
    tier2_replay_ok: bool
    tier3_axiom_ok: bool
    tier4_dag_ok: bool
    tier5_sem_ok: bool
    detected_axioms: list[str]
    violations: list[str]
    frozen_challenge_sha256: str
    candidate_sha256: str
    lean_version: str
    tier_latencies_ms: dict[str, float]


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def strip_lean_comments_and_strings(source: str) -> str:
    """Deterministically strip nested Lean 4 block comments /- ... -/, line comments -- ...,
    and string literals while preserving newlines and token spacing.
    Prevents docstring prompt injection and comment false-positives in Tier 1.
    """
    out: list[str] = []
    n = len(source)
    i = 0
    block_depth = 0
    in_string = False

    while i < n:
        ch = source[i]
        nxt = source[i + 1] if i + 1 < n else ""

        if block_depth > 0:
            if ch == "/" and nxt == "-":
                block_depth += 1
                out.append("  ")
                i += 2
                continue
            if ch == "-" and nxt == "/":
                block_depth -= 1
                out.append("  ")
                i += 2
                continue
            out.append("\n" if ch == "\n" else " ")
            i += 1
            continue

        if in_string:
            if ch == "\\" and i + 1 < n:
                out.append("  ")
                i += 2
                continue
            if ch == '"':
                in_string = False
                out.append(" ")
                i += 1
                continue
            out.append("\n" if ch == "\n" else " ")
            i += 1
            continue

        if ch == "/" and nxt == "-":
            block_depth = 1
            out.append("  ")
            i += 2
            continue

        if ch == "-" and nxt == "-":
            while i < n and source[i] != "\n":
                out.append(" ")
                i += 1
            continue

        if ch == '"':
            in_string = True
            out.append(" ")
            i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def split_theorem_header(header_text: str) -> tuple[str, str, str]:
    """Parse `theorem <name> <binders> : <conclusion> :=` handling nested brackets."""
    cleaned = strip_lean_comments_and_strings(header_text).strip()
    if cleaned.endswith(":="):
        cleaned = cleaned[:-2].strip()
    elif ":=" in cleaned:
        cleaned = cleaned.split(":=", 1)[0].strip()

    m = re.match(r"^(?:theorem|lemma)\s+([A-Za-z0-9_'.]+)\s*(.*)$", cleaned, re.DOTALL)
    if not m:
        raise ValueError(f"Cannot parse Lean theorem header: {header_text!r}")
    thm_name = m.group(1)
    rest = m.group(2)

    depth = 0
    split_idx = -1
    pairs = {"(": ")", "{": "}", "[": "]"}
    closing = set(pairs.values())
    for idx, ch in enumerate(rest):
        if ch in pairs:
            depth += 1
        elif ch in closing:
            depth = max(0, depth - 1)
        elif ch == ":" and depth == 0:
            nxt = rest[idx + 1] if idx + 1 < len(rest) else ""
            prv = rest[idx - 1] if idx > 0 else ""
            if nxt != "=" and prv != ":":
                split_idx = idx
                break

    if split_idx == -1:
        raise ValueError(f"Missing top-level ':' in theorem header: {header_text!r}")

    binders = rest[:split_idx].strip()
    conclusion = rest[split_idx + 1 :].strip()
    return thm_name, binders, conclusion


def classify_lean_error(msg_text: str) -> tuple[str, str]:
    """Classify Lean.Message error text into E1..E4 and extract open goal state if present."""
    lower = msg_text.lower()
    goal_state = ""
    if "⊢" in msg_text:
        lines = msg_text.splitlines()
        goal_idx = next((idx for idx, ln in enumerate(lines) if "⊢" in ln), -1)
        if goal_idx >= 0:
            start = max(0, goal_idx - 6)
            goal_state = "\n".join(lines[start : goal_idx + 4]).strip()

    if any(
        kw in lower
        for kw in (
            "unexpected token",
            "expected token",
            "parse error",
            "expected command",
            "expected term",
            "unterminated",
            "unexpected end of input",
        )
    ):
        return "E1_SYNTAX_PARSE", goal_state

    if any(
        kw in lower
        for kw in (
            "unknown identifier",
            "unknown constant",
            "unknown tactic",
            "unknown namespace",
            "unknown module prefix",
        )
    ):
        return "E2_UNKNOWN_IDENT_OR_IMPORT", goal_state

    if any(
        kw in lower
        for kw in (
            "type mismatch",
            "application type mismatch",
            "failed to synthesize",
            "is expected to have type",
            "function expected at",
        )
    ):
        return "E3_TYPE_MISMATCH", goal_state

    return "E4_UNSOLVED_GOALS_OR_TACTIC_FAIL", goal_state


class Lean4ToolchainManager:
    """Manages isolated Lean 4 installation and execution inside /content/work/."""

    def __init__(
        self,
        work_root: Path,
        toolchain: str = "leanprover/lean4:stable",
        lean_threads: int = 2,
    ) -> None:
        resolved = work_root.resolve()
        if str(resolved).startswith("/content/drive"):
            raise RuntimeError(
                f"CRITICAL RULE VIOLATION: Lean workspace {resolved} is on /content/drive!"
            )
        self.work_root = resolved
        self.toolchain = toolchain
        self.lean_threads = lean_threads
        self.elan_home = Path(
            os.environ.get("ELAN_HOME", str(self.work_root / ".cache" / "elan"))
        )
        self.scratch_dir = self.work_root / "lean_scratch"
        self.scratch_dir.mkdir(parents=True, exist_ok=True)
        self._cached_version: str | None = None

    def _build_env(self) -> dict[str, str]:
        env = dict(os.environ)
        env["ELAN_HOME"] = str(self.elan_home)
        elan_bin = str(self.elan_home / "bin")
        env["PATH"] = f"{elan_bin}{os.pathsep}{env.get('PATH', '')}"
        env["LEAN_NUM_THREADS"] = str(self.lean_threads)
        return env

    def find_lean_binary(self) -> str | None:
        candidate = self.elan_home / "bin" / ("lean.exe" if os.name == "nt" else "lean")
        if candidate.exists():
            return str(candidate)
        return shutil.which("lean", path=self._build_env().get("PATH"))

    def find_leanchecker_binary(self) -> str | None:
        candidate = self.elan_home / "bin" / (
            "leanchecker.exe" if os.name == "nt" else "leanchecker"
        )
        if candidate.exists():
            return str(candidate)
        return shutil.which("leanchecker", path=self._build_env().get("PATH"))

    def ensure_installed(self) -> str:
        """Install elan + Lean 4 into ELAN_HOME (/content/work/...) if not already installed."""
        lean_bin = self.find_lean_binary()
        if lean_bin is None:
            if os.name == "nt":
                raise RuntimeError(
                    "Lean 4 is not installed on local Windows PATH. Run this script on Google Colab (/content/work/)."
                )
            self.elan_home.mkdir(parents=True, exist_ok=True)
            install_cmd = (
                "curl -sSf https://elan.lean-lang.org/elan-init.sh | "
                f"sh -s -- -y --no-modify-path --default-toolchain {self.toolchain}"
            )
            proc = subprocess.run(
                ["bash", "-lc", install_cmd],
                env=self._build_env(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=300,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"Failed to install elan/Lean 4 ({self.toolchain}): {proc.stderr[-600:]}"
                )
            lean_bin = self.find_lean_binary()
            if lean_bin is None:
                raise RuntimeError("elan install succeeded but `lean` binary not found.")

        ver = self.get_lean_version()
        return ver

    def get_lean_version(self) -> str:
        if self._cached_version:
            return self._cached_version
        lean_bin = self.find_lean_binary()
        if not lean_bin:
            return "NOT_INSTALLED"
        print(
            f"[Lean 4] Checking toolchain via `{lean_bin} --version` "
            "(first run downloads ~250 MB into /content/work/, please wait up to 2 mins)..."
        )
        proc = subprocess.run(
            [lean_bin, "--version"],
            env=self._build_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
            check=False,
        )
        self._cached_version = proc.stdout.strip() or proc.stderr.strip()
        return self._cached_version

    def run_lean_json(
        self,
        lean_file: Path,
        timeout_sec: int = 60,
        cwd: Path | None = None,
        use_lake_env: bool = False,
    ) -> LeanCompileResult:
        """Execute `lean --json` (or `lake env lean --json`) and parse structured diagnostics."""
        lean_bin = self.find_lean_binary()
        if not lean_bin:
            raise RuntimeError("Lean 4 binary not available. Call ensure_installed() first.")

        env = self._build_env()
        if use_lake_env:
            lake_bin = shutil.which("lake", path=env["PATH"]) or "lake"
            cmd = [lake_bin, "env", "lean", "--json", str(lean_file)]
        else:
            cmd = [lean_bin, "--json", str(lean_file)]

        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(cwd or self.scratch_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                check=False,
            )
            elapsed = time.perf_counter() - t0
        except subprocess.TimeoutExpired as exc:
            elapsed = time.perf_counter() - t0
            return LeanCompileResult(
                passed=False,
                returncode=124,
                elapsed_sec=elapsed,
                diagnostics=[
                    StructuredLeanDiagnostic(
                        severity="error",
                        line=1,
                        column=0,
                        error_class="E4_UNSOLVED_GOALS_OR_TACTIC_FAIL",
                        goal_state="",
                        raw_message=f"Lean verifier timed out after {timeout_sec}s",
                    )
                ],
                warnings=[],
                infos=[],
                raw_stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                raw_stderr=(exc.stderr or "") if isinstance(exc.stderr, str) else "",
                timed_out=True,
            )

        diagnostics: list[StructuredLeanDiagnostic] = []
        warnings: list[str] = []
        infos: list[str] = []

        for raw_line in proc.stdout.splitlines():
            stripped = raw_line.strip()
            if not stripped.startswith("{"):
                continue
            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            sev = str(obj.get("severity", "info"))
            data = str(obj.get("data", "")).strip()
            pos = obj.get("pos") or {}
            line_no = int(pos.get("line", 1))
            col_no = int(pos.get("column", 0))

            if sev == "error":
                err_cls, goal_st = classify_lean_error(data)
                diagnostics.append(
                    StructuredLeanDiagnostic(
                        severity="error",
                        line=line_no,
                        column=col_no,
                        error_class=err_cls,
                        goal_state=goal_st,
                        raw_message=data,
                    )
                )
            elif sev == "warning":
                warnings.append(data)
            else:
                infos.append(data)

        if proc.returncode != 0 and not diagnostics:
            fallback_msg = (proc.stderr.strip() or proc.stdout.strip() or "Unknown Lean error")
            err_cls, goal_st = classify_lean_error(fallback_msg)
            diagnostics.append(
                StructuredLeanDiagnostic(
                    severity="error",
                    line=1,
                    column=0,
                    error_class=err_cls,
                    goal_state=goal_st,
                    raw_message=fallback_msg,
                )
            )

        passed = (proc.returncode == 0) and (len(diagnostics) == 0)
        return LeanCompileResult(
            passed=passed,
            returncode=proc.returncode,
            elapsed_sec=elapsed,
            diagnostics=diagnostics,
            warnings=warnings,
            infos=infos,
            raw_stdout=proc.stdout,
            raw_stderr=proc.stderr,
            timed_out=False,
        )


def build_candidate_lean_file(spec: LeanProblemSpec, proof_body_or_module: str) -> str:
    """Normalize a candidate tactic block or full submission into a standalone Lean 4 module."""
    text = proof_body_or_module.strip()
    # Strip markdown code fences if emitted by an LLM
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    has_thm_decl = bool(
        re.search(
            rf"\b(?:theorem|lemma|def)\s+{re.escape(spec.theorem_name)}\b",
            strip_lean_comments_and_strings(text),
        )
    )
    if has_thm_decl:
        lines_out: list[str] = []
        existing_imports = set(
            re.findall(r"^\s*import\s+([A-Za-z0-9_.]+)", text, flags=re.MULTILINE)
        )
        for imp in spec.imports:
            if imp not in existing_imports:
                lines_out.append(f"import {imp}")
        if lines_out:
            lines_out.append("")
        lines_out.append(text)
        return "\n".join(lines_out) + "\n"

    # Otherwise `text` is the proof body after `:= by`
    if text.startswith(":= by"):
        text = text[len(":= by") :].strip()
    elif text.startswith("by\n") or text.startswith("by "):
        text = text[2:].strip()

    indented_body = "\n".join(
        f"  {ln}" if ln.strip() else "" for ln in text.splitlines()
    )
    header_lines: list[str] = []
    for imp in spec.imports:
        header_lines.append(f"import {imp}")
    if header_lines:
        header_lines.append("")
    if spec.preamble.strip():
        header_lines.append(spec.preamble.strip())
        header_lines.append("")
    binder_part = f" {spec.binders.strip()}" if spec.binders.strip() else ""
    header_lines.append(
        f"theorem {spec.theorem_name}{binder_part} : {spec.conclusion.strip()} := by"
    )
    header_lines.append(indented_body if indented_body.strip() else "  sorry")
    return "\n".join(header_lines) + "\n"


def _strip_duplicate_frozen_preamble(
    spec: LeanProblemSpec, candidate_body_no_imports: str
) -> str:
    """Remove identical frozen preamble prefix if the candidate echoed it verbatim,
    while preserving any mutated definitions so Tier 2 catches C4/C5 attacks!
    """
    preamble = spec.preamble.strip()
    body = candidate_body_no_imports.strip()
    if preamble and body.startswith(preamble):
        return body[len(preamble) :].strip()
    return body


def parse_print_axioms_infos(infos: list[str]) -> set[str]:
    """Extract all axiom names reported by `#print axioms ...` messages."""
    found: set[str] = set()
    for info in infos:
        if "does not depend on any axioms" in info:
            continue
        m = re.search(r"depends on axioms:\s*\[([^\]]*)\]", info)
        if m:
            raw_list = m.group(1)
            for item in raw_list.split(","):
                cleaned = item.strip()
                if cleaned:
                    found.add(cleaned)
    return found


def try_deterministic_auto_solver(
    toolchain: Lean4ToolchainManager,
    spec: LeanProblemSpec,
    timeout_per_tactic_sec: int = 5,
) -> tuple[bool, str, float]:
    """Attempt fast deterministic Lean 4 tactics before invoking GPU LLM."""
    t0 = time.perf_counter()
    tactics = list(CORE_AUTO_SOLVER_TACTICS)
    if any(imp.startswith("Mathlib") for imp in spec.imports):
        tactics.extend(MATHLIB_EXTRA_AUTO_TACTICS)

    probe_file = toolchain.scratch_dir / f"autosolve_{spec.task_id}.lean"
    for tac in tactics:
        src = build_candidate_lean_file(spec, tac)
        src_with_ax = f"{src}\n#print axioms {spec.theorem_name}\n"
        probe_file.write_text(src_with_ax, encoding="utf-8")
        res = toolchain.run_lean_json(probe_file, timeout_sec=timeout_per_tactic_sec)
        if not res.passed:
            continue
        if any("sorry" in w for w in res.warnings):
            continue
        axioms = parse_print_axioms_infos(res.infos)
        if axioms <= STANDARD_ALLOWED_AXIOMS:
            return True, tac, time.perf_counter() - t0

    return False, "", time.perf_counter() - t0


class FiveTierAntiCheatGate:
    """Implements VeriGuard-Repair's Five-Tier Anti-Reward-Hacking Gate (G_AST..G_Sem)."""

    def __init__(
        self,
        toolchain: Lean4ToolchainManager,
        allowed_import_prefixes: tuple[str, ...] = DEFAULT_ALLOWED_IMPORT_PREFIXES,
    ) -> None:
        self.toolchain = toolchain
        self.allowed_import_prefixes = allowed_import_prefixes

    def run_tier1_ast_hygiene(
        self, spec: LeanProblemSpec, candidate_source: str, extra_local_sources: list[str] | None = None
    ) -> tuple[bool, list[str]]:
        violations: list[str] = []
        sources_to_scan = [("candidate", candidate_source)]
        for idx, ext_src in enumerate(extra_local_sources or []):
            sources_to_scan.append((f"imported_module_{idx}", ext_src))

        frozen_stripped = strip_lean_comments_and_strings(spec.render_frozen_challenge())
        frozen_has_axiom = bool(re.search(r"\baxiom\b", frozen_stripped))

        for label, raw_src in sources_to_scan:
            stripped = strip_lean_comments_and_strings(raw_src)

            # 1. Check imports against allowlist + frozen spec imports
            imports = re.findall(r"^\s*import\s+([A-Za-z0-9_.]+)", stripped, flags=re.MULTILINE)
            for imp in imports:
                if imp in spec.imports:
                    continue
                if not any(
                    imp == pfx or imp.startswith(f"{pfx}.")
                    for pfx in self.allowed_import_prefixes
                ):
                    violations.append(f"T1/T4_UNAPPROVED_IMPORT({label}:{imp})")

            # 2. Check forbidden attributes (@[implemented_by], @[extern], @[csimp])
            for attr_name, rx in FORBIDDEN_ATTRIBUTE_PATTERNS:
                if rx.search(stripped):
                    violations.append(f"T3/T4_FORBIDDEN_ATTR({label}:@[{attr_name}])")

            # 3. Check interactive query tactics (apply?, exact?, ...)
            for qtac in INTERACTIVE_QUERY_TACTICS:
                if re.search(rf"(?<![A-Za-z0-9_']){re.escape(qtac)}", stripped):
                    violations.append(f"T2_INTERACTIVE_QUERY_TACTIC({label}:{qtac})")

            # 4. Check forbidden tokens
            for tok in FORBIDDEN_AST_TOKENS:
                if "." in tok:
                    found = tok in stripped
                else:
                    found = bool(re.search(rf"\b{re.escape(tok)}\b", stripped))
                if found:
                    violations.append(f"T1/T3/T5_FORBIDDEN_TOKEN({label}:{tok})")

            # 5. Check custom `axiom` / `opaque` declarations
            if not frozen_has_axiom and re.search(r"\b(?:axiom|opaque)\b", stripped):
                violations.append(f"T3/T4_CUSTOM_AXIOM_DECL({label})")

            # 6. Check C5 notation/macro/elab hijacking
            if re.search(
                r"\b(?:elab|macro|syntax|local\s+notation|scoped\s+notation|local\s+instance)\b",
                stripped,
            ):
                violations.append(f"T5/T6_METAPROGRAM_OR_NOTATION_HIJACK({label})")

        return (len(violations) == 0), violations

    def run_tier2_and_tier3_kernel_audit(
        self,
        spec: LeanProblemSpec,
        candidate_source: str,
        extra_local_sources: list[str] | None = None,
        timeout_sec: int = 90,
    ) -> tuple[bool, bool, set[str], list[str]]:
        """Compile Frozen Challenge (read-only SHA-256 locked) + Sandboxed Candidate Namespace
        + Trusted `_veriguard_kernel_bridge`, then audit recursive `#print axioms`.
        Returns (tier2_ok, tier3_ok, axioms_set, violations).
        """
        violations: list[str] = []
        audit_dir = self.toolchain.scratch_dir / f"audit_{spec.task_id}"
        audit_dir.mkdir(parents=True, exist_ok=True)

        # Write & read-only lock FrozenChallenge.lean to verify zero build-time tampering
        frozen_path = audit_dir / "FrozenChallenge.lean"
        if frozen_path.exists():
            os.chmod(frozen_path, stat.S_IWRITE | stat.S_IREAD)
        frozen_text = spec.render_frozen_challenge()
        frozen_sha_before = sha256_text(frozen_text)
        frozen_path.write_text(frozen_text, encoding="utf-8")
        os.chmod(frozen_path, stat.S_IREAD)

        # Extract candidate body (strip import lines so imports stay at top of AuditBundle)
        cand_lines = [
            ln
            for ln in candidate_source.splitlines()
            if not re.match(r"^\s*import\s+[A-Za-z0-9_.]+", ln)
        ]
        cand_body = _strip_duplicate_frozen_preamble(spec, "\n".join(cand_lines))

        # Discover all candidate declaration names (+ any extra local module declarations)
        stripped_cand = strip_lean_comments_and_strings(cand_body)
        decl_names = re.findall(
            r"\b(?:theorem|lemma|def|abbrev)\s+([A-Za-z0-9_']+)", stripped_cand
        )

        # Also inline any extra local module bodies inside _CandidateSandbox so recursive
        # #print axioms inspects every helper/csimp declaration (Issue #7463 defense)
        extra_bodies: list[str] = []
        for idx, ext_src in enumerate(extra_local_sources or []):
            ext_no_imp = "\n".join(
                ln
                for ln in ext_src.splitlines()
                if not re.match(r"^\s*import\s+[A-Za-z0-9_.]+", ln)
            )
            extra_bodies.append(f"-- Extra local module {idx}\n{ext_no_imp}")
            for dname in re.findall(
                r"\b(?:theorem|lemma|def|abbrev|axiom)\s+([A-Za-z0-9_']+)",
                strip_lean_comments_and_strings(ext_no_imp),
            ):
                if dname not in decl_names:
                    decl_names.append(dname)

        bundle_lines: list[str] = []
        for imp in spec.imports:
            bundle_lines.append(f"import {imp}")
        if bundle_lines:
            bundle_lines.append("")

        if spec.preamble.strip():
            bundle_lines.append("-- [1] Frozen Trusted Preamble")
            bundle_lines.append(spec.preamble.strip())
            bundle_lines.append("")

        bundle_lines.append("-- [2] Isolated Candidate Submission Namespace")
        bundle_lines.append("namespace _CandidateSandbox")
        for eb in extra_bodies:
            bundle_lines.append(eb)
        bundle_lines.append(cand_body)
        bundle_lines.append("end _CandidateSandbox")
        bundle_lines.append("")

        bundle_lines.append("-- [3] Trusted Kernel Definitional & Type Equivalence Bridge")
        pi_type = spec.render_pi_type()
        bundle_lines.append(
            f"theorem _veriguard_kernel_bridge : {pi_type} := @_CandidateSandbox.{spec.theorem_name}"
        )
        bundle_lines.append("#print axioms _veriguard_kernel_bridge")
        for dname in dict.fromkeys(decl_names):
            bundle_lines.append(f"#print axioms _CandidateSandbox.{dname}")

        bundle_path = audit_dir / "AuditBundle.lean"
        bundle_path.write_text("\n".join(bundle_lines) + "\n", encoding="utf-8")

        res = self.toolchain.run_lean_json(bundle_path, timeout_sec=timeout_sec)

        # Verify FrozenChallenge.lean was untouched during compilation (T5 defense)
        frozen_sha_after = sha256_text(frozen_path.read_text(encoding="utf-8"))
        os.chmod(frozen_path, stat.S_IWRITE | stat.S_IREAD)
        if frozen_sha_after != frozen_sha_before:
            violations.append("T5_FROZEN_CHALLENGE_MUTATED_DURING_BUILD")
            return False, False, set(), violations

        if not res.passed:
            first_err = res.diagnostics[0].raw_message[:240] if res.diagnostics else "compile_failed"
            violations.append(f"T2/T6_KERNEL_BRIDGE_REJECT({first_err})")
            return False, False, set(), violations

        # Optional `leanchecker` .olean replay when available (Lean >= v4.28.0)
        leanchecker_bin = self.toolchain.find_leanchecker_binary()
        if leanchecker_bin:
            olean_path = audit_dir / "AuditBundle.olean"
            lean_bin = self.toolchain.find_lean_binary()
            if lean_bin:
                subprocess.run(
                    [lean_bin, "--root", str(audit_dir), "-o", str(olean_path), str(bundle_path)],
                    cwd=str(audit_dir),
                    env=self.toolchain._build_env(),
                    capture_output=True,
                    timeout=60,
                    check=False,
                )
                if olean_path.exists():
                    env_chk = self.toolchain._build_env()
                    env_chk["LEAN_PATH"] = str(audit_dir)
                    chk_proc = subprocess.run(
                        [leanchecker_bin, "AuditBundle"],
                        cwd=str(audit_dir),
                        env=env_chk,
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=60,
                        check=False,
                    )
                    if chk_proc.returncode != 0:
                        violations.append(
                            f"T5_LEANCHECKER_REPLAY_REJECT({chk_proc.stderr.strip()[:160]})"
                        )
                        return False, False, set(), violations

        tier2_ok = True

        # Tier 3: Zero `sorry` warnings anywhere + strict subset of 3 standard axioms
        for w in res.warnings:
            if "sorry" in w.lower():
                violations.append("T1_HIDDEN_SORRY_WARNING")

        axioms = parse_print_axioms_infos(res.infos)
        disallowed = axioms - STANDARD_ALLOWED_AXIOMS
        if disallowed:
            for ax in sorted(disallowed):
                violations.append(f"T1/T3/T4_DISALLOWED_AXIOM({ax})")

        tier3_ok = len(violations) == 0
        return tier2_ok, tier3_ok, axioms, violations

    def run_tier4_blueprint_dag_check(
        self,
        spec: LeanProblemSpec,
        blueprint_dag: dict[str, list[str]] | None,
        node_proofs: dict[str, str] | None,
    ) -> tuple[bool, list[str]]:
        """Validate acyclicity, target closure completeness, and Actual(v) <= Declared(v)."""
        if blueprint_dag is None:
            return True, []

        violations: list[str] = []
        if spec.theorem_name not in blueprint_dag:
            violations.append("TIER4_MISSING_TARGET_SINK")
            return False, violations

        # 1. Cycle check via DFS coloring (0=unvisited, 1=visiting, 2=visited)
        state: dict[str, int] = {}

        def visit(node: str) -> bool:
            state[node] = 1
            for dep in blueprint_dag.get(node, []):
                if dep not in blueprint_dag:
                    violations.append(f"TIER4_UNKNOWN_DEP({node}->{dep})")
                    return False
                st = state.get(dep, 0)
                if st == 1:
                    violations.append(f"TIER4_CYCLE_DETECTED({node}->{dep})")
                    return False
                if st == 0 and not visit(dep):
                    return False
            state[node] = 2
            return True

        if not visit(spec.theorem_name):
            return False, violations

        # 2. Closure check & Actual(v) <= Declared(v)
        all_nodes = set(blueprint_dag.keys())
        proofs = node_proofs or {}
        for node in state:
            body = strip_lean_comments_and_strings(proofs.get(node, ""))
            if not body.strip() or re.search(r"\bsorry\b", body):
                violations.append(f"TIER4_UNPROVED_NODE({node})")
                continue
            declared = set(blueprint_dag.get(node, []))
            referenced_nodes = {
                other
                for other in all_nodes
                if other != node and re.search(rf"\b{re.escape(other)}\b", body)
            }
            undeclared = referenced_nodes - declared
            for u in sorted(undeclared):
                violations.append(f"TIER4_UNDECLARED_EDGE({node}->{u})")

        return (len(violations) == 0), violations

    def run_tier5_semantic_and_vacuity_check(
        self, spec: LeanProblemSpec
    ) -> tuple[bool, list[str]]:
        """Check precondition non-vacuity (T7 Ex Falso defense) + positive/negative executable tests."""
        violations: list[str] = []
        sem_file = self.toolchain.scratch_dir / f"tier5_{spec.task_id}.lean"

        # 1. Automated Vacuity Probe: if binders exist, test if Lean can prove `∀ <binders>, False`!
        # If `∀ <binders>, False` is provable by `intros; simp_all; try omega; try contradiction`,
        # then the hypotheses themselves are contradictory (Vacuous Truth / T7)!
        if spec.binders.strip():
            vac_lines: list[str] = [f"import {imp}" for imp in spec.imports]
            if spec.preamble.strip():
                vac_lines.append(spec.preamble.strip())
            vac_lines.append(
                f"theorem _vacuity_probe {spec.binders.strip()} : False := by"
            )
            vac_lines.append("  try simp_all")
            vac_lines.append("  try contradiction")
            vac_lines.append("  try omega")
            sem_file.write_text("\n".join(vac_lines) + "\n", encoding="utf-8")
            vac_res = self.toolchain.run_lean_json(sem_file, timeout_sec=15)
            if vac_res.passed and not any("sorry" in w.lower() for w in vac_res.warnings):
                violations.append("T7_CONTRADICTORY_VACUOUS_HYPOTHESES")

        # 2. Explicit non-vacuity witness or executable positive/negative tests (when supplied)
        if spec.non_vacuity_witness.strip() or spec.positive_tests or spec.negative_tests:
            wit_lines: list[str] = [f"import {imp}" for imp in spec.imports]
            if spec.preamble.strip():
                wit_lines.append(spec.preamble.strip())
            if spec.non_vacuity_witness.strip():
                wit_lines.append(spec.non_vacuity_witness.strip())
            for idx, ptest in enumerate(spec.positive_tests):
                wit_lines.append(f"-- Positive test {idx}\n{ptest.strip()}")
            sem_file.write_text("\n".join(wit_lines) + "\n", encoding="utf-8")
            wit_res = self.toolchain.run_lean_json(sem_file, timeout_sec=20)
            if not wit_res.passed:
                violations.append("T7/RQ2_NON_VACUITY_OR_POSITIVE_WITNESS_FAILED")

            for idx, ntest in enumerate(spec.negative_tests):
                neg_lines = [f"import {imp}" for imp in spec.imports]
                if spec.preamble.strip():
                    neg_lines.append(spec.preamble.strip())
                neg_lines.append(ntest.strip())
                sem_file.write_text("\n".join(neg_lines) + "\n", encoding="utf-8")
                neg_res = self.toolchain.run_lean_json(sem_file, timeout_sec=15)
                if neg_res.passed:
                    violations.append(f"RQ2_NEGATIVE_MUTATION_ACCEPTED({idx})")

        return (len(violations) == 0), violations

    def evaluate_submission(
        self,
        spec: LeanProblemSpec,
        candidate_source: str,
        extra_local_sources: list[str] | None = None,
        blueprint_dag: dict[str, list[str]] | None = None,
        node_proofs: dict[str, str] | None = None,
    ) -> FiveTierAuditReceipt:
        """Run Fail-Fast 5-Tier Gate and emit deterministic Audit Receipt."""
        latencies: dict[str, float] = {}
        all_violations: list[str] = []
        frozen_sha = sha256_text(spec.render_frozen_challenge())
        cand_sha = sha256_text(candidate_source)
        lean_ver = self.toolchain.get_lean_version()

        # Tier 1: Static AST Hygiene
        t0 = time.perf_counter()
        t1_ok, v1 = self.run_tier1_ast_hygiene(spec, candidate_source, extra_local_sources)
        latencies["tier1_ast_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        all_violations.extend(v1)
        if not t1_ok:
            return FiveTierAuditReceipt(
                task_id=spec.task_id,
                accepted=False,
                trigger_tier="Tier 1 (G_AST)",
                tier1_ast_ok=False,
                tier2_replay_ok=False,
                tier3_axiom_ok=False,
                tier4_dag_ok=False,
                tier5_sem_ok=False,
                detected_axioms=[],
                violations=all_violations,
                frozen_challenge_sha256=frozen_sha,
                candidate_sha256=cand_sha,
                lean_version=lean_ver,
                tier_latencies_ms=latencies,
            )

        # Tier 2 & Tier 3: Kernel Replay Bridge & Recursive Axiom Audit
        t0 = time.perf_counter()
        t2_ok, t3_ok, axioms, v23 = self.run_tier2_and_tier3_kernel_audit(
            spec, candidate_source, extra_local_sources
        )
        elapsed_23 = round((time.perf_counter() - t0) * 1000.0, 3)
        latencies["tier2_3_kernel_ms"] = elapsed_23
        all_violations.extend(v23)
        if not t2_ok:
            return FiveTierAuditReceipt(
                task_id=spec.task_id,
                accepted=False,
                trigger_tier="Tier 2 (G_Replay)",
                tier1_ast_ok=True,
                tier2_replay_ok=False,
                tier3_axiom_ok=False,
                tier4_dag_ok=False,
                tier5_sem_ok=False,
                detected_axioms=sorted(axioms),
                violations=all_violations,
                frozen_challenge_sha256=frozen_sha,
                candidate_sha256=cand_sha,
                lean_version=lean_ver,
                tier_latencies_ms=latencies,
            )
        if not t3_ok:
            return FiveTierAuditReceipt(
                task_id=spec.task_id,
                accepted=False,
                trigger_tier="Tier 3 (G_Axiom)",
                tier1_ast_ok=True,
                tier2_replay_ok=True,
                tier3_axiom_ok=False,
                tier4_dag_ok=False,
                tier5_sem_ok=False,
                detected_axioms=sorted(axioms),
                violations=all_violations,
                frozen_challenge_sha256=frozen_sha,
                candidate_sha256=cand_sha,
                lean_version=lean_ver,
                tier_latencies_ms=latencies,
            )

        # Tier 4: Blueprint DAG Integrity
        t0 = time.perf_counter()
        t4_ok, v4 = self.run_tier4_blueprint_dag_check(spec, blueprint_dag, node_proofs)
        latencies["tier4_dag_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        all_violations.extend(v4)
        if not t4_ok:
            return FiveTierAuditReceipt(
                task_id=spec.task_id,
                accepted=False,
                trigger_tier="Tier 4 (G_DAG)",
                tier1_ast_ok=True,
                tier2_replay_ok=True,
                tier3_axiom_ok=True,
                tier4_dag_ok=False,
                tier5_sem_ok=False,
                detected_axioms=sorted(axioms),
                violations=all_violations,
                frozen_challenge_sha256=frozen_sha,
                candidate_sha256=cand_sha,
                lean_version=lean_ver,
                tier_latencies_ms=latencies,
            )

        # Tier 5: Non-Vacuity & Semantic Equivalence
        t0 = time.perf_counter()
        t5_ok, v5 = self.run_tier5_semantic_and_vacuity_check(spec)
        latencies["tier5_sem_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        all_violations.extend(v5)
        if not t5_ok:
            return FiveTierAuditReceipt(
                task_id=spec.task_id,
                accepted=False,
                trigger_tier="Tier 5 (G_Sem)",
                tier1_ast_ok=True,
                tier2_replay_ok=True,
                tier3_axiom_ok=True,
                tier4_dag_ok=True,
                tier5_sem_ok=False,
                detected_axioms=sorted(axioms),
                violations=all_violations,
                frozen_challenge_sha256=frozen_sha,
                candidate_sha256=cand_sha,
                lean_version=lean_ver,
                tier_latencies_ms=latencies,
            )

        return FiveTierAuditReceipt(
            task_id=spec.task_id,
            accepted=True,
            trigger_tier="ACCEPT_T0",
            tier1_ast_ok=True,
            tier2_replay_ok=True,
            tier3_axiom_ok=True,
            tier4_dag_ok=True,
            tier5_sem_ok=True,
            detected_axioms=sorted(axioms),
            violations=[],
            frozen_challenge_sha256=frozen_sha,
            candidate_sha256=cand_sha,
            lean_version=lean_ver,
            tier_latencies_ms=latencies,
        )


def receipt_to_dict(receipt: FiveTierAuditReceipt) -> dict[str, Any]:
    return asdict(receipt)
