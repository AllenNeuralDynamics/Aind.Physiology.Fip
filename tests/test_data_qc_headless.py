"""The QC runs headless: no QC module may import matplotlib.pyplot."""

import ast
import pathlib

import aind_physiology_fip

PACKAGE = pathlib.Path(aind_physiology_fip.__file__).parent
QC_MODULES = ["data_qc.py", "data_qc_helpers.py"]


def _imports_pyplot(path: pathlib.Path) -> bool:
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import) and any(alias.name == "matplotlib.pyplot" for alias in node.names):
            return True
        if isinstance(node, ast.ImportFrom) and (
            node.module == "matplotlib.pyplot"
            or (node.module == "matplotlib" and any(alias.name == "pyplot" for alias in node.names))
        ):
            return True
    return False


def test_qc_does_not_import_pyplot():
    offenders = [name for name in QC_MODULES if _imports_pyplot(PACKAGE / name)]
    assert not offenders, f"Build figures with matplotlib.figure.Figure, not pyplot: {offenders}"
