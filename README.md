# Library

A desktop app that puts every document you have on one set of shelves: PDFs, ebooks, Word, Excel and
PowerPoint files, and Obsidian notes, with covers and full-text search.

![Library showing a shelf of books, with the selected book's details on the right](docs/screenshots/books-light.png)

## Why

Documents end up scattered across folders, vaults and downloads, and a file manager only finds them by
name. Library reads what's inside each file once, keeps a small local index, and lets you browse by kind,
vault or folder, or search the text itself. Nothing leaves your computer.

## Features

- **Shelves**: all documents, changed this month, books, notes, PDFs, documents, spreadsheets and slides;
  one shelf per Obsidian vault; and your folders with their subfolders.
- **Covers**: the first page of every PDF and ebook. Other files get a page drawn for them, with a coloured
  spine for the kind of file, the title and the first lines of the text.
- **Search inside**: looks through the text of PDFs, ebooks (EPUB, MOBI, FB2), Word, Excel, PowerPoint,
  LibreOffice files, Markdown notes and text files, and shows the matching passage.
- **Open the right way**: PDFs in [Kulo](https://github.com/devyaegis/Adobo-Suite) or Folio when installed,
  notes in Obsidian, everything else in its usual app. Show in folder and copy path too.
- **Covers or list**, sortable, with adjustable cover size, in your system's light or dark theme.
- **Fast after the first look**: about a minute for a thousand documents the first time, then a second or
  two to pick up changes.

| Search the text inside files | Dark theme |
|---|---|
| ![Searching for "jeepney" finds a note and two PDFs, with the matching passage](docs/screenshots/search-light.png) | ![All documents in the dark theme](docs/screenshots/all-dark.png) |

## Install

Library needs Python 3.10 or newer, [PySide6](https://pypi.org/project/PySide6/) and
[PyMuPDF](https://pypi.org/project/PyMuPDF/).

**Arch Linux / CachyOS**

```sh
git clone https://github.com/devyaegis/library.git
cd library
./install-arch.sh          # installs pyside6 and python-pymupdf if missing, adds Library to the app menu
```

Update with `git pull && ./install-arch.sh`. Remove with `./install-arch.sh --remove`.

**Windows**

```powershell
git clone https://github.com/devyaegis/library.git
cd library
.\install-windows.ps1      # makes .venv with PySide6 and PyMuPDF, adds Library to the Start menu
```

Then search the Start menu for **Library**. Remove with `.\install-windows.ps1 -Remove`.

**Anywhere else**: `pip install pyside6 pymupdf`, then `python -m library` from the repo folder.

## Try it with demo files

```sh
python tools/make_demo.py ~/Demo/Documents
LIBRARY_HOME=~/Demo/Documents/.library python -m library
```

This makes a small library of made-up documents (and public-domain book titles with drawn covers) and opens
Library on it with its own index, so your real one is not touched. The screenshots above come from it.

## What it looks at

By default `~/Personal` if you have one, otherwise `~/Documents`. PDFs in any folder named `Books` count as
books. Change the folders in **Folders…** (bottom left); external drives work too.

It leaves out hidden folders, `node_modules`, virtual environments, build folders, and notes and text files
inside code projects (folders with `.git` that aren't Obsidian vaults), so READMEs don't fill the shelves.
Excalidraw drawings are left out as well.

| | Linux | Windows |
|---|---|---|
| Index | `~/.local/share/library/index.db` | `%LOCALAPPDATA%\Library-app\index.db` |
| Covers | `~/.cache/library/covers/` | `%LOCALAPPDATA%\Library-app\covers\` |
| Settings | `~/.config/library/config.json` | `%LOCALAPPDATA%\Library-app\config.json` |

Set `LIBRARY_HOME` to keep all three in one folder instead.

## Keys

| Key | Action |
|---|---|
| Ctrl+F | Search |
| Enter | Open the selected document |
| Esc | Clear the search |
| F5 | Look for new and changed files |

## How it works

- `library/index.py` walks the folders, reads each document's text (PyMuPDF for PDFs and ebooks, the XML
  inside Office and LibreOffice files, plain reads for Markdown and text) and stores it in SQLite with an
  FTS5 full-text index. A file is read again only when its size or modified time changes.
- `library/covers.py` renders first pages on one background thread, most recently requested first, and
  caches them as PNGs.
- `library/app.py` is the PySide6 window: the shelves, a covers grid and a list sharing one model, and the
  details panel.
- `library/config.py` holds the settings and where things are kept.

## Tests

```sh
python tests/smoke_test.py
```

It indexes a handful of generated files and checks the kinds, vaults, code-project rules, search, shelves and
rescans.

## License

[MIT](LICENSE) © Gabriel Cascolan
