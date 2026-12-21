"""Contract test binding the three hand-kept lists of supported Python versions.

Purpose:
    The supported CPython minors are written by hand in three places: the trove
    classifiers in ``pyproject.toml`` (what PyPI shows users), the CI matrix in
    ``.github/workflows/ci.yml`` (what is actually tested), and black's
    ``target-version`` list (which syntax the formatter may emit). Nothing derives one
    from another. A classifier without a CI job advertises an untested version; a CI
    job without a classifier hides a tested one; a black target that is missing lets
    the formatter emit syntax an advertised version cannot parse.

    2026-12-21: Python 3.15 (3.15.3) passed the full suite locally while all three
    lists stopped at 3.14, so this test pins the set to 3.11-3.15 and binds the lists.

Contract:
    Reads ``pyproject.toml`` and ``ci.yml`` from disk only; no network, no YAML
    library (the matrix line is a single flow sequence, matched by a regex). Fails
    with all three sets on drift. Adding or dropping a version means updating
    ``SUPPORTED`` and all three lists in the same change.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = ROOT / "pyproject.toml"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"

SUPPORTED = {"3.11", "3.12", "3.13", "3.14", "3.15"}


def _pyproject() -> dict[str, Any]:
    """Parse ``pyproject.toml``.

    Returns:
        The decoded TOML document as nested dictionaries.
    """
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def _classifier_minors() -> set[str]:
    """Return the minors named by ``Programming Language :: Python :: 3.N`` classifiers.

    Returns:
        Versions such as ``"3.12"``; the bare ``Python :: 3`` classifier is ignored.
    """
    pattern = re.compile(r"^Programming Language :: Python :: (3\.\d+)$")
    classifiers: list[str] = _pyproject()["project"]["classifiers"]
    return {m.group(1) for c in classifiers if (m := pattern.match(c))}


def _ci_matrix_minors() -> set[str]:
    """Return the versions in the CI ``matrix.python-version`` flow sequence.

    Returns:
        The quoted versions of the first ``python-version: [...]`` line in ci.yml.

    Raises:
        AssertionError: if the workflow has no such line (the matrix was restructured
            and this parser needs rewriting rather than deleting).
    """
    text = CI_WORKFLOW.read_text(encoding="utf-8")
    match = re.search(r"^\s+python-version: \[([^\]]*)\]", text, flags=re.MULTILINE)
    assert match, "ci.yml has no `python-version: [...]` matrix line"
    return set(re.findall(r'"(3\.\d+)"', match.group(1)))


def _black_target_minors() -> set[str]:
    """Return black's ``target-version`` entries as dotted minors (``py312`` -> ``3.12``).

    Returns:
        The minors black may format for.
    """
    targets: list[str] = _pyproject()["tool"]["black"]["target-version"]
    return {f"3.{t.removeprefix('py3')}" for t in targets}


def test_classifiers_ci_matrix_and_black_targets_name_the_same_supported_minors() -> None:
    found = {
        "classifiers": _classifier_minors(),
        "ci matrix": _ci_matrix_minors(),
        "black target-version": _black_target_minors(),
    }
    drifted = {name: sorted(minors) for name, minors in found.items() if minors != SUPPORTED}
    assert drifted == {}, f"expected {sorted(SUPPORTED)} everywhere; drifted: {drifted}"
