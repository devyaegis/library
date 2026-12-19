"""Where Library keeps its settings, index and covers, and what it looks at."""
import json
import os
import sys
from pathlib import Path

APP = "library"


def _xdg(var, fallback):
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "Library-app"
    return Path(os.environ.get(var) or Path.home() / fallback) / APP


CONFIG_DIR = Path(os.environ.get("LIBRARY_HOME") or _xdg("XDG_CONFIG_HOME", ".config"))
DATA_DIR = Path(os.environ.get("LIBRARY_HOME") or _xdg("XDG_DATA_HOME", ".local/share"))
CACHE_DIR = Path(os.environ.get("LIBRARY_HOME") or _xdg("XDG_CACHE_HOME", ".cache")) / "covers"
CONFIG_FILE = CONFIG_DIR / "config.json"
DB_FILE = DATA_DIR / "index.db"

def _default_sources():
    """~/Personal if you keep one, otherwise ~/Documents."""
    found = [p for p in ("~/Personal", "~/Documents") if Path(os.path.expanduser(p)).is_dir()]
    return found[:1] or ["~/Documents"]


DEFAULTS = {
    # Folders to show. Each one's subfolders become shelves in the sidebar.
    "sources": _default_sources(),
    # Extra folders whose PDFs count as books. PDFs in any folder named "Books" always do, and so do ebooks.
    "books": [],
    # Folder names to leave out entirely (* works as a wildcard).
    "exclude": [".*", "node_modules", "__pycache__", "venv", ".venv", "site-packages", "_clones", "_Duplicates*",
                "dist", "build", "target", ".trash"],
    # Inside code projects (folders with .git that aren't Obsidian vaults), skip notes and text files.
    "skip_code_notes": True,
    # The app PDFs open in: "auto" (Kulo, then Folio, whichever is installed), a program name or path, or "" for
    # the system default.
    "pdf_app": "auto",
    "notes_in_obsidian": True,
}


def load():
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return cfg


def save(cfg):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


# Where "auto" looks for a PDF app, in order: Kulo from the Adobo Suite (on the PATH, or its launcher in a
# checkout of the suite in one of the usual places), then Folio.
_KULO = "kulo.bat" if sys.platform == "win32" else "kulo.sh"
PDF_APPS = ["kulo"] + [f"{base}/Adobo-Suite/{_KULO}" for base in ("~", "~/Projects", "~/Personal/Projects", "~/src")] + ["folio"]


def pdf_app(cfg):
    """(name, program) for the PDF app to use, or None for the system default."""
    import shutil
    choice = (cfg.get("pdf_app") or "").strip()
    if not choice:
        return None
    if choice == "folio" and not shutil.which("folio"):
        choice = "auto"                                  # older settings files said "folio"
    for c in (PDF_APPS if choice == "auto" else [choice]):
        prog = shutil.which(c) or (str(expand(c)) if expand(c).is_file() else None)
        if prog:
            name = Path(prog).stem.split("-")[0]
            return name[:1].upper() + name[1:], prog
    return None


def expand(p):
    return Path(os.path.expanduser(p)).resolve()
