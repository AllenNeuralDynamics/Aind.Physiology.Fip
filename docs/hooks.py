"""MkDocs build hooks for generating dynamic assets."""

import logging
import shutil
from pathlib import Path

log = logging.getLogger("mkdocs.hooks")

REPO_ROOT = Path(__file__).parent.parent
ASSETS_DIR = REPO_ROOT / "docs" / "assets"


def on_pre_build(**kwargs) -> None:
    """Generate assets before MkDocs build."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    _copy_readme()
    _copy_readme_assets()
    _copy_schemas()
    _generate_dataset_html()


def _copy_schemas() -> None:
    schema_src = REPO_ROOT / "schema"
    schema_dst = REPO_ROOT / "docs" / "schema"
    if schema_src.exists():
        shutil.copytree(schema_src, schema_dst, dirs_exist_ok=True)
        log.info("Copied schema/ → docs/schema/")
    else:
        log.warning("schema/ directory not found, skipping schema copy")


def _copy_readme() -> None:
    readme = REPO_ROOT / "README.md"
    index = REPO_ROOT / "docs" / "index.md"
    if readme.exists():
        shutil.copy(readme, index)
        log.info("Copied README.md → docs/index.md")
    else:
        log.warning("README.md not found, skipping index copy")


def _copy_readme_assets() -> None:
    # README.md references images via paths relative to the repo root (e.g. assets/images/...).
    # Mirror that same layout under docs/ so the copied docs/index.md resolves them correctly.
    assets_src = REPO_ROOT / "assets"
    assets_dst = ASSETS_DIR
    if assets_src.exists():
        shutil.copytree(assets_src, assets_dst, dirs_exist_ok=True)
        log.info("Copied assets/ → docs/assets/")
    else:
        log.warning("assets/ directory not found, skipping README asset copy")


def _generate_dataset_html() -> None:
    try:
        from aind_physiology_fip.data_contract import FipDataset
        from contraqctor.contract import describe_contract
        from contraqctor.contract.render import to_html

        html = to_html(describe_contract(FipDataset))
        # The fragment's CSS is already scoped to its own container.
        fragment = f'<div class="dataset-tree">\n{html}\n</div>\n'

        out = ASSETS_DIR / "dataset_fragment.html"
        out.write_text(fragment, encoding="utf-8")
        log.info(f"Generated dataset_fragment.html → {out}")
    except Exception as e:  # noqa: BLE001
        log.warning(f"Skipping dataset HTML generation: {e}")
