"""Import boundary enforcement test.

Uses AST scanning to verify that Python files under ``apps/`` never import
from ``marquise`` private internals, that ``interface_adapters`` never imports
``asyncpg``, and that ``domain`` and ``application`` import no third-party
package outside the allowlist.
"""

from __future__ import annotations

import ast
import sys
import textwrap
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
APPS_DIR = REPO_ROOT / "apps"

CORE_SRC = REPO_ROOT / "packages" / "marquise-core" / "src" / "marquise"

FORBIDDEN_PREFIX = "marquise."
INNER_LAYER_THIRD_PARTY_ALLOWLIST = frozenset({"rapidfuzz"})


def _extract_imports_from_file(filepath: Path) -> list[str]:
    """Extract all imported module names from a Python file using AST."""
    source = filepath.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(filepath))

    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.level == 0:
                imports.append(node.module)
    return imports


def _scan_directory_for_forbidden_imports(directory: Path) -> list[str]:
    """Scan .py files under directory for forbidden marquise imports.

    Args:
        directory: The directory to scan (e.g. apps/).

    Returns:
        A list of human-readable violation descriptions.
    """
    details: list[str] = []
    for py_file in directory.rglob("*.py"):
        rel = py_file.relative_to(directory)
        imports = _extract_imports_from_file(py_file)
        for mod in imports:
            if mod.startswith(FORBIDDEN_PREFIX):
                details.append(f"  {rel}: imports '{mod}'")
                break
    return details


def _scan_directory_for_third_party_imports(
    directory: Path, allowed: frozenset[str]
) -> list[str]:
    """Scan .py files for third-party top-level imports outside ``allowed``.

    Args:
        directory: The layer directory to scan.
        allowed: Top-level package names the layer may import.

    Returns:
        A list of human-readable violation descriptions.
    """
    permitted = sys.stdlib_module_names | allowed | {"marquise"}
    details: list[str] = []
    for py_file in directory.rglob("*.py"):
        rel = py_file.relative_to(directory)
        for mod in _extract_imports_from_file(py_file):
            if mod.split(".")[0] not in permitted:
                details.append(f"  {rel}: imports '{mod}'")
    return details


# ------------------------------------------------------------------
# Tests
# ------------------------------------------------------------------


def test_apps_has_no_forbidden_imports() -> None:
    """Verify no file under apps/ imports from marquise private internals."""
    details = _scan_directory_for_forbidden_imports(APPS_DIR)
    assert not details, "Forbidden imports found in apps/:\n" + "\n".join(details)


def test_scanner_catches_forbidden_import(tmp_path: Path) -> None:
    """Verify the AST scanner catches a deliberate deep import."""
    violating_dir = tmp_path / "apps"
    violating_dir.mkdir()
    (violating_dir / "bad_app.py").write_text(
        textwrap.dedent("""\
            from marquise.bootstrap import create_factory_session
        """)
    )

    details = _scan_directory_for_forbidden_imports(violating_dir)
    assert len(details) > 0, "Expected scanner to catch the forbidden import"
    assert any("bad_app.py" in d for d in details)
    assert any("marquise.bootstrap" in d for d in details)


def test_scanner_allows_public_surface_imports(tmp_path: Path) -> None:
    """Verify imports from the public marquise surface are NOT flagged."""
    clean_dir = tmp_path / "apps"
    clean_dir.mkdir()
    (clean_dir / "good_app.py").write_text(
        textwrap.dedent("""\
            from marquise import MarquiseFactory, create_factory_session
            from marquise import ListCinemasQuery
        """)
    )

    details = _scan_directory_for_forbidden_imports(clean_dir)
    assert not details, f"Public surface imports should be allowed, but got: {details}"


def test_interface_adapters_does_not_import_asyncpg() -> None:
    """Verify interface_adapters reaches the database only through gateways."""
    details = _scan_directory_for_third_party_imports(
        CORE_SRC / "interface_adapters", frozenset({"asyncpg"})
    )
    asyncpg_imports = [d for d in details if "'asyncpg" in d]
    assert not asyncpg_imports, "asyncpg imported in interface_adapters:\n" + "\n".join(
        asyncpg_imports
    )


def test_domain_and_application_import_only_allowlisted_third_party() -> None:
    """Verify domain and application import no third-party package but rapidfuzz."""
    details = [
        f"{layer}{detail}"
        for layer in ("domain", "application")
        for detail in _scan_directory_for_third_party_imports(
            CORE_SRC / layer, INNER_LAYER_THIRD_PARTY_ALLOWLIST
        )
    ]
    assert not details, "Third-party imports in inner layers:\n" + "\n".join(details)


def test_third_party_scanner_catches_unlisted_package(tmp_path: Path) -> None:
    """Verify the scanner flags third-party imports, not stdlib or relative ones."""
    (tmp_path / "bad.py").write_text("import asyncpg\nimport os\nfrom . import x\n")
    (tmp_path / "ok.py").write_text("from rapidfuzz.distance import Levenshtein\n")

    details = _scan_directory_for_third_party_imports(
        tmp_path, frozenset({"rapidfuzz"})
    )

    assert len(details) == 1
    assert "bad.py" in details[0] and "asyncpg" in details[0]
