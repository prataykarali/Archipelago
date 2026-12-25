#!/usr/bin/env python3
"""Quality gate check functions (Skill 4 — 5-pass review).

This module contains the individual gate check functions used by
``scripts/quality_gate.py``. It is imported lazily by the main entry point
to avoid circular imports.

Each gate function returns a ``GateResult`` indicating pass/fail with
details about any violations found.
"""

from __future__ import annotations

import ast
from pathlib import Path
import re
from shutil import which as shutil_which

from quality_baseline import new_size_errors, new_type_errors, read_baseline, type_error_counts
from quality_constants import MAGIC_NUMBER_EXCEPTIONS
from quality_gate import (
    BANNED_PATTERNS,
    FORBIDDEN_IMPORTS,
    MAGIC_NUMBER_PATTERN,
    GateResult,
    find_python_files,
    run_command,
    should_exclude_from_banned,
    should_exclude_from_magic,
)
from source_size_gate import MAX_SOURCE_LINES, oversized_sources

# Matches `NAME = ...`, `NAME: TYPE = ...`, and annotated assignments, so the
# literal that defines a named constant is never reported as a magic number.
CONSTANT_DEFINITION_RE = re.compile(r"^[A-Z][A-Z0-9_]*(?:\s*:[^=]+)?\s*=(?!=)\s*\S")


def gate_lint(root: Path) -> GateResult:
    """Pass 1: Lint — ruff check + ruff format --check."""
    result = GateResult(name="Pass 1: Lint (ruff)")

    ruff = shutil_which("ruff")
    if ruff is None:
        result.passed = False
        result.details.append("ruff not found — install with: pip install ruff")
        return result

    check = run_command([ruff, "check", str(root)])
    if check.returncode != 0:
        result.passed = False
        result.details.append("ruff check failed:")
        for line in check.stdout.strip().splitlines()[:20]:
            result.details.append(f"  {line}")
    else:
        result.details.append("ruff check: OK")

    fmt = run_command([ruff, "format", "--check", str(root)])
    if fmt.returncode != 0:
        result.passed = False
        result.details.append("ruff format --check failed:")
        for line in fmt.stdout.strip().splitlines()[:20]:
            result.details.append(f"  {line}")
    else:
        result.details.append("ruff format --check: OK")

    result.passed = check.returncode == 0 and fmt.returncode == 0

    return result


def gate_types(root: Path) -> GateResult:
    """Pass 2: Types — mypy --strict."""
    result = GateResult(name="Pass 2: Types (mypy)")

    mypy = shutil_which("mypy")
    if mypy is None:
        result.passed = False
        result.details.append("mypy not found — install with: pip install mypy")
        return result

    cmd = [mypy, "--strict", "archipelago/", "okf/"]
    proc = run_command(cmd, cwd=str(root))
    if proc.returncode != 0:
        current = type_error_counts(proc.stdout)
        if not current:
            result.passed = False
            result.details.append(f"mypy did not produce diagnostics: {proc.stderr.strip()}")
            return result
        baseline = read_baseline()["mypy"]
        introduced = new_type_errors(current, baseline)
        result.name = "Pass 2: Types (baseline)"
        result.passed = not introduced
        result.details.append(f"mypy --strict: {sum(current.values())} existing error(s)")
        result.warnings.append("Interim baseline active; strict typing is still failing")
        result.details.extend(introduced[:30])
    else:
        result.passed = True
        result.details.append("mypy --strict: OK")

    return result


def gate_banned_patterns(root: Path) -> GateResult:
    """Pass 3: Banned patterns — auto-fail list from AGENTS.md."""
    result = GateResult(name="Pass 3: Banned patterns")

    files = find_python_files(root)
    total_violations = 0

    for filepath in files:
        if should_exclude_from_banned(filepath, root):
            continue

        try:
            content = filepath.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        rel_path = filepath.relative_to(root)
        for pattern in BANNED_PATTERNS:
            if any(ex in rel_path.parts for ex in pattern.exclude_dirs):
                continue
            matches = pattern.matches(content)
            if matches:
                total_violations += len(matches)
                for line_no, line in matches:
                    result.details.append(
                        f"{rel_path}:{line_no} [{pattern.name}] {pattern.description}"
                    )
                    result.details.append(f"  → {line.strip()}")

    if total_violations > 0:
        result.passed = False
        result.details.insert(0, f"Found {total_violations} banned pattern violation(s)")
    else:
        result.passed = True
        result.details.append("No banned patterns found")

    return result


