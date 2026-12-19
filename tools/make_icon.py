"""Draws Library's icon (library/icon.png and library/icon.ico): four spines on a dark tile."""
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath

OUT = Path(__file__).resolve().parent.parent / "library"


def draw(size):
    img = QImage(size, size, QImage.Format_ARGB32); img.fill(Qt.transparent)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    s = size / 256
    tile = QPainterPath(); tile.addRoundedRect(QRectF(8 * s, 8 * s, 240 * s, 240 * s), 52 * s, 52 * s)
    p.fillPath(tile, QColor("#1d1f24"))
    p.setPen(Qt.NoPen)
    shelf_y = 196 * s
    # (x, width, height, colour): PDF, document, spreadsheet, then a note leaning on them
    for x, w, h, c in ((52, 34, 124, "#c4503a"), (92, 30, 104, "#3b74b8"), (128, 36, 134, "#2f9460")):
        p.setBrush(QColor(c)); p.drawRoundedRect(QRectF(x * s, shelf_y - h * s, w * s, h * s), 5 * s, 5 * s)
        p.setBrush(QColor(255, 255, 255, 70)); p.drawRect(QRectF((x + 7) * s, shelf_y - (h - 18) * s, (w - 14) * s, 5 * s))
    p.save(); p.translate(172 * s, shelf_y); p.rotate(18)          # leans from its foot, which rests on the shelf
    p.setBrush(QColor("#8a6ad6")); p.drawRoundedRect(QRectF(0, -122 * s, 32 * s, 124 * s), 5 * s, 5 * s)
    p.restore()
    p.setBrush(QColor("#f4f1ea")); p.drawRoundedRect(QRectF(40 * s, shelf_y, 176 * s, 10 * s), 3 * s, 3 * s)
    p.end()
    return img


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    draw(256).save(str(OUT / "icon.png"))
    print("ico:", draw(256).save(str(OUT / "icon.ico")))
