"""Library: every document you have, on one set of shelves."""
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import (QAbstractTableModel, QModelIndex, QSettings, QSize, Qt, QThread, QTimer, QUrl, Signal,
                            QRect, QRectF, QPointF, QEvent)
from PySide6.QtGui import (QAction, QColor, QDesktopServices, QFont, QFontMetrics, QGuiApplication, QIcon, QKeySequence,
                           QPainter, QPainterPath, QPalette, QPen, QPixmap, QTextOption)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QComboBox, QDialog, QDialogButtonBox,
                               QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListView,
                               QListWidget, QMainWindow, QPushButton, QScrollArea, QSizePolicy, QSlider, QSplitter,
                               QStackedWidget, QStyle, QStyledItemDelegate, QToolButton, QTreeView, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget, QCheckBox, QMenu)

from . import config, index
from .covers import RENDERABLE, CoverWorker, cover_file

# One colour per kind, used for the spine of drawn covers and small labels.
KIND_COLORS = {"PDF": "#b5432f", "Book": "#8a5a2b", "Document": "#2f63a0", "Text": "#6b7280",
               "Spreadsheet": "#2b8052", "Slides": "#c0652a", "Note": "#7254b8"}
SHELF_NAMES = [("all", "All documents"), ("recent", "Changed this month"), ("Book", "Books"), ("Note", "Notes"),
               ("PDF", "PDFs"), ("Document", "Documents"), ("Spreadsheet", "Spreadsheets"), ("Slides", "Slides")]
SORT_NAMES = [("changed", "Last changed"), ("added", "Recently added"), ("title", "Title"), ("kind", "Kind"), ("size", "Size")]
COLUMNS = ["Title", "Kind", "Folder", "Changed", "Size"]
SERIF = "Noto Serif, Source Serif 4, Georgia, serif"


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024


def human_date(ts):
    d = dt.datetime.fromtimestamp(ts)
    today = dt.date.today()
    if d.date() == today:
        return f"Today {d:%H:%M}"
    if d.date() == today - dt.timedelta(days=1):
        return "Yesterday"
    return f"{d.day} {d:%b %Y}" if d.year != today.year else f"{d.day} {d:%b}"


def is_dark(widget):
    return widget.palette().color(QPalette.Window).lightness() < 128


def serif(size, weight=QFont.Medium):
    f = QFont()
    f.setFamilies([x.strip() for x in SERIF.split(",")])
    f.setPointSizeF(size)
    f.setWeight(weight)
    return f


def tilde(path):
    """A path as people read it: ~/Documents/... instead of the full home folder."""
    p, home = Path(path).as_posix(), Path.home().as_posix()
    return "~" + p[len(home):] if p == home or p.startswith(home + "/") else p


def plain_snip(snip):
    """A search snippet without Markdown marks or the match markers, on one line."""
    s = re.sub(r"(^|\s)[#>*_`]+", r"\1", snip or "").replace("\x01", "").replace("\x02", "")
    return re.sub(r"\s+", " ", s).strip()