def gate_magic_numbers(root: Path) -> GateResult:
    """Detect magic numbers (literals that aren't 0, 1, or -1)."""
    result = GateResult(name="Pass 3b: Magic numbers")

    files = find_python_files(root)
    total_violations = 0

    for filepath in files:
        if should_exclude_from_magic(filepath, root):
            continue

        try:
            lines = filepath.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue

        rel_path = filepath.relative_to(root)
        for line_no, line in enumerate(lines, start=1):
            stripped = line.lstrip()
            if stripped.startswith("#"):
                continue
            # A literal on the right-hand side of a constant definition is the
            # named constant itself, not a magic number.
            if CONSTANT_DEFINITION_RE.match(stripped):
                continue

            for match in MAGIC_NUMBER_PATTERN.finditer(line):
                num_str = match.group(1)
                num_val = int(num_str)
                if num_val in (0, 1):
                    continue
                if num_val in MAGIC_NUMBER_EXCEPTIONS:
                    continue
                before = line[: match.start()]
                quote_count = before.count('"') + before.count("'")
                if quote_count % 2 == 1:
                    continue

                total_violations += 1
                result.details.append(f"{rel_path}:{line_no} magic number: {num_str}")
                result.details.append(f"  → {line.strip()}")

    if total_violations > 0:
        result.passed = False
        result.details.insert(0, f"Found {total_violations} magic number(s)")
        result.warnings.append(
            "Define named constants for non-trivial literals. Exception: 0, 1, -1 are allowed."
        )
    else:
        result.passed = True
        result.details.append("No magic numbers found")

    return result


def gate_file_size(root: Path) -> GateResult:
    """Check all application, UI, script, and test sources against the roadmap."""
    result = GateResult(name=f"Pass 4a: File size (≤{MAX_SOURCE_LINES} lines)")
    violations = oversized_sources(root)

    if violations:
        introduced = new_size_errors(violations, read_baseline()["source_lines"])
        result.name = "Pass 4a: File size (baseline)"
        result.passed = not introduced
        result.details.append(f"{len(violations)} existing file(s) exceed {MAX_SOURCE_LINES} lines")
        result.warnings.append("Interim baseline active; strict source-size check is still failing")
        result.details.extend(introduced[:30])
    else:
        result.passed = True
        result.details.append(f"All files within {MAX_SOURCE_LINES} line limit")

    return result


def gate_dependency_direction(root: Path) -> GateResult:
    """Check that features import downward only: apps → inference / okf."""
    result = GateResult(name="Pass 4b: Dependency direction")

    files = find_python_files(root)
    violations: list[str] = []

    for filepath in files:
        rel_path = filepath.relative_to(root)
        module_path = ".".join(rel_path.with_suffix("").parts)

        package = None
        if module_path.startswith("archipelago.inference"):
            package = "archipelago.inference"
        elif module_path.startswith("archipelago.ingestion"):
            package = "archipelago.ingestion"
        elif module_path.startswith("okf"):
            package = "okf"
        elif module_path.startswith("archipelago.apps"):
            package = "archipelago.apps"

        if package is None:
            continue

        try:
            content = filepath.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        forbidden = FORBIDDEN_IMPORTS.get(package, [])
        for line_no, line in enumerate(content.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            for forbidden_import in forbidden:
                if forbidden_import in stripped:
                    violations.append(
                        f"{rel_path}:{line_no} [{package}] forbidden import: {stripped}"
                    )

    if violations:
        result.passed = False
        result.details.append(f"Found {len(violations)} dependency direction violation(s):")
        for v in violations:
            result.details.append(f"  {v}")
    else:
        result.passed = True
        result.details.append("All imports follow downward-only dependency rules")

    return result


def gate_except_pass(root: Path) -> GateResult:
    """Check for bare/broad except-pass patterns (single-line and multi-line) via AST."""
    result = GateResult(name="Pass 4c: No except: pass")

    files = find_python_files(root)
    violations: list[str] = []

    for filepath in files:
        try:
            source = filepath.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(filepath))
        except (UnicodeDecodeError, OSError, SyntaxError):
            continue

        rel_path = filepath.relative_to(root)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ExceptHandler):
                continue
            is_broad = node.type is None or (
                isinstance(node.type, ast.Name) and node.type.id in {"Exception", "BaseException"}
            )
            if is_broad and len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                violations.append(f"{rel_path}:{node.lineno} except ...: pass")

    if violations:
        result.passed = False
        result.details.append(f"Found {len(violations)} except: pass violation(s):")
        for v in violations:
            result.details.append(f"  {v}")
    else:
        result.passed = True
        result.details.append("No except: pass patterns found")

    return result
