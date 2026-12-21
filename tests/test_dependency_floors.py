"""Contract tests for the dependency floors and the resolver cooldown in ``pyproject.toml``.

Purpose:
    A runtime floor is published metadata: pip treats any installed version inside
    it as satisfying ``multiedge-relay[sealed]`` and never upgrades it. A floor that
    admits a broken or vulnerable version therefore ships that version to users whose
    environment already holds it, with every install step reporting success.

    Measured 2026-12-21: the ``sealed`` extra declared ``cryptography>=47``, but the
    47.0.0 wheels raise ``UnsupportedAlgorithm: ML-KEM-768 is not supported by this
    backend`` (sealed mode cannot run at all), and versions below 50.0.0 carry known
    advisories (GHSA-537c-gmf6-5ccf, bundled vulnerable OpenSSL, fixed 48.0.1;
    GHSA-jwv3-5hgf-82ww and GHSA-m2h6-j472-rp4c, fixed 49.0.0; GHSA-g6cj-pr64-35w5,
    fixed 50.0.0). 50.0.0 is the first version that is both functional and clean.

    The cooldown guard keeps ``[tool.uv] exclude-newer = "7 days"`` in place: without
    it ``uv lock --upgrade`` resolves versions published minutes earlier, which is the
    window in which a compromised release is most likely to still be live.

Contract:
    Reads ``pyproject.toml`` from disk only. No network, no installs. Uses
    ``packaging`` (already present through pytest) to evaluate specifiers exactly as
    pip does, so the assertions hold for any equivalent spelling of the floor.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"

# First cryptography release whose wheels provide ML-KEM-768/ML-DSA-65 AND that no
# published advisory affects (see the module docstring for the evidence).
SEALED_CRYPTOGRAPHY_FLOOR = "50.0.0"


def _pyproject() -> dict[str, Any]:
    """Parse ``pyproject.toml``.

    Returns:
        The decoded TOML document as nested dictionaries.
    """
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))


def _sealed_cryptography_requirement() -> Requirement:
    """Return the ``cryptography`` requirement declared by the ``sealed`` extra.

    Returns:
        The parsed requirement, whose ``specifier`` answers membership exactly as
        pip's resolver does.

    Raises:
        AssertionError: if the ``sealed`` extra has no ``cryptography`` entry, which
            would mean sealed mode lost its only crypto dependency.
    """
    sealed = _pyproject()["project"]["optional-dependencies"]["sealed"]
    matches = [Requirement(entry) for entry in sealed if Requirement(entry).name == "cryptography"]
    assert matches, f"the sealed extra declares no cryptography requirement: {sealed!r}"
    return matches[0]


def test_sealed_extra_rejects_every_cryptography_below_the_functional_clean_floor() -> None:
    specifier = _sealed_cryptography_requirement().specifier
    admitted = [v for v in ("47.0.0", "48.0.1", "49.0.0", "49.99.99") if specifier.contains(v)]
    assert admitted == [], (
        f"sealed extra declares cryptography{specifier}, which admits {admitted}: "
        f"those wheels lack ML-KEM-768 or carry known advisories; the floor must be "
        f">={SEALED_CRYPTOGRAPHY_FLOOR}"
    )


def test_sealed_extra_admits_the_floor_itself() -> None:
    specifier = _sealed_cryptography_requirement().specifier
    assert specifier.contains(SEALED_CRYPTOGRAPHY_FLOOR), (
        f"sealed extra declares cryptography{specifier}, which rejects "
        f"{SEALED_CRYPTOGRAPHY_FLOOR}: an over-tight floor narrows users' installable range"
    )


def test_sealed_package_text_names_the_declared_floor() -> None:
    # The install hint users read on a missing extra, and the module contract, once
    # said cryptography>=47 while that version could not run sealed mode. Bind every
    # floor the sealed package states to the one pyproject.toml declares.
    sealed_init = PYPROJECT.parent / "src" / "multiedge_relay" / "sealed" / "__init__.py"
    stated = set(re.findall(r"cryptography>=([0-9][0-9.]*)", sealed_init.read_text("utf-8")))
    declared = str(_sealed_cryptography_requirement().specifier).removeprefix(">=")
    assert stated == {declared}, (
        f"{sealed_init.name} states cryptography floor(s) {sorted(stated)} but the sealed "
        f"extra declares >={declared}"
    )


def test_uv_resolver_cooldown_is_seven_days() -> None:
    uv_settings = _pyproject().get("tool", {}).get("uv", {})
    assert uv_settings.get("exclude-newer") == "7 days", (
        f"[tool.uv] exclude-newer is {uv_settings.get('exclude-newer')!r}; it must be "
        f"'7 days' so uv never locks a release younger than the dependency cooldown"
    )
