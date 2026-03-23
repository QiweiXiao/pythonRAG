"""Python version detection for source code files."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class PythonVersion(Enum):
    """Python version enumeration."""

    V2_7 = "2.7"
    V3_6 = "3.6"
    V3_7 = "3.7"
    V3_8 = "3.8"
    V3_9 = "3.9"
    V3_10 = "3.10"
    V3_11 = "3.11"
    V3_12 = "3.12"
    UNKNOWN = "unknown"

    @property
    def is_python2(self) -> bool:
        return self in (PythonVersion.V2_7,)

    @property
    def is_python3(self) -> bool:
        return self not in (PythonVersion.V2_7, PythonVersion.UNKNOWN)


@dataclass
class VersionInfo:
    """Detailed version information."""

    version: PythonVersion
    confidence: float
    indicators: list[str]


PY2_INDICATORS = [
    (r"print\s+[^(]", "print statement"),
    (r"raw_input\s*\(", "raw_input function"),
    (r"unicode\s*\(", "unicode type"),
    (r"xrange\s*\(", "xrange function"),
    (r"__metaclass__\s*=", "__metaclass__ assignment"),
    (r"except\s+\w+\s*,\s*\w+:", "except with comma syntax"),
    (r"raise\s+\w+\s*,", "raise with comma syntax"),
    (r"<>\s*", "diamond operator"),
    (r"`[^`]+`", "backtick repr"),
    (r"\bexec\s+[^(]", "exec statement"),
    (r"\bfile\s*\(", "file builtin"),
    (r"\bbasestring\b", "basestring type"),
    (r"\blong\s*\(", "long type"),
    (r"\breduce\s*\(", "reduce builtin (moved in py3)"),
]

PY3_INDICATORS = [
    (r"print\s*\(", "print function"),
    (r"f['\"]", "f-string"),
    (r"async\s+def", "async function"),
    (r"await\s+", "await expression"),
    (r"class\s+\w+\([^)]*metaclass\s*=", "metaclass keyword"),
    (r"except\s+\w+\s+as\s+", "except as syntax"),
    (r"raise\s+\w+\s+from\s+", "raise from syntax"),
    (r"yield\s+from", "yield from"),
    (r"\.\.\.", "ellipsis literal"),
    (r":\s*->\s*", "type annotation return"),
    (r"def\s+\w+\([^)]*\)\s*->", "function return annotation"),
    (r"\bnonlocal\b", "nonlocal keyword"),
    (r"\bsuper\(\)\s*\.", "super() without args"),
    (r"\basync\s+with\b", "async context manager"),
    (r"\basync\s+for\b", "async for loop"),
]


def detect_version(content: str) -> VersionInfo:
    """Detect Python version from source code content.

    Args:
        content: Python source code content

    Returns:
        VersionInfo with detected version and confidence
    """
    py2_matches: list[str] = []
    py3_matches: list[str] = []

    for pattern, indicator in PY2_INDICATORS:
        if re.search(pattern, content):
            py2_matches.append(indicator)

    for pattern, indicator in PY3_INDICATORS:
        if re.search(pattern, content):
            py3_matches.append(indicator)

    py2_count = len(py2_matches)
    py3_count = len(py3_matches)

    if py2_count == 0 and py3_count == 0:
        return VersionInfo(
            version=PythonVersion.V3_10,
            confidence=0.5,
            indicators=["No version-specific indicators found, defaulting to Python 3"],
        )

    if py2_count > py3_count:
        confidence = min(0.9, 0.5 + py2_count * 0.1)
        return VersionInfo(
            version=PythonVersion.V2_7,
            confidence=confidence,
            indicators=py2_matches,
        )

    confidence = min(0.9, 0.5 + py3_count * 0.1)
    return VersionInfo(
        version=PythonVersion.V3_10,
        confidence=confidence,
        indicators=py3_matches,
    )


def detect_version_from_file(file_path: Path) -> VersionInfo:
    """Detect Python version from a file.

    Args:
        file_path: Path to Python source file

    Returns:
        VersionInfo with detected version and confidence
    """
    try:
        content = file_path.read_text(encoding="utf-8", errors="ignore")
        return detect_version(content)
    except Exception:
        return VersionInfo(
            version=PythonVersion.UNKNOWN,
            confidence=0.0,
            indicators=["Failed to read file"],
        )


def get_minimum_version(content: str) -> PythonVersion:
    """Get minimum Python version required by the code.

    Analyzes syntax features to determine minimum required version.

    Args:
        content: Python source code content

    Returns:
        Minimum PythonVersion required
    """
    version = PythonVersion.V3_6

    if re.search(r"\bmatch\b.*:", content) or re.search(r"\bcase\b\s+[^:]+:", content):
        version = max_version(version, PythonVersion.V3_10)

    if re.search(r"\bTypeAlias\b", content) or re.search(r"\| None\b", content):
        version = max_version(version, PythonVersion.V3_10)

    if re.search(r"Self\b", content):
        version = max_version(version, PythonVersion.V3_11)

    if re.search(r"\bTypeVarTuple\b", content):
        version = max_version(version, PythonVersion.V3_11)

    return version


def max_version(v1: PythonVersion, v2: PythonVersion) -> PythonVersion:
    """Compare two versions and return the higher one."""
    versions = list(PythonVersion)
    if versions.index(v1) > versions.index(v2):
        return v1
    return v2