UI_FONTS = ["Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "Cantarell", "Helvetica Neue", "Arial"]
WIDE = 1200          # below this the Details panel folds away (the toolbar button brings it back)


def tokens(dark):
    """The colours: warm paper and ink, hairlines, one blue for what you act on (Notion/Apple-style restraint)."""
    if dark:
        return dict(canvas="#191919", side="#202020", raised="#262626", hover="#2c2c2c", line="#2f2f2f", field="#5a5a58",
                    ink="#ebebea", ink2="#c9c8c4", muted="#9b9a97", accent="#4ea1f3", on_accent="#0b1724", select="#2f2f2f")
    return dict(canvas="#ffffff", side="#f7f6f3", raised="#ffffff", hover="#efeeeb", line="#e5e3df", field="#a8a5a0",
                ink="#1f1e1b", ink2="#37352f", muted="#6b6a64", accent="#0b6bcb", on_accent="#ffffff", select="#e9e7e2")


def stylesheet(t):
    return f"""
    QMainWindow, QWidget#Centre, QStackedWidget, QListView, QTreeView#Table {{ background: {t['canvas']}; color: {t['ink']}; }}
    QWidget#Sidebar {{ background: {t['side']}; border-right: 1px solid {t['line']}; }}
    QTreeWidget#Side {{ background: transparent; border: 0; outline: 0; color: {t['ink2']}; }}
    QTreeWidget#Side {{ show-decoration-selected: 1; }}
    QTreeWidget#Side::item {{ padding: 4px 4px; border: 0; }}
    QTreeWidget#Side::item:hover {{ background: {t['hover']}; }}
    QTreeWidget#Side::item:selected {{ background: {t['select']}; color: {t['ink']}; }}
    QWidget#Details {{ background: {t['canvas']}; border-left: 1px solid {t['line']}; }}
    QWidget#Toolbar {{ background: {t['canvas']}; }}
    QLabel#Heading {{ color: {t['ink']}; }}
    QLabel#Sub, QLabel#Muted {{ color: {t['muted']}; }}
    QLineEdit, QComboBox {{ background: {t['raised']}; color: {t['ink']}; border: 1px solid {t['field']}; border-radius: 6px;
        padding: 4px 8px; min-height: 22px; selection-background-color: {t['accent']}; selection-color: {t['on_accent']}; }}
    QLineEdit:focus, QComboBox:focus {{ border: 2px solid {t['accent']}; padding: 3px 7px; }}
    QComboBox::drop-down {{ border: 0; width: 18px; }}
    QComboBox QAbstractItemView {{ background: {t['raised']}; color: {t['ink']}; border: 1px solid {t['line']};
        selection-background-color: {t['select']}; selection-color: {t['ink']}; }}
    QPushButton, QToolButton {{ background: {t['raised']}; color: {t['ink2']}; border: 1px solid {t['line']}; border-radius: 6px;
        padding: 5px 12px; min-height: 18px; }}
    QPushButton:hover, QToolButton:hover {{ background: {t['hover']}; }}
    QPushButton:focus, QToolButton:focus {{ border: 2px solid {t['accent']}; padding: 4px 11px; }}
    QPushButton#Primary {{ background: {t['accent']}; color: {t['on_accent']}; border: 1px solid {t['accent']}; font-weight: 600; }}
    QPushButton#Primary:hover {{ background: {t['accent']}; border-color: {t['ink2']}; }}
    QPushButton#Quiet {{ background: transparent; border: 0; color: {t['muted']}; padding: 5px 8px; text-align: left; }}
    QPushButton#Quiet:hover {{ color: {t['ink']}; background: {t['hover']}; }}
    QToolButton#Seg {{ border-radius: 0; padding: 5px 10px; margin: 0; }}
    QToolButton#SegFirst {{ border-top-right-radius: 0; border-bottom-right-radius: 0; padding: 5px 10px; }}
    QToolButton#SegLast {{ border-top-left-radius: 0; border-bottom-left-radius: 0; border-left: 0; padding: 5px 10px; }}
    QToolButton#SegFirst:checked, QToolButton#SegLast:checked, QToolButton#Toggle:checked {{ background: {t['select']}; color: {t['ink']}; font-weight: 600; }}
    QToolButton::menu-indicator {{ image: none; width: 0; }}
    QSlider::groove:horizontal {{ height: 4px; background: {t['line']}; border-radius: 2px; }}
    QSlider::sub-page:horizontal {{ background: {t['muted']}; border-radius: 2px; }}
    QSlider::handle:horizontal {{ background: {t['raised']}; border: 1px solid {t['field']}; width: 14px; margin: -6px 0; border-radius: 7px; }}
    QHeaderView::section {{ background: {t['canvas']}; color: {t['muted']}; border: 0; border-bottom: 1px solid {t['line']};
        padding: 6px 8px; font-weight: 600; }}
    QTreeView#Table {{ border: 0; alternate-background-color: {t['side']}; selection-background-color: {t['select']}; selection-color: {t['ink']}; }}
    QTreeView#Table::item {{ padding: 4px 8px; border: 0; }}
    QStatusBar {{ background: {t['side']}; color: {t['muted']}; border-top: 1px solid {t['line']}; }}
    QStatusBar QLabel {{ color: {t['muted']}; padding: 0 8px; }}
    QSplitter::handle {{ background: {t['line']}; }}
    QMenu {{ background: {t['raised']}; color: {t['ink']}; border: 1px solid {t['line']}; padding: 4px; }}
    QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: 4px; }}
    QMenu::item:selected {{ background: {t['select']}; }}
    QMenu::separator {{ height: 1px; background: {t['line']}; margin: 4px 8px; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {t['line']}; border-radius: 4px; min-height: 32px; margin: 2px; }}
    QScrollBar::handle:vertical:hover {{ background: {t['field']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """


# ---------- background indexing ----------
class Indexer(QThread):
    progress = Signal(int, int, str)
    done = Signal(int, int)

    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self._stop = False

    def run(self):
        con = index.connect()
        try:
            changed, removed = index.scan(con, self.cfg, lambda n, t, name: self.progress.emit(n, t, name), lambda: self._stop)
        finally:
            con.close()
        self.done.emit(changed, removed)

    def stop(self):
        self._stop = True
        self.wait(5000)


# ---------- the list of documents ----------
class DocModel(QAbstractTableModel):
    def __init__(self):
        super().__init__()
        self.rows = []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = [dict(r) for r in rows]
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return COLUMNS[section]

    def data(self, ix, role=Qt.DisplayRole):
        r = self.rows[ix.row()]
        if role == Qt.UserRole:
            return r
        if role == Qt.DisplayRole:
            c = ix.column()
            return [r["title"], r["kind"], Path(r["folder"]).as_posix() if r["folder"] else Path(r["source"]).name, human_date(r["mtime"]), human_size(r["size"])][c]
        if role == Qt.ToolTipRole:
            return tilde(r["path"])
        if role == Qt.TextAlignmentRole and ix.column() == 4:
            return int(Qt.AlignRight | Qt.AlignVCenter)

    def row_of(self, path):
        return next((i for i, r in enumerate(self.rows) if r["path"] == path), -1)


class CoverDelegate(QStyledItemDelegate):
    """Draws a cover with the title and a short line under it."""

    def __init__(self, view, covers):
        super().__init__(view)
        self.view, self.covers = view, covers
        self.cover_w = 150
        self.snippets = False       # while searching, each cover also shows the passage that matched
        self.cache = {}

    @property
    def cover_h(self):
        return int(self.cover_w * 4 / 3)

    @property
    def extra(self):
        return 36 if self.snippets else 0

    def sizeHint(self, option, ix):
        return QSize(self.cover_w + 28, self.cover_h + 78 + self.extra)

    def pixmap(self, r):
        if r["ext"] not in RENDERABLE:
            return None
        key = r["path"]
        if key in self.cache:
            return self.cache[key]
        f = cover_file(r["path"], r["mtime"])
        if f.exists():
            pm = QPixmap(str(f))
            if not pm.isNull():
                if len(self.cache) > 600:
                    self.cache.clear()
                self.cache[key] = pm
                return pm
        elif r["path"] not in self.covers.failed_paths:
            self.covers.worker.request(r["path"], r["mtime"])
        return None

    def paint(self, p, option, ix):
        r = ix.data(Qt.UserRole)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        rect = option.rect
        selected = option.state & QStyle.State_Selected
        dark = is_dark(self.view)
        pal = self.view.palette()
        x0 = rect.x() + (rect.width() - self.cover_w) // 2
        box = QRect(x0, rect.y() + 12, self.cover_w, self.cover_h)
        pm = self.pixmap(r)
        if pm:
            s = pm.size().scaled(box.size(), Qt.KeepAspectRatio)
            target = QRect(box.x() + (box.width() - s.width()) // 2, box.bottom() - s.height() + 1, s.width(), s.height())
        else:
            target = box
        # shadow, then the cover sitting on the same baseline as its neighbours
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 70 if dark else 38))
        p.drawRoundedRect(QRectF(target).adjusted(1, 3, 1, 4), 3, 3)
        if pm:
            path = QPainterPath(); path.addRoundedRect(QRectF(target), 3, 3)
            p.setClipPath(path); p.drawPixmap(target, pm); p.setClipping(False)
        else:
            draw_card(p, target, r, dark)
        if selected:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(pal.color(QPalette.Highlight), 3))
            p.drawRoundedRect(QRectF(target).adjusted(-4, -4, 4, 4), 6, 6)
        # title, two lines at most, and a quiet line of facts
        text_rect = QRect(rect.x() + 8, box.bottom() + 10, rect.width() - 16, 36)
        f = QFont(option.font); f.setWeight(QFont.DemiBold if selected else QFont.Medium)
        p.setFont(f)
        p.setPen(pal.color(QPalette.Text))
        fm = QFontMetrics(f)
        title = elide_lines(r["title"], fm, text_rect.width(), 2)
        p.drawText(text_rect, Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, title)
        f2 = QFont(option.font); f2.setPointSizeF(max(7.5, f.pointSizeF() - 1.5)); p.setFont(f2)
        c = pal.color(QPalette.Text); c.setAlphaF(0.55); p.setPen(c)
        meta = r["kind"] if r["kind"] != "Note" else (r["vault"] or "Note")
        if r.get("pages") and r["kind"] in ("PDF", "Book"):
            meta += f" · {r['pages']} pp"
        lines = fm.lineSpacing() * min(2, len(title.split("\n")))
        p.drawText(QRect(text_rect.x(), text_rect.y() + lines + 3, text_rect.width(), 18), Qt.AlignHCenter,
                   QFontMetrics(f2).elidedText(meta, Qt.ElideRight, text_rect.width()))
        if self.snippets and r.get("snip"):
            fm2 = QFontMetrics(f2)
            y = text_rect.y() + lines + 3 + fm2.lineSpacing() + 4
            c.setAlphaF(0.75); p.setPen(c)
            p.drawText(QRect(text_rect.x(), y, text_rect.width(), fm2.lineSpacing() * 2 + 2), Qt.AlignHCenter | Qt.TextWordWrap,
                       elide_lines("…" + plain_snip(r["snip"]).strip(" .…") + "…", fm2, text_rect.width(), 2))
        p.restore()


