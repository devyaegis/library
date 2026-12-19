"""Finds documents, reads their text, and keeps a searchable index (SQLite with full-text search)."""
import fnmatch
import html
import os
import re
import sqlite3
import time
import zipfile
from pathlib import Path

from . import config

KINDS = {
    "pdf": "PDF", "xps": "PDF", "djvu": "PDF",
    "epub": "Book", "mobi": "Book", "azw3": "Book", "fb2": "Book", "cbz": "Book",
    "docx": "Document", "doc": "Document", "odt": "Document", "rtf": "Document", "pages": "Document",
    "xlsx": "Spreadsheet", "xls": "Spreadsheet", "ods": "Spreadsheet", "csv": "Spreadsheet", "numbers": "Spreadsheet",
    "pptx": "Slides", "ppt": "Slides", "odp": "Slides", "key": "Slides",
    "md": "Note", "txt": "Text",
}
FITZ = {"pdf", "xps", "epub", "mobi", "azw3", "fb2", "cbz"}
VERSION = 2                   # bump when what's read from files changes: everything is read again
TEXT_LIMIT = 150_000          # characters of text kept per document for search
PDF_PAGES = 40                # pages read per PDF for search

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (
    path TEXT PRIMARY KEY, name TEXT, title TEXT, ext TEXT, kind TEXT,
    source TEXT, shelf TEXT, folder TEXT, vault TEXT,
    size INTEGER, mtime REAL, added REAL, pages INTEGER, excerpt TEXT
);
CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(path UNINDEXED, title, body, tokenize = 'unicode61 remove_diacritics 2');
CREATE INDEX IF NOT EXISTS files_kind ON files(kind);
CREATE INDEX IF NOT EXISTS files_shelf ON files(source, shelf);
"""


def connect(path=None):
    p = Path(path or config.DB_FILE)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    if con.execute("PRAGMA user_version").fetchone()[0] < VERSION:
        con.execute("UPDATE files SET mtime = 0")          # forces a fresh read on the next scan
        con.execute(f"PRAGMA user_version = {VERSION}")
        con.commit()
    return con


# ---------- reading documents ----------
def _strip_xml(raw):
    text = re.sub(r"<(w:p|a:p|text:p|text:h|row)[ >/]", "\n<", raw)
    text = re.sub(r"<w:tab/>|<text:tab/>", " ", text)
    return html.unescape(re.sub(r"<[^>]+>", "", text))


def _office_text(path, ext):
    names = {"docx": ["word/document.xml"], "xlsx": ["xl/sharedStrings.xml"],
             "odt": ["content.xml"], "ods": ["content.xml"], "odp": ["content.xml"]}
    with zipfile.ZipFile(path) as z:
        if ext == "pptx":
            parts = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
                           key=lambda n: int(re.search(r"\d+", n.rsplit("/", 1)[1]).group()))
        else:
            parts = [n for n in names.get(ext, []) if n in z.namelist()]
        out, total = [], 0
        for n in parts:
            t = _strip_xml(z.read(n).decode("utf-8", "replace"))
            out.append(t); total += len(t)
            if total > TEXT_LIMIT:
                break
        title = ""
        if "docProps/core.xml" in z.namelist():
            m = re.search(r"<dc:title>([^<]+)</dc:title>", z.read("docProps/core.xml").decode("utf-8", "replace"))
            title = html.unescape(m.group(1)).strip() if m else ""
        pages = len(parts) if ext == "pptx" else None
        return "\n".join(out), title, pages


def _fitz_text(path):
    import pymupdf
    with pymupdf.open(path) as doc:
        meta_title = (doc.metadata or {}).get("title", "") or ""
        out, total = [], 0
        for i, page in enumerate(doc):
            if i >= PDF_PAGES or total > TEXT_LIMIT:
                break
            t = page.get_text()
            out.append(t); total += len(t)
        return "\n".join(out), meta_title, doc.page_count


def _plain_text(path):
    with open(path, "rb") as f:
        raw = f.read(TEXT_LIMIT)
    return raw.decode("utf-8", "replace")


def good_title(meta, filename):
    """Prefer the document's own title unless it is clearly junk ("Microsoft Word - x.doc", "untitled")."""
    m = (meta or "").strip()
    if len(m) < 4 or len(m) > 160 or re.search(r"^(untitled|microsoft|document\d*$|slide \d|title$)|\.(docx?|pdf|indd|pptx?)$|^[\W\d_]+$", m, re.I):
        stem = Path(filename).stem
        return re.sub(r"\s+", " ", stem.replace("_", " ")).strip() or filename
    return m


