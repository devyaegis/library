"""Covers: the first page of PDFs and ebooks, rendered once in the background and kept on disk."""
import hashlib
import queue

from PySide6.QtCore import QThread, Signal

from . import config

RENDERABLE = {"pdf", "xps", "epub", "mobi", "azw3", "fb2", "cbz"}
WIDTH = 360   # pixels; enough for the large preview


def cover_file(path, mtime):
    h = hashlib.sha1(f"{path}|{int(mtime)}".encode("utf-8")).hexdigest()[:20]
    return config.CACHE_DIR / f"{h}.png"


class CoverWorker(QThread):
    """One thread renders covers in turn (PyMuPDF is not safe to use from several threads at once).
    The most recently asked-for cover goes first, so what's on screen fills in before what was scrolled past."""
    ready = Signal(str)
    failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.jobs = queue.LifoQueue()
        self.pending = set()
        config.CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def request(self, path, mtime):
        if path not in self.pending:
            self.pending.add(path)
            self.jobs.put((path, mtime))

    def run(self):
        import pymupdf
        pymupdf.TOOLS.mupdf_display_errors(False)
        while True:
            path, mtime = self.jobs.get()
            if path is None:
                return
            out = cover_file(path, mtime)
            try:
                if not out.exists():
                    with pymupdf.open(path) as doc:
                        page = doc[0]
                        zoom = WIDTH / max(1, page.rect.width)
                        page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).save(str(out))
                self.ready.emit(path)
            except Exception:
                self.failed.emit(path)
            finally:
                self.pending.discard(path)

    def stop(self):
        self.jobs.put((None, 0))
        self.wait(3000)
