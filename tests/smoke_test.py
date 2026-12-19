"""Indexes a few made-up files and checks shelves, kinds and search. Run: python tests/smoke_test.py"""
import os, pathlib, sys, tempfile, zipfile

root = pathlib.Path(tempfile.mkdtemp(prefix="library-test-"))
os.environ["LIBRARY_HOME"] = str(root / "home")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from library import index  # noqa: E402

docs = root / "Docs"
(docs / "Work" / "Reports").mkdir(parents=True)
(docs / "Vault" / ".obsidian").mkdir(parents=True)
(docs / "Code" / ".git").mkdir(parents=True)
(docs / "node_modules").mkdir()
(docs / "Vault" / "Jeepney fares.md").write_text("---\ntags: x\n---\n# Jeepney fares\nThe minimum fare went up in Metro Manila.\n", encoding="utf-8")
(docs / "Vault" / "Drawing.md").write_text("---\nexcalidraw-plugin: parsed\n---\n", encoding="utf-8")
(docs / "Code" / "README.md").write_text("# Code readme\n", encoding="utf-8")
(docs / "node_modules" / "skip.pdf").write_bytes(b"x")
(docs / "Work" / "Reports" / "budget.csv").write_text("item,amount\nrice,900\n", encoding="utf-8")
with zipfile.ZipFile(docs / "Work" / "letter.docx", "w") as z:
    z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Dear landlord, about the deposit</w:t></w:r></w:p></w:body></w:document>")
try:
    import pymupdf
    d = pymupdf.open(); d.new_page().insert_text((72, 72), "Thinking in Systems, a primer"); d.save(docs / "Work" / "systems.pdf")
    has_pdf = True
except ImportError:
    has_pdf = False

cfg = {"sources": [str(docs)], "books": [], "exclude": [".*", "node_modules"], "skip_code_notes": True}
con = index.connect()
changed, removed = index.scan(con, cfg)
rows = {r["name"]: dict(r) for r in index.query(con)}
assert "README.md" not in rows, "notes inside code projects are left out"
assert "Drawing.md" not in rows and "skip.pdf" not in rows
assert rows["Jeepney fares.md"]["kind"] == "Note" and rows["Jeepney fares.md"]["vault"] == "Vault"
assert rows["Jeepney fares.md"]["excerpt"].startswith("The minimum fare"), rows["Jeepney fares.md"]["excerpt"]
assert rows["letter.docx"]["kind"] == "Document" and rows["budget.csv"]["kind"] == "Spreadsheet"
assert [r["name"] for r in index.query(con, text="deposit")] == ["letter.docx"]
assert [r["name"] for r in index.query(con, text="fare")] == ["Jeepney fares.md"]
assert [r["name"] for r in index.query(con, place=("vault", "Vault"))] == ["Jeepney fares.md"]
assert {r["name"] for r in index.query(con, place=("source", str(docs.resolve()), "Work", ""))} >= {"letter.docx", "budget.csv"}
if has_pdf:
    assert rows["systems.pdf"]["pages"] == 1 and index.query(con, text="primer")[0]["name"] == "systems.pdf"
assert index.scan(con, cfg) == (0, 0), "a second scan finds nothing new"
(docs / "Work" / "letter.docx").unlink()
assert index.scan(con, cfg) == (0, 1)
print(f"ok: {changed} files indexed, search, shelves and rescans work" + ("" if has_pdf else " (PDF check skipped: no PyMuPDF)"))