def read_document(path, ext):
    """(title, text, pages) for one file. Never raises: an unreadable file just has no text."""
    name = os.path.basename(path)
    text, meta, pages = "", "", None
    try:
        if ext in FITZ:
            text, meta, pages = _fitz_text(path)
        elif ext in ("docx", "xlsx", "pptx", "odt", "ods", "odp"):
            text, meta, pages = _office_text(path, ext)
        elif ext in ("md", "txt", "csv"):
            text = _plain_text(path)
            if ext == "md":
                text = re.sub(r"\A\ufeff?---\r?\n.*?\r?\n---\r?\n", "", text, flags=re.S)          # front matter
                h = re.search(r"^#\s+(.+)$", text, re.M)
                meta = h.group(1).strip() if h else ""
        elif ext == "rtf":
            text = re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", _plain_text(path))
    except Exception:
        pass
    text = re.sub(r"[ \t\r\f\v]+", " ", text or "")
    text = re.sub(r"\n\s*\n+", "\n", text).strip()
    return good_title(meta, name), text, pages


def excerpt(text, title):
    t = re.sub(r"[#*_>`\[\]|]+", " ", text)
    t = re.sub(r"\s+", " ", t).strip()
    if t.lower().startswith(title.lower()):
        t = t[len(title):].strip(" :-—")
    return t[:320]


# ---------- finding documents ----------
def _excluded(name, patterns):
    return any(fnmatch.fnmatch(name, p) for p in patterns)


def walk(cfg):
    """Yield (path, ext, source, shelf, folder, vault, in_code) for every document under the sources."""
    seen_roots = set()
    for src in cfg["sources"]:
        root = config.expand(src)
        if not root.is_dir() or root in seen_roots:
            continue
        seen_roots.add(root)
        for dirpath, dirs, files in os.walk(root):
            d = Path(dirpath)
            dirs[:] = sorted(x for x in dirs if not _excluded(x, cfg["exclude"]))
            yield ("dir", d, None)
            for f in files:
                ext = f.rsplit(".", 1)[-1].lower() if "." in f else ""
                if ext in KINDS and not f.startswith(("~$", ".")) and not f.endswith(".excalidraw.md"):
                    yield ("file", d / f, (root, ext))


def _is_drawing(path):
    """Excalidraw drawings are stored as .md files; they aren't notes."""
    try:
        with open(path, "rb") as f:
            return b"excalidraw-plugin" in f.read(600)
    except OSError:
        return False


def _context(path, root, vault_roots, code_roots):
    rel = path.relative_to(root)
    parts = rel.parts[:-1]
    shelf = parts[0] if parts else ""
    vault = max((v for v in vault_roots if v in path.parents), key=lambda v: len(v.parts), default=None)   # the closest vault
    code = max((c for c in code_roots if c in path.parents), key=lambda c: len(c.parts), default=None)
    return shelf, str(Path(*parts)) if parts else "", vault, code


def scan(con, cfg, progress=None, stop=lambda: False):
    """Bring the index up to date. Returns (added_or_changed, removed)."""
    books = [config.expand(b) for b in cfg.get("books", [])]
    found, todo = {}, []
    vault_roots, code_roots = [], []
    for kind, p, extra in walk(cfg):
        if stop():
            return 0, 0
        if kind == "dir":
            if (p / ".obsidian").is_dir():
                vault_roots.append(p)
            elif (p / ".git").exists() and not any(v in p.parents or v == p for v in vault_roots):
                code_roots.append(p)
            continue
        root, ext = extra
        try:
            st = p.stat()
        except OSError:
            continue
        shelf, folder, vault, code = _context(p, root, vault_roots, code_roots)
        if code and ext in ("md", "txt") and cfg.get("skip_code_notes", True):
            continue
        if ext == "md" and _is_drawing(p):
            continue
        kind_ = KINDS[ext]
        if kind_ == "PDF" and (any(b in p.parents for b in books) or any(x.lower() == "books" for x in p.parts[:-1])):
            kind_ = "Book"
        if ext == "md" and not vault:
            kind_ = "Text"
        found[str(p)] = dict(path=str(p), name=p.name, ext=ext, kind=kind_, source=str(root), shelf=shelf,
                             folder=folder, vault=vault.name if vault else "", size=st.st_size, mtime=st.st_mtime)
    known = {r["path"]: (r["mtime"], r["size"], r["kind"], r["vault"]) for r in con.execute("SELECT path, mtime, size, kind, vault FROM files")}
    for path, f in found.items():
        k = known.get(path)
        if not k or abs(k[0] - f["mtime"]) > 1 or k[1] != f["size"] or k[2] != f["kind"] or k[3] != f["vault"]:
            todo.append(f)
    gone = [p for p in known if p not in found]
    for p in gone:
        con.execute("DELETE FROM files WHERE path=?", (p,))
        con.execute("DELETE FROM fts WHERE path=?", (p,))
    con.commit()
    now = time.time()
    for n, f in enumerate(todo, 1):
        if stop():
            break
        title, text, pages = read_document(f["path"], f["ext"])
        added = con.execute("SELECT added FROM files WHERE path=?", (f["path"],)).fetchone()
        con.execute("INSERT OR REPLACE INTO files VALUES (:path,:name,:title,:ext,:kind,:source,:shelf,:folder,:vault,"
                    ":size,:mtime,:added,:pages,:excerpt)",
                    {**f, "title": title, "pages": pages, "excerpt": excerpt(text, title),
                     "added": added["added"] if added else now})
        con.execute("DELETE FROM fts WHERE path=?", (f["path"],))
        con.execute("INSERT INTO fts(path, title, body) VALUES (?,?,?)", (f["path"], title + " " + f["name"], text))
        if n % 25 == 0:
            con.commit()
        if progress:
            progress(n, len(todo), f["name"])
    con.commit()
    return len(todo), len(gone)


