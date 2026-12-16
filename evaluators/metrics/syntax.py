"""Syntax correctness with v4 as the uniform default.

Keep the current empty-output and JSX handling. The parser and Node checks
determine the score. Export names are diagnostics because computed names
can be invisible to static analysis even when the program runs correctly.
The optional v7 rule also requires the statically resolved export surface.
"""
import subprocess
import tempfile
from pathlib import Path

from evallib import jsast, nodeenv


def evaluate(candidate_code, reference_code=None, cfg=None, *, rule="v4", module_format="esm"):
    cfg = cfg or {}
    if rule not in ("v4", "v7"):
        raise ValueError("unknown Syntax rule %r" % rule)
    if module_format not in ("esm", "cjs"):
        raise ValueError("unknown Syntax module format %r" % module_format)
    if rule == "v7" and (reference_code is None or not cfg.get("require_export_surface", True)):
        raise ValueError("v7 Syntax requires a reference and export diagnostics")
    result = {
        "parses": False,
        "jsx": False,
        "node_check": None,
        "errors": [],
        "exports_expected": [],
        "exports_declared": [],
        "exports_missing": [],
        "score": 0,
    }
    if candidate_code is None or not candidate_code.strip():
        result["errors"] = [{"kind": "MISSING_OUTPUT",
                             "text": "the system returned no program"}]
        return result

    tree = jsast.parse(candidate_code)
    errors = jsast.syntax_errors(tree)
    result["errors"] = errors
    result["jsx"] = _has_jsx(tree)
    timeout = cfg.get("node_check_timeout_sec", 30)
    if result["jsx"]:
        # Node cannot parse JSX directly, and tree-sitter can report an ERROR
        # inside a valid JSX attribute. Validate the source with esbuild's JSX
        # parser and ask Node to check the transformed JavaScript instead.
        jsx_check = _jsx_check(candidate_code, timeout)
        result["parses"] = not errors or jsx_check is True
        if cfg.get("cross_check_with_node", True):
            result["node_check"] = jsx_check
    else:
        result["parses"] = not errors
        if cfg.get("cross_check_with_node", True):
            result["node_check"] = _node_check(candidate_code, timeout, module_format)

    declared = jsast.exported_names(tree)
    result["exports_declared"] = sorted(declared)
    if reference_code is not None and cfg.get("require_export_surface", True):
        expected = jsast.exported_names(jsast.parse(reference_code))
        result["exports_expected"] = sorted(expected)
        # An unresolved candidate may expose any name. For an unresolved
        # reference only the known names can be checked.
        required = expected - {"*"}
        result["exports_unresolved"] = "*" in expected
        missing = set() if "*" in declared else required - declared
        result["exports_missing"] = sorted(missing)

    parses_ok = result["parses"] and result["node_check"] is not False
    result["score"] = int(parses_ok and (rule == "v4" or not result["exports_missing"]))
    return result


def parser_accepts(code, tree=None, timeout=30):
    """Similarity eligibility: parseable JavaScript, including valid JSX."""
    tree = tree or jsast.parse(code)
    if not jsast.syntax_errors(tree):
        return True
    return _has_jsx(tree) and _jsx_check(code, timeout) is True


def _has_jsx(tree):
    return any(node.type in ("jsx_element", "jsx_self_closing_element", "jsx_fragment")
               for node in jsast.walk(tree.root_node))


def _jsx_check(code, timeout):
    """Use the pinned esbuild JSX loader, then check the emitted JavaScript."""
    try:
        compiler = nodeenv.esbuild_bin()
        converted = subprocess.run(
            [str(compiler), "--loader=jsx", "--format=esm", "--log-level=error"],
            input=code, capture_output=True, encoding="utf-8", timeout=timeout)
    except (nodeenv.ToolchainError, subprocess.TimeoutExpired, OSError):
        return None
    if converted.returncode != 0:
        return False
    path = None
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False,
                                         encoding="utf-8") as fh:
            fh.write(converted.stdout)
            path = Path(fh.name)
        valid, _ = nodeenv.node_check(path, timeout=timeout)
        return valid
    finally:
        if path is not None:
            path.unlink(missing_ok=True)


def _node_check(code, timeout, module_format="esm"):
    """Ask Node whether it would accept the program.

    JADeBench uses the existing .mjs check. The separate JsDeObsBench
    programs use CommonJS, which permits a top-level return.
    """
    tmp = None
    try:
        suffix = ".cjs" if module_format == "cjs" else ".mjs"
        with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False,
                                         encoding="utf-8") as fh:
            fh.write(code)
            tmp = Path(fh.name)
        ok, _detail = nodeenv.node_check(tmp, timeout=timeout)
        return ok
    except Exception:  # noqa: BLE001 — a missing Node must not fail the score
        return None
    finally:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass
