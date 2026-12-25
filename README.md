# findpdf

**Search every PDF on every mounted drive for a phrase, and produce a sortable report.**

`findpdf` scans all mounted filesystems for PDFs containing a given phrase.
It then writes:

- an **interactive HTML report** — click any column header to sort, click a
  row to open the PDF at the matching page
- a **static PDF report** — same data, print-ready, pre-sorted by filename

Both reports show: **file name · location · owner · date · size**.

Works from the terminal **and** from GNOME Files (press **F4**).

## Requirements

- Python 3.8+
- [`pdfgrep`](https://pdfgrep.org/) — searches inside PDFs
- [`python3-reportlab`](https://pypi.org/project/reportlab/) — builds the PDF report
- `git` (for the one-liner install)

`install.sh` installs all of these automatically on Fedora, Debian, Ubuntu,
openSUSE, and Arch.

## Installation

### One-liner (any distro)

```bash
curl -fsSL https://raw.githubusercontent.com/maxhaase/findpdf/main/install.sh | bash