# ---------- asking the index ----------
SHELVES = {
    "all": ("", ()),
    "recent": ("mtime > ?", lambda: (time.time() - 30 * 86400,)),
    "Book": ("kind = 'Book'", ()), "Note": ("kind = 'Note'", ()), "PDF": ("kind = 'PDF'", ()),
    "Document": ("kind IN ('Document', 'Text')", ()), "Spreadsheet": ("kind = 'Spreadsheet'", ()), "Slides": ("kind = 'Slides'", ()),
}
SORTS = {"changed": "f.mtime DESC", "added": "f.added DESC, f.mtime DESC", "title": "f.title COLLATE NOCASE",
         "size": "f.size DESC", "kind": "f.kind, f.title COLLATE NOCASE"}


def fts_query(text):
    words = re.findall(r"\w+", text, re.U)
    return " ".join(f'"{w}"*' for w in words)


def query(con, shelf="all", place=None, text="", sort="changed", limit=5000):
    """Rows for the grid. place: ("source", source, shelf, folder) narrows to a folder or ("vault", name)."""
    where, args = [], []
    cond = SHELVES.get(shelf)
    if cond and cond[0]:
        where.append(cond[0]); args += list(cond[1]() if callable(cond[1]) else cond[1])
    if place:
        if place[0] == "vault":
            where.append("f.vault = ?"); args.append(place[1])
        else:
            _, source, shelf_, folder = place
            where.append("f.source = ?"); args.append(source)
            if folder:
                where.append("(f.folder = ? OR f.folder LIKE ?)"); args += [folder, folder.rstrip("/\\") + os.sep + "%"]
            elif shelf_ is not None:
                where.append("f.shelf = ?"); args.append(shelf_)
    q = fts_query(text) if text.strip() else ""
    sql_where = (" AND " + " AND ".join(where)) if where else ""
    if q:
        sql = ("SELECT f.*, snippet(fts, 2, '\x01', '\x02', ' … ', 18) AS snip FROM fts JOIN files f ON f.path = fts.path "
               f"WHERE fts MATCH ?{sql_where} ORDER BY bm25(fts, 0, 8.0, 1.0) LIMIT ?")
        try:
            return con.execute(sql, [q] + args + [limit]).fetchall()
        except sqlite3.OperationalError:
            return []
    sql = f"SELECT f.*, '' AS snip FROM files f WHERE 1=1{sql_where} ORDER BY {SORTS.get(sort, SORTS['changed'])} LIMIT ?"
    return con.execute(sql, args + [limit]).fetchall()


def counts(con):
    """Numbers for the sidebar: per shelf type, per folder (two levels deep), per vault."""
    c = {k: con.execute(f"SELECT COUNT(*) FROM files f {'WHERE ' + v[0] if v[0] else ''}",
                        list(v[1]() if callable(v[1]) else v[1])).fetchone()[0] for k, v in SHELVES.items()}
    tree = {}   # source -> {shelf: [count, {subfolder: count}]}
    for r in con.execute("SELECT source, folder, COUNT(*) n FROM files GROUP BY source, folder"):
        parts = Path(r["folder"]).parts if r["folder"] else ()
        node = tree.setdefault(r["source"], {}).setdefault(parts[0] if parts else "", [0, {}])
        node[0] += r["n"]
        if len(parts) > 1:
            node[1][parts[1]] = node[1].get(parts[1], 0) + r["n"]
    vaults = con.execute("SELECT vault, COUNT(*) n FROM files WHERE vault != '' GROUP BY vault ORDER BY vault COLLATE NOCASE").fetchall()
    return c, tree, vaults