def _fit_words(text, fm, width):
    """Words, with any word too wide for a line broken after its hyphens, underscores or dots, or else anywhere."""
    out = []
    for w in text.split():
        while fm.horizontalAdvance(w) > width and len(w) > 1:
            cut = len(w)
            while cut > 1 and fm.horizontalAdvance(w[:cut]) > width:
                cut -= 1
            soft = max(w.rfind(ch, 0, cut) for ch in "-_.")
            cut = soft + 1 if soft > 0 else cut
            out.append(w[:cut]); w = w[cut:]
        out.append(w)
    return out


def elide_lines(text, fm, width, lines):
    words, out, cur = _fit_words(text, fm, width), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if fm.horizontalAdvance(trial) <= width or not cur:
            cur = trial
        else:
            out.append(cur); cur = w
            if len(out) == lines:
                break
    if len(out) < lines and cur:
        out.append(cur); cur = ""
    if len(out) == lines and (cur or len(" ".join(out)) < len(text)):
        rest = text[len(" ".join(out[:-1])):].strip() if lines > 1 else text
        out[-1] = fm.elidedText(rest, Qt.ElideRight, width)
    return "\n".join(fm.elidedText(l, Qt.ElideRight, width) for l in out)


def draw_card(p, rect, r, dark, big=False):
    """A cover for files without one: a page with a coloured spine, the title, and the first lines of the text."""
    accent = QColor(KIND_COLORS.get(r["kind"], "#6b7280"))
    paper = QColor("#26272d") if dark else QColor("#fbf9f4")
    ink = QColor("#ecebe6") if dark else QColor("#1d1f24")
    muted = QColor(ink); muted.setAlphaF(0.55)
    p.save()
    path = QPainterPath(); path.addRoundedRect(QRectF(rect), 3, 3)
    p.setClipPath(path)
    p.fillRect(rect, paper)
    spine = max(5, rect.width() // 26)
    p.fillRect(QRect(rect.x(), rect.y(), spine, rect.height()), accent)
    pad = rect.width() // 10
    inner = QRect(rect.x() + spine + pad - 2, rect.y() + pad, rect.width() - spine - 2 * pad + 2, rect.height() - 2 * pad)
    scale = rect.width() / 150
    lab = QFont(); lab.setFamilies(["IBM Plex Mono", "JetBrains Mono", "monospace"]); lab.setPointSizeF(6.5 * scale)
    lab.setWeight(QFont.DemiBold); lab.setLetterSpacing(QFont.PercentageSpacing, 112)
    p.setFont(lab); p.setPen(accent)
    p.drawText(inner, Qt.AlignLeft | Qt.AlignTop, r["ext"].upper())
    tf = serif(10.5 * scale, QFont.DemiBold)
    fm = QFontMetrics(tf)
    title = elide_lines(r["title"], fm, inner.width(), 4)
    p.setFont(tf); p.setPen(ink)
    ty = inner.y() + int(18 * scale)
    th = fm.lineSpacing() * len(title.split("\n"))
    p.drawText(QRect(inner.x(), ty, inner.width(), th + 4), Qt.AlignLeft | Qt.TextWordWrap, title)
    if r.get("excerpt"):
        ef = QFont(); ef.setPointSizeF(6.4 * scale)
        p.setFont(ef); p.setPen(muted)
        ey = ty + th + int(10 * scale)
        er = QRect(inner.x(), ey, inner.width(), inner.bottom() - ey - int(14 * scale))
        if er.height() > 12:
            efm = QFontMetrics(ef)
            n = max(1, er.height() // efm.lineSpacing())
            p.drawText(er, Qt.AlignLeft | Qt.TextWordWrap, elide_lines(r["excerpt"], efm, er.width(), n))
    ff = QFont(); ff.setPointSizeF(6.2 * scale); p.setFont(ff); p.setPen(muted)
    where = r["vault"] or (Path(r["folder"]).name if r["folder"] else Path(r["source"]).name)
    p.drawText(QRect(inner.x(), inner.bottom() - int(10 * scale), inner.width(), int(12 * scale)), Qt.AlignLeft,
               QFontMetrics(ff).elidedText(where, Qt.ElideRight, inner.width()))
    p.restore()


class CardView(QWidget):
    """The large cover in the details panel."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.r = None
        self.pm = None
        self.setFixedHeight(340)

    def set(self, r, pm):
        self.r, self.pm = r, pm
        self.update()

    def paintEvent(self, e):
        if not self.r:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        box = QRect(0, 0, min(self.width(), 255), 340)
        box.moveLeft((self.width() - box.width()) // 2)
        if self.pm:
            s = self.pm.size().scaled(box.size(), Qt.KeepAspectRatio)
            t = QRect(box.x() + (box.width() - s.width()) // 2, box.bottom() - s.height() + 1, s.width(), s.height())
        else:
            t = box
        p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, 60 if is_dark(self) else 34))
        p.drawRoundedRect(QRectF(t).adjusted(2, 5, 2, 7), 4, 4)
        if self.pm:
            path = QPainterPath(); path.addRoundedRect(QRectF(t), 4, 4); p.setClipPath(path)
            p.drawPixmap(t, self.pm)
        else:
            draw_card(p, t, self.r, is_dark(self))


class Details(QFrame):
    open_requested = Signal(dict, str)

    def __init__(self, cfg):
        super().__init__()
        self.setObjectName("Details")
        self.cfg = cfg
        self.r = None
        self.setMinimumWidth(300); self.setMaximumWidth(380)
        v = QVBoxLayout(self); v.setContentsMargins(22, 22, 22, 22); v.setSpacing(0)
        self.card = CardView(self); v.addWidget(self.card)
        v.addSpacing(22)
        self.title = QLabel(); self.title.setWordWrap(True); self.title.setFont(serif(15, QFont.DemiBold))
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.title)
        v.addSpacing(6)
        self.kind = QLabel(); self.kind.setObjectName("Muted"); v.addWidget(self.kind)
        v.addSpacing(16)
        self.snip = QLabel(); self.snip.setWordWrap(True); self.snip.setTextFormat(Qt.RichText)
        self.snip.setStyleSheet("padding: 10px 12px; border-radius: 6px; background: palette(alternate-base);")
        self.snip.setToolTip("Where your search matched")
        v.addWidget(self.snip)
        v.addSpacing(12)
        self.facts = QLabel(); self.facts.setWordWrap(True); self.facts.setTextFormat(Qt.RichText)
        self.facts.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.facts)
        v.addSpacing(18)
        self.open_btn = QPushButton("Open"); self.open_btn.setObjectName("Primary"); self.open_btn.setMinimumHeight(34)
        self.open_btn.setToolTip("Open it (Enter, or double-click the cover)")
        self.open_btn.clicked.connect(lambda: self.open_requested.emit(self.r, "open"))
        v.addWidget(self.open_btn)
        row = QHBoxLayout(); row.setSpacing(6)
        self.alt_btn = QPushButton(); self.alt_btn.clicked.connect(lambda: self.open_requested.emit(self.r, "default"))
        self.show_btn = QPushButton("Show in folder"); self.show_btn.setToolTip("Show it in the file manager"); self.show_btn.clicked.connect(lambda: self.open_requested.emit(self.r, "folder"))
        self.copy_btn = QPushButton("Copy path"); self.copy_btn.setToolTip("Copy the full path (Ctrl+Shift+C)"); self.copy_btn.clicked.connect(lambda: self.open_requested.emit(self.r, "copy"))
        for b in (self.alt_btn, self.show_btn, self.copy_btn):
            row.addWidget(b)
        v.addSpacing(6); v.addLayout(row)
        self.empty = QLabel("Select a document to see its details.\n\nDouble-click or press Enter to open it.")
        self.empty.setAlignment(Qt.AlignCenter); self.empty.setWordWrap(True); self.empty.setMinimumHeight(380)
        self.empty.setObjectName("Muted")
        v.addWidget(self.empty)
        v.addStretch(1)
        self.show_row(None, None)

    def show_row(self, r, pm):
        self.r = r
        has = r is not None
        for w in (self.card, self.title, self.kind, self.facts, self.open_btn, self.show_btn, self.copy_btn):
            w.setVisible(has)
        self.empty.setVisible(not has)
        self.snip.setVisible(bool(has and r.get("snip")))
        self.alt_btn.setVisible(False)
        if not has:
            return
        self.card.set(r, pm)
        self.title.setText(r["title"])
        color = KIND_COLORS.get(r["kind"], "#6b7280")
        bits = [r["kind"] if r["kind"] != "Text" else "Text file"]
        if r.get("pages"):
            bits.append(f"{r['pages']} {'slides' if r['kind'] == 'Slides' else 'pages'}")
        bits.append(human_size(r["size"]))
        self.kind.setText(f"<span style='color:{color}; font-weight:600'>●</span>&nbsp; " + " · ".join(bits))
        if r.get("snip"):
            s = (re.sub(r"(^|\s)[#>*_`]+", r"\1", r["snip"]).replace("&", "&amp;").replace("<", "&lt;").replace("\x01", "<b>").replace("\x02", "</b>")
                 .replace("\n", " "))
            self.snip.setText(f"<span style='font-size:small'>…{s}…</span>")
        folder = tilde(Path(r["path"]).parent)
        muted = tokens(is_dark(self))["muted"]
        rows = [("Where", folder.replace("&", "&amp;")), ("File", r["name"].replace("&", "&amp;")),
                ("Changed", human_date(r["mtime"])), ("Added", human_date(r["added"]))]
        if r["vault"]:
            rows.insert(0, ("Vault", r["vault"]))
        self.facts.setText("<table cellspacing=0 cellpadding=3>" + "".join(
            f"<tr><td style='color:{muted}; padding-right:12px'>{k}</td><td>{v}</td></tr>" for k, v in rows) + "</table>")
        how = open_how(r, self.cfg)
        app = config.pdf_app(self.cfg)
        self.open_btn.setText(f"Open in {app[0]}" if how == "pdf_app" else "Open in Obsidian" if how == "obsidian" else "Open")
        if how != "default":
            self.alt_btn.setText("Default app"); self.alt_btn.setToolTip("Open with the system's default app"); self.alt_btn.setVisible(True)


def open_how(r, cfg):
    if r["ext"] == "pdf" and config.pdf_app(cfg):
        return "pdf_app"
    if r["kind"] == "Note" and cfg.get("notes_in_obsidian") and (shutil.which("obsidian") or Path("/var/lib/flatpak/app/md.obsidian.Obsidian").exists()
                                                                or (sys.platform == "win32" and Path(os.environ.get("LOCALAPPDATA", ""), "Programs", "Obsidian").exists())):
        return "obsidian"
    return "default"


class FoldersDialog(QDialog):
    """Choose which folders are on the shelves, and which hold books."""

    def __init__(self, cfg, parent):
        super().__init__(parent)
        self.setWindowTitle("Folders")
        self.setMinimumWidth(560)
        v = QVBoxLayout(self)
        self.lists = {}
        for key, title, hint in (("sources", "Folders to show", "Everything in these folders and their subfolders."),
                                 ("books", "Book folders", "PDFs in these folders count as books. Ebooks always do.")):
            h = QLabel(f"<b>{title}</b><br><span style='color:{tokens(is_dark(parent))['muted']}'>{hint}</span>"); v.addWidget(h)
            lw = QListWidget(); lw.addItems([tilde(os.path.expanduser(x)) for x in cfg[key]]); lw.setMaximumHeight(130); v.addWidget(lw)
            row = QHBoxLayout()
            add = QPushButton("Add folder…"); rem = QPushButton("Remove")
            add.clicked.connect(lambda _=False, lw=lw: self.add(lw)); rem.clicked.connect(lambda _=False, lw=lw: [lw.takeItem(lw.row(i)) for i in lw.selectedItems()])
            row.addWidget(add); row.addWidget(rem); row.addStretch(1); v.addLayout(row)
            self.lists[key] = lw
        self.code = QCheckBox("Leave out notes and text files inside code projects (folders with .git)")
        self.code.setChecked(cfg.get("skip_code_notes", True)); v.addWidget(self.code)
        self.obs = QCheckBox("Open notes in Obsidian"); self.obs.setChecked(cfg.get("notes_in_obsidian", True)); v.addWidget(self.obs)
        found = config.pdf_app({"pdf_app": "auto"})
        self.folio = QCheckBox(f"Open PDFs in {found[0]}" if found else "Open PDFs in Kulo or Folio (neither is installed)")
        self.folio.setChecked(bool(cfg.get("pdf_app"))); self.folio.setEnabled(bool(found)); v.addWidget(self.folio)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel); bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def add(self, lw):
        d = QFileDialog.getExistingDirectory(self, "Add a folder", str(Path.home()))
        if d:
            lw.addItem(tilde(d))

    def apply(self, cfg):
        for k, lw in self.lists.items():
            cfg[k] = [lw.item(i).text() for i in range(lw.count())]
        cfg["skip_code_notes"] = self.code.isChecked()
        cfg["notes_in_obsidian"] = self.obs.isChecked()
        cfg["pdf_app"] = "auto" if self.folio.isChecked() else ""


# ---------- the window ----------
class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Library")
        self.cfg = config.load()
        self.con = index.connect()
        self.settings = QSettings("devyaegis", "Library")
        self.shelf, self.place = "all", None
        self.indexer = None

        self.worker = CoverWorker()
        self.failed_paths = set()
        self.worker.ready.connect(self.cover_ready)
        self.worker.failed.connect(self.failed_paths.add)
        self.worker.start()

        # one look everywhere: warm paper, hairlines, a single blue (follows the system's light or dark mode)
        f = QApplication.font(); f.setFamilies(UI_FONTS + f.families()); QApplication.setFont(f)
        self.tokens = t = tokens(is_dark(self))
        pal = self.palette()
        for role, key in ((QPalette.Window, "canvas"), (QPalette.Base, "canvas"), (QPalette.AlternateBase, "side"),
                          (QPalette.Text, "ink"), (QPalette.WindowText, "ink"), (QPalette.ButtonText, "ink2"),
                          (QPalette.Highlight, "accent"), (QPalette.HighlightedText, "on_accent"), (QPalette.PlaceholderText, "muted")):
            pal.setColor(role, QColor(t[key]))
        self.setPalette(pal)
        self.setStyleSheet(stylesheet(t))

        # sidebar
        self.side = QTreeWidget(); self.side.setObjectName("Side"); self.side.setHeaderHidden(True); self.side.setColumnCount(2)
        self.side.setRootIsDecorated(True); self.side.setIndentation(14); self.side.setFrameShape(QFrame.NoFrame)
        self.side.header().setStretchLastSection(False)
        self.side.header().setSectionResizeMode(0, QHeaderView.Stretch); self.side.header().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.side.itemSelectionChanged.connect(self.side_changed)
        self.side.setMinimumWidth(180); self.side.setAttribute(Qt.WA_MacShowFocusRect, False)
        self.side.setFocusPolicy(Qt.TabFocus)      # keyboard users still reach it; mouse clicks don't draw a focus box
        side_box = QWidget(); side_box.setObjectName("Sidebar"); side_box.setAttribute(Qt.WA_StyledBackground, True)
        sv = QVBoxLayout(side_box); sv.setContentsMargins(10, 16, 10, 10); sv.setSpacing(8)
        name = QLabel("Library"); name.setFont(serif(16, QFont.DemiBold)); name.setContentsMargins(8, 0, 0, 4)
        sv.addWidget(name); sv.addWidget(self.side, 1)
        fb = QPushButton("Folders…"); fb.setObjectName("Quiet"); fb.clicked.connect(self.edit_folders)
        fb.setToolTip("Choose which folders are on the shelves")
        sv.addWidget(fb, 0, Qt.AlignLeft)

        # toolbar: search, then how to show what's found
        self.search = QLineEdit(); self.search.setPlaceholderText("Search titles and contents")
        self.search.setToolTip("Search everything on this shelf (Ctrl+F). Esc clears it.")
        self.search.setClearButtonEnabled(True); self.search.setMinimumWidth(140); self.search.setMinimumHeight(30)
        self.search_timer = QTimer(self, singleShot=True, interval=220); self.search_timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.search_timer.start())
        self.sort = QComboBox(); self.sort.setToolTip("Sort order")
        for k, lab in SORT_NAMES:
            self.sort.addItem(lab, k)
        self.sort.currentIndexChanged.connect(self.refresh)
        self.grid_btn = QToolButton(text="Covers", checkable=True, checked=True); self.grid_btn.setObjectName("SegFirst")
        self.list_btn = QToolButton(text="List", checkable=True); self.list_btn.setObjectName("SegLast")
        self.grid_btn.setToolTip("Show covers (Ctrl+1)"); self.list_btn.setToolTip("Show a list (Ctrl+2)")
        g = QButtonGroup(self); g.addButton(self.grid_btn); g.addButton(self.list_btn)
        self.grid_btn.toggled.connect(self.view_changed)
        seg = QHBoxLayout(); seg.setSpacing(0); seg.addWidget(self.grid_btn); seg.addWidget(self.list_btn)
        self.size = QSlider(Qt.Horizontal); self.size.setRange(100, 240); self.size.setValue(150); self.size.setFixedWidth(84)
        self.size.setToolTip("Cover size"); self.size.setAccessibleName("Cover size"); self.size.valueChanged.connect(self.set_cover_size)
        self.size_label = QLabel("Size"); self.size_label.setObjectName("Muted"); self.size_label.setBuddy(self.size)
        self.details_btn = QToolButton(text="Details", checkable=True, checked=True); self.details_btn.setObjectName("Toggle")
        self.details_btn.setToolTip("Show or hide the details panel (Ctrl+I)")
        self.details_btn.toggled.connect(self.show_details)
        more = QToolButton(text="⋯"); more.setToolTip("More"); more.setPopupMode(QToolButton.InstantPopup)
        self.more_menu = QMenu(more); more.setMenu(self.more_menu)
        bar = QWidget(); bar.setObjectName("Toolbar")
        top = QHBoxLayout(bar); top.setContentsMargins(20, 14, 16, 0); top.setSpacing(8)
        top.addWidget(self.search, 1); top.addWidget(self.sort); top.addSpacing(4); top.addLayout(seg); top.addSpacing(4)
        top.addWidget(self.size_label); top.addWidget(self.size); top.addSpacing(4); top.addWidget(self.details_btn); top.addWidget(more)

        # what you're looking at: the shelf, or the search and how it's ordered
        self.heading = QLabel(); self.heading.setObjectName("Heading"); self.heading.setFont(serif(19, QFont.DemiBold))
        self.sub = QLabel(); self.sub.setObjectName("Sub")
        head = QVBoxLayout(); head.setContentsMargins(24, 18, 20, 10); head.setSpacing(2)
        head.addWidget(self.heading); head.addWidget(self.sub)

        # grid and list share one model
        self.model = DocModel()
        self.grid = QListView(); self.grid.setViewMode(QListView.IconMode); self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static); self.grid.setUniformItemSizes(True); self.grid.setSpacing(6)
        self.grid.setSelectionMode(QAbstractItemView.SingleSelection); self.grid.setFrameShape(QFrame.NoFrame)
        self.grid.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel); self.grid.verticalScrollBar().setSingleStep(24)
        self.grid.setModel(self.model); self.grid.setViewportMargins(10, 0, 0, 0)
        self.delegate = CoverDelegate(self.grid, self); self.grid.setItemDelegate(self.delegate)
        self.table = QTreeView(); self.table.setObjectName("Table"); self.table.setRootIsDecorated(False); self.table.setUniformRowHeights(True)
        self.table.setModel(self.model); self.table.setFrameShape(QFrame.NoFrame); self.table.setAlternatingRowColors(True)
        self.table.header().setSectionResizeMode(0, QHeaderView.Stretch); self.table.header().setStretchLastSection(False)
        for c, w in ((1, 110), (2, 220), (3, 110), (4, 80)):
            self.table.setColumnWidth(c, w)
        self.table.setSortingEnabled(False)
        for v in (self.grid, self.table):
            v.doubleClicked.connect(lambda ix: self.open(ix.data(Qt.UserRole), "open"))
            v.selectionModel().currentChanged.connect(self.current_changed)
        self.stack = QStackedWidget(); self.stack.addWidget(self.grid); self.stack.addWidget(self.table)
        self.empty = QLabel(); self.empty.setAlignment(Qt.AlignCenter); self.empty.setObjectName("Muted")
        self.empty.setTextFormat(Qt.RichText); self.empty.linkActivated.connect(self.search_everywhere)
        self.stack.addWidget(self.empty)

        centre = QWidget(); centre.setObjectName("Centre"); cv = QVBoxLayout(centre); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(0)
        cv.addWidget(bar); cv.addLayout(head); cv.addWidget(self.stack, 1)

        self.details = Details(self.cfg); self.details.setAttribute(Qt.WA_StyledBackground, True); self.details.open_requested.connect(self.open)
        split = QSplitter(); split.setHandleWidth(1); split.addWidget(side_box); split.addWidget(centre); split.addWidget(self.details)
        split.setStretchFactor(1, 1); split.setSizes([240, 900, 370]); split.setChildrenCollapsible(False)
        self.setCentralWidget(split)
        self.status = QLabel(); self.statusBar().addWidget(self.status, 1); self.statusBar().setSizeGripEnabled(False)
        self._wide = None

        # every shortcut lives in the ⋯ menu too, so it can be found
        def action(text, seq, fn, menu=True):
            a = QAction(text, self); a.setShortcut(QKeySequence(seq)); a.triggered.connect(fn); self.addAction(a)
            if menu:
                self.more_menu.addAction(a)
            return a
        action("Search", QKeySequence.Find, lambda: (self.search.setFocus(), self.search.selectAll()))
        action("Show covers", "Ctrl+1", lambda: self.grid_btn.setChecked(True))
        action("Show list", "Ctrl+2", lambda: self.list_btn.setChecked(True))
        action("Show or hide details", "Ctrl+I", lambda: self.details_btn.toggle())
        self.more_menu.addSeparator()
        action("Open", "Return", lambda: self.open(self.current(), "open"))
        action("Copy path", "Ctrl+Shift+C", lambda: self.open(self.current(), "copy"))
        self.more_menu.addSeparator()
        action("Rescan folders", "F5", self.rescan)
        action("Folders…", "Ctrl+,", self.edit_folders)
        action("Clear search", "Escape", lambda: self.search.clear(), menu=False)

        self.reload_timer = QTimer(self, interval=2500); self.reload_timer.timeout.connect(lambda: (self.fill_sidebar(), self.refresh(keep=True)))
        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        else:
            self.resize(1480, 900)
        self.size.setValue(int(self.settings.value("cover", 150)))
        if self.settings.value("view") == "list":
            self.list_btn.setChecked(True)
        self.fill_sidebar()
        self.side_changed()
        QTimer.singleShot(300, self.rescan)

    # sidebar
    def fill_sidebar(self):
        c, tree, vaults = index.counts(self.con)
        sel = self.side.currentItem().data(0, Qt.UserRole) if self.side.currentItem() else ("shelf", "all")
        self.side.blockSignals(True); self.side.clear()
        def header(text, tip=""):
            # a section title: full ink and semibold (enabled, so it isn't drawn in the disabled grey), never selectable
            it = QTreeWidgetItem([text]); it.setFlags(Qt.ItemIsEnabled)
            f = it.font(0); f.setPointSizeF(f.pointSizeF() * 0.9); f.setWeight(QFont.DemiBold)
            it.setFont(0, f); it.setForeground(0, QColor(self.tokens["ink"])); it.setToolTip(0, tip)
            if self.side.topLevelItemCount():
                it.setSizeHint(0, QSize(0, 34))       # breathing room above each section after the first
            self.side.addTopLevelItem(it); return it
        def row(parent, text, n, data, color=None):
            it = QTreeWidgetItem([text, f"{n:,}" if n else ""]); it.setData(0, Qt.UserRole, data)
            it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            muted = self.palette().color(QPalette.Text); muted.setAlphaF(0.5); it.setForeground(1, muted)
            if color:
                pm = QPixmap(10, 10); pm.fill(Qt.transparent); pp = QPainter(pm); pp.setRenderHint(QPainter.Antialiasing)
                pp.setBrush(QColor(color)); pp.setPen(Qt.NoPen); pp.drawEllipse(1, 1, 8, 8); pp.end(); it.setIcon(0, QIcon(pm))
            (parent.addChild(it) if isinstance(parent, QTreeWidgetItem) else self.side.addTopLevelItem(it))
            if data == sel:
                self.side.setCurrentItem(it)
            return it
        header("Shelves")
        for k, t in SHELF_NAMES:
            if k in ("all", "recent") or c.get(k):
                it = row(None, t, c.get(k, 0), ("shelf", k), KIND_COLORS.get(k if k != "Document" else "Document"))
                if k == "Note":         # Obsidian vaults sit under Notes rather than in a second "Notes" section
                    for v in vaults:
                        sub = row(it, v["vault"], v["n"], ("vault", v["vault"])); sub.setToolTip(0, f"Obsidian vault: {v['vault']}")
                    it.setExpanded(True)
        many = len(tree) > 1
        for source, shelves in tree.items():
            header(f"Folders · {Path(source).name}" if many else "Folders", tilde(source))
            for shelf, (n, subs) in sorted(shelves.items(), key=lambda kv: kv[0].lower()):
                it = row(None, shelf or "(loose files)", n, ("source", source, shelf, ""))
                for sub, m in sorted(subs.items(), key=lambda kv: kv[0].lower()):
                    row(it, sub, m, ("source", source, shelf, str(Path(shelf) / sub)))
        self.side.blockSignals(False)
        if not self.side.currentItem():
            self.side.setCurrentItem(self.side.topLevelItem(1))
        self.side.resizeColumnToContents(1)

    def side_changed(self):
        it = self.side.currentItem()
        if not it or not it.data(0, Qt.UserRole):
            return
        d = it.data(0, Qt.UserRole)
        if d[0] == "shelf":
            self.shelf, self.place = d[1], None
        else:
            self.shelf, self.place = "all", tuple(d)
        self.here = it.text(0)
        self.refresh()

    # the documents
    def refresh(self, keep=True):
        cur = self.current()
        text = self.search.text()
        rows = index.query(self.con, self.shelf, self.place, text, self.sort.currentData())
        searching = bool(text.strip())
        if searching != self.delegate.snippets:
            self.delegate.snippets = searching; self.set_cover_size(self.size.value())
        self.model.set_rows(rows)
        self.sort.setVisible(not searching)        # results are ranked by relevance; the sub-heading says so
        here = getattr(self, "here", "All documents")
        n = len(rows)
        if searching:
            self.heading.setText(f"{f'{n:,}' if n else 'No'} {'result' if n == 1 else 'results'} for “{text.strip()}”")
            self.sub.setText(f"In {here}  ·  Sorted by relevance")
        else:
            self.heading.setText(here)
            self.sub.setText(f"{n:,} {'document' if n == 1 else 'documents'}  ·  Sorted by {self.sort.currentText().lower()}")
        if not rows:
            if text.strip() and (self.shelf != "all" or self.place):
                self.empty.setText(f"Nothing matches “{text}” in {here}.<br><br><a href='all' style='color:{self.tokens['accent']}'>Search the whole library</a>")
            else:
                self.empty.setText(f"Nothing matches “{text}”." if text.strip() else "Nothing on this shelf yet.")
            self.stack.setCurrentIndex(2)
        else:
            self.stack.setCurrentIndex(0 if self.grid_btn.isChecked() else 1)
        if keep and cur:
            i = self.model.row_of(cur["path"])
            if i >= 0:
                for v in (self.grid, self.table):
                    v.setCurrentIndex(self.model.index(i, 0))
                self.update_status()
                return
        self.details.show_row(None, None)
        self.update_status()

    def search_everywhere(self, _link=""):
        for i in range(self.side.topLevelItemCount()):
            it = self.side.topLevelItem(i)
            if it.data(0, Qt.UserRole) == ("shelf", "all"):
                self.side.setCurrentItem(it)
                return

    def current(self):
        v = self.grid if self.grid_btn.isChecked() else self.table
        ix = v.currentIndex()
        return ix.data(Qt.UserRole) if ix.isValid() else None

    def current_changed(self, ix, _prev):
        if not ix.isValid():
            return
        other = self.table if self.sender() is self.grid.selectionModel() else self.grid
        if other.currentIndex().row() != ix.row():
            other.setCurrentIndex(self.model.index(ix.row(), 0))
        r = ix.data(Qt.UserRole)
        self.details.show_row(r, self.delegate.pixmap(r))

    def cover_ready(self, path):
        i = self.model.row_of(path)
        if i >= 0:
            self.grid.update(self.model.index(i, 0))
            cur = self.current()
            if cur and cur["path"] == path:
                self.details.show_row(cur, self.delegate.pixmap(cur))

    def set_cover_size(self, w):
        self.delegate.cover_w = w
        self.grid.setGridSize(QSize(w + 30, int(w * 4 / 3) + 82 + self.delegate.extra))
        self.grid.doItemsLayout()

    def view_changed(self, covers):
        self.stack.setCurrentIndex(0 if covers else 1) if self.stack.currentIndex() != 2 else None
        self.size.setVisible(covers); self.size_label.setVisible(covers)

    def show_details(self, on):
        self.details.setVisible(on)
        if on:
            cur = self.current()
            self.details.show_row(cur, self.delegate.pixmap(cur) if cur else None)

    def resizeEvent(self, e):
        # fold the Details panel away on narrow windows; crossing back restores it (the toolbar button overrides)
        wide = self.width() >= WIDE
        if wide != self._wide:
            self._wide = wide
            self.details_btn.setChecked(wide)
        super().resizeEvent(e)

    def update_status(self, extra=""):
        n = self.model.rowCount()
        total = index.counts(self.con)[0]["all"] if not extra else None
        txt = f"{n:,} {'document' if n == 1 else 'documents'} here"
        if total is not None:
            txt += f"  ·  {total:,} in the library"
        self.status.setText(txt + (f"  ·  {extra}" if extra else ""))

    # opening
    def open(self, r, how):
        if not r:
            return
        path = r["path"]
        if how == "copy":
            QGuiApplication.clipboard().setText(path); self.statusBar().showMessage("Path copied", 2000); return
        if how == "folder":
            return show_in_folder(path)
        mode = open_how(r, self.cfg) if how == "open" else "default"
        if mode == "pdf_app":
            prog = config.pdf_app(self.cfg)[1]
            if sys.platform == "win32":
                subprocess.Popen([prog, path], creationflags=0x08000000)      # no console window flashing up
            else:
                subprocess.Popen([prog, path], start_new_session=True)
        elif mode == "obsidian":
            QDesktopServices.openUrl(QUrl("obsidian://open?path=" + QUrl.toPercentEncoding(path).data().decode()))
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # indexing
    def rescan(self):
        if self.indexer and self.indexer.isRunning():
            return
        self.indexer = Indexer(self.cfg)
        self.indexer.progress.connect(lambda n, t, name: self.update_status(f"Reading {n:,} of {t:,}: {name}"))
        self.indexer.done.connect(self.indexed)
        self.indexer.start()
        self.reload_timer.start()

    def indexed(self, changed, removed):
        self.reload_timer.stop()
        self.fill_sidebar()
        self.refresh()
        if changed or removed:
            self.statusBar().showMessage(f"Up to date: {changed:,} new or changed, {removed:,} gone", 5000)

    def edit_folders(self):
        d = FoldersDialog(self.cfg, self)
        if d.exec():
            d.apply(self.cfg); config.save(self.cfg)
            self.details.cfg = self.cfg
            self.rescan()

    def closeEvent(self, e):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("cover", self.size.value())
        self.settings.setValue("view", "grid" if self.grid_btn.isChecked() else "list")
        if self.indexer:
            self.indexer.stop()
        self.worker.stop()
        e.accept()


def show_in_folder(path):
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        return
    uri = QUrl.fromLocalFile(path).toString()
    try:
        subprocess.run(["dbus-send", "--session", "--dest=org.freedesktop.FileManager1", "--type=method_call",
                        "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
                        f"array:string:{uri}", "string:"], check=True, timeout=3)
    except Exception:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(path).parent)))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Library"); app.setDesktopFileName("library")
    icon = Path(__file__).with_name("icon.png")
    app.setWindowIcon(QIcon(str(icon)) if icon.exists() else QIcon.fromTheme("folder-documents"))
    if sys.platform == "win32":     # so the taskbar shows Library's icon, not Python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("devyaegis.Library")
    w = Window(); w.show()
    sys.exit(app.exec())
