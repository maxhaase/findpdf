#!/usr/bin/env python3
"""
findpdf.py — Search all mounted PDFs for a phrase and build a report.

Searches every mounted filesystem for PDFs containing the given phrase,
then writes a report with filename, location, owner, date, and size.

Outputs:
  * <base>.html — interactive; click column headers to sort, links open PDFs
  * <base>.pdf  — static, pre-sorted by filename

Works from the terminal and from GNOME Files (F4 shortcut or right-click →
Scripts → findpdf). From the GUI it prompts for the phrase and uses pkexec
for the privilege escalation dialog.

Requires: pdfgrep, python3-reportlab

  Fedora:  sudo dnf install pdfgrep python3-reportlab
  Debian:  sudo apt install pdfgrep python3-reportlab
  Ubuntu:  sudo apt install pdfgrep python3-reportlab

Author:  Max Haase <maxhaase@gmail.com>
License: MIT
"""

import sys, os, subprocess, argparse, datetime, urllib.parse, pwd, json, shutil
import html as htmllib

__author__  = "Max Haase"
__email__   = "maxhaase@gmail.com"
__version__ = "1.1.0"

# ---------------- usage ----------------

USAGE = f"""\
findpdf.py — Search all mounted PDFs for a phrase and build a report.

Usage:
  findpdf.py "<phrase>"                Search; write HTML + PDF report
  findpdf.py "<phrase>" --only-pdf     Write PDF report only
  findpdf.py "<phrase>" --only-html    Write HTML report only
  findpdf.py "<phrase>" --out NAME     Custom output basename
  findpdf.py --check                   Verify dependencies
  findpdf.py --version                 Print version
  findpdf.py --help                    Show this help

Examples:
  findpdf.py "Modelo 100"
  findpdf.py "Invoice 2024" --only-pdf
  findpdf.py "contract" --out /tmp/contracts

From GNOME Files:
  Press F4 (or right-click → Scripts → findpdf). You will be prompted
  for the phrase and for the sudo password graphically.

Requires:
  pdfgrep              (search inside PDFs)
  python3-reportlab    (build the PDF report)

  Fedora:  sudo dnf install pdfgrep python3-reportlab
  Debian:  sudo apt install pdfgrep python3-reportlab
  Ubuntu:  sudo apt install pdfgrep python3-reportlab

Or just run ./install.sh — it detects your distro and sets up the
GNOME Files shortcut automatically.

Author:  {__author__} <{__email__}>
License: MIT
"""

def print_usage(exit_code=0, stream=sys.stdout):
    print(USAGE, file=stream)
    sys.exit(exit_code)

class _UsageAction(argparse.Action):
    def __init__(self, option_strings, dest, **kw):
        super().__init__(option_strings, dest, nargs=0, **kw)
    def __call__(self, parser, ns, values, option_string=None):
        print_usage(0)

# ---------------- dependencies ----------------

def check_deps(quiet=False):
    missing = []
    if not shutil.which("pdfgrep"):
        missing.append(("pdfgrep",
                        "sudo dnf install pdfgrep  |  sudo apt install pdfgrep"))
    try:
        import reportlab  # noqa: F401
    except ImportError:
        missing.append(("python3-reportlab",
                        "sudo dnf install python3-reportlab  |  "
                        "sudo apt install python3-reportlab"))
    if not quiet:
        if missing:
            print("Missing dependencies:", file=sys.stderr)
            for name, hint in missing:
                print(f"  * {name}  ->  {hint}", file=sys.stderr)
        else:
            print("All dependencies present.", file=sys.stderr)
    return missing

# ---------------- GUI helpers ----------------

def in_nautilus():
    return bool(os.environ.get("NAUTILUS_SCRIPT_CURRENT_URI"))

def prompt_for_phrase():
    """Ask for the search phrase via a graphical dialog. Returns None on cancel."""
    if shutil.which("zenity"):
        try:
            r = subprocess.run(
                ["zenity", "--entry", "--title=Find PDFs",
                 "--text=Phrase to search for:"],
                capture_output=True, text=True, timeout=300)
            if r.returncode == 0:
                p = r.stdout.strip()
                return p if p else None
        except Exception:
            pass
    if shutil.which("kdialog"):
        try:
            r = subprocess.run(
                ["kdialog", "--inputbox", "Phrase to search for:"],
                capture_output=True, text=True, timeout=300)
            if r.returncode == 0:
                p = r.stdout.strip()
                return p if p else None
        except Exception:
            pass
    try:
        import tkinter as tk
        from tkinter import simpledialog
        root = tk.Tk()
        root.withdraw()
        phrase = simpledialog.askstring("Find PDFs", "Phrase to search for:")
        root.destroy()
        return phrase.strip() if phrase else None
    except Exception:
        pass
    return None

# ---------------- privilege handling ----------------

def escalate_if_needed(args, phrase):
    """Re-exec as root if needed. Uses sudo in a terminal, pkexec in the GUI."""
    if os.geteuid() == 0:
        return

    script_path = os.path.realpath(__file__)
    new_argv = [script_path]
    if phrase:
        new_argv.append(phrase)
    if args.only_pdf:
        new_argv.append("--only-pdf")
    if args.only_html:
        new_argv.append("--only-html")
    if args.out:
        new_argv.extend(["--out", args.out])
    if args.gui_notify:
        new_argv.append("--gui-notify")

    # 1. Passwordless sudo — fastest, no dialog.
    try:
        r = subprocess.run(["sudo", "-n", "true"],
                           capture_output=True, timeout=5)
        if r.returncode == 0:
            os.execvp("sudo", ["sudo", sys.executable] + new_argv)
    except Exception:
        pass

    # 2. Terminal — let sudo prompt in the terminal.
    if sys.stdin.isatty():
        os.execvp("sudo", ["sudo", sys.executable] + new_argv)

    # 3. GUI — pkexec gives a graphical auth dialog.
    if shutil.which("pkexec"):
        os.execvp("pkexec", ["pkexec", sys.executable] + new_argv)

    # 4. Last resort.
    os.execvp("sudo", ["sudo", sys.executable] + new_argv)

def get_orig_user():
    for var in ("SUDO_UID", "PKEXEC_UID"):
        uid = os.environ.get(var)
        if uid:
            try:
                return pwd.getpwuid(int(uid))
            except KeyError:
                pass
    for name in (os.environ.get("USER"), "max"):
        if name and name != "root":
            try:
                return pwd.getpwnam(name)
            except KeyError:
                pass
    return None

def open_report_as_user(orig, path):
    """Best-effort: open the report as the invoking user."""
    if not orig or orig.pw_name == "root":
        return
    if shutil.which("runuser"):
        cmd = ["runuser", "-u", orig.pw_name, "--", "xdg-open", path]
    else:
        cmd = ["sudo", "-u", orig.pw_name, "xdg-open", path]
    try:
        subprocess.run(cmd, timeout=5, check=False,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass

# ---------------- search ----------------

def run_search(phrase):
    cmd = f'''
find / \\
  \\( -path /proc -o -path /sys -o -path /dev \\) -prune -o \\
  -type f -iname "*.pdf" -print0 |
xargs -0 -r pdfgrep -nHo -F -- {json.dumps(phrase)} 2>/dev/null
'''
    r = subprocess.run(["sh", "-c", cmd], capture_output=True, text=True)
    results, suffix = [], ":" + phrase
    for line in r.stdout.splitlines():
        if not line.endswith(suffix):
            continue
        stem = line[:-len(suffix)]
        if ":" not in stem:
            continue
        fn, page = stem.rsplit(":", 1)
        if not page.isdigit():
            continue
        results.append((fn, page, phrase))
    return results

# ---------------- metadata ----------------

def collect_meta(paths):
    meta = {}
    for p in set(paths):
        try:
            st = os.stat(p)
            meta[p] = {
                "owner": pwd.getpwuid(st.st_uid).pw_name,
                "size":  st.st_size,
                "date":  datetime.datetime.fromtimestamp(
                            st.st_mtime).strftime("%Y-%m-%d"),
            }
        except Exception:
            meta[p] = {"owner": "?", "size": 0, "date": "?"}
    return meta

def human_size(b):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if b < 1024:
            return f"{b:.0f} {unit}" if unit == "B" else f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} PB"

def truncate_path(path, max_len=70):
    if len(path) <= max_len:
        return path
    keep = max_len - 3
    return path[:keep // 2] + "..." + path[-(keep - keep // 2):]

def build_rows(matches, meta):
    rows = []
    for fn, page, _ in matches:
        m = meta[fn]
        rows.append({
            "filename": os.path.basename(fn),
            "location": os.path.dirname(fn),
            "owner":    m["owner"],
            "date":     m["date"],
            "size":     m["size"],
            "size_h":   human_size(m["size"]),
            "page":     page,
            "path":     fn,
        })
    rows.sort(key=lambda r: r["filename"].lower())
    return rows

# ---------------- HTML report ----------------

def generate_html(rows, out, phrase):
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"""<!DOCTYPE html>
<html><head><meta charset="utf-8">
<title>{htmllib.escape(phrase)} — matches</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2em; background: #fafafa; color: #222; }}
h1 {{ margin-bottom: .3em; }}
.summary {{ margin: 1em 0; padding: .6em 1em; background: #e8f6f6; border-radius: 4px; }}
table {{ border-collapse: collapse; width: 100%; margin-top: 1em; }}
th, td {{ border: 1px solid #ccc; padding: 6px 10px; text-align: left; vertical-align: top; }}
th {{ background: #cdeaea; cursor: pointer; user-select: none; white-space: nowrap; }}
th:hover {{ background: #b8e0e0; }}
th::after {{ content: " ⇅"; opacity: 0.4; font-size: 0.8em; }}
th.sort-asc::after  {{ content: " ▲"; opacity: 1; }}
th.sort-desc::after {{ content: " ▼"; opacity: 1; }}
tr:nth-child(odd)  {{ background: #f0fafa; }}
tr:nth-child(even) {{ background: #e2f4f4; }}
a {{ color: #0366d6; text-decoration: none; }}
a:hover {{ text-decoration: underline; }}
.loc {{ color: #666; font-size: 0.9em; }}
.size {{ text-align: right; white-space: nowrap; }}
footer {{ margin-top: 2em; color: #666; font-size: 0.85em; }}
</style></head><body>
<h1>{htmllib.escape(phrase)} — PDF search results</h1>
<p>Generated: {datetime.datetime.now().isoformat(timespec='seconds')}</p>
<div class="summary"><strong>{len(rows)}</strong> match(es) found
&nbsp;·&nbsp; click a column header to sort</div>
<table id="results">
<thead><tr>
<th data-key="filename">File name</th>
<th data-key="location">Location</th>
<th data-key="owner">Owner</th>
<th data-key="date">Date</th>
<th data-key="size" class="size">Size</th>
</tr></thead>
<tbody>
""")
        for r in rows:
            url = "file://" + urllib.parse.quote(r["path"])
            f.write(f"""<tr>
<td><a href="{url}#page={r['page']}" title="{htmllib.escape(r['path'])}">{htmllib.escape(r['filename'])}</a> <span class="loc">p.{r['page']}</span></td>
<td class="loc" title="{htmllib.escape(r['location'])}">{htmllib.escape(truncate_path(r['location'], 70))}</td>
<td>{htmllib.escape(r['owner'])}</td>
<td>{htmllib.escape(r['date'])}</td>
<td class="size" data-val="{r['size']}">{r['size_h']}</td>
</tr>
""")
        f.write(f"""</tbody></table>
<footer>Generated by findpdf.py {__version__} &mdash; {__author__} &lt;{__email__}&gt;</footer>
<script>
const COLS = {{filename:0, location:1, owner:2, date:3, size:4}};
document.querySelectorAll('#results th').forEach(th => {{
  th.addEventListener('click', () => {{
    const key = th.dataset.key;
    const tbody = document.querySelector('#results tbody');
    const rows = Array.from(tbody.querySelectorAll('tr'));
    const dir = th.classList.contains('sort-asc') ? -1 : 1;
    document.querySelectorAll('#results th').forEach(h =>
      h.classList.remove('sort-asc','sort-desc'));
    th.classList.add(dir === 1 ? 'sort-asc' : 'sort-desc');
    const idx = COLS[key];
    rows.sort((a, b) => {{
      const av = a.cells[idx].dataset.val ?? a.cells[idx].textContent.trim();
      const bv = b.cells[idx].dataset.val ?? b.cells[idx].textContent.trim();
      if (key === 'size') return (+av - +bv) * dir;
      return av.localeCompare(bv) * dir;
    }});
    rows.forEach(r => tbody.appendChild(r));
  }});
}});
</script></body></html>""")

# ---------------- PDF report ----------------

def generate_pdf(rows, out, phrase):
    try:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.enums import TA_RIGHT
    except ImportError:
        print("reportlab not installed. Run: sudo dnf install python3-reportlab"
              "  (or apt)", file=sys.stderr)
        return False

    styles = getSampleStyleSheet()
    small = ParagraphStyle('small', parent=styles['Normal'], fontSize=7, leading=9)
    right = ParagraphStyle('right', parent=small, alignment=TA_RIGHT)
    hdr   = ParagraphStyle('hdr', parent=styles['Normal'], fontSize=8,
                           fontName='Helvetica-Bold', textColor=colors.white)
    hdr_r = ParagraphStyle('hdr_r', parent=hdr, alignment=TA_RIGHT)
    title = ParagraphStyle('title', parent=styles['Title'], fontSize=16)

    doc = SimpleDocTemplate(
        out, pagesize=landscape(A4),
        leftMargin=0.8*cm, rightMargin=0.8*cm,
        topMargin=0.8*cm, bottomMargin=0.8*cm)

    story = [
        Paragraph(f"{htmllib.escape(phrase)} — PDF search results", title),
        Paragraph(
            f"Generated: {datetime.datetime.now().isoformat(timespec='seconds')} "
            f"— {len(rows)} match(es)", small),
        Spacer(1, 0.4*cm),
    ]

    data = [[
        Paragraph("Filename ▾", hdr),
        Paragraph("Location", hdr),
        Paragraph("Owner", hdr),
        Paragraph("Date", hdr),
        Paragraph("Size", hdr_r),
    ]]
    for r in rows:
        data.append([
            Paragraph(f"{htmllib.escape(r['filename'])} <i>(p.{r['page']})</i>", small),
            Paragraph(htmllib.escape(truncate_path(r['location'], 55)), small),
            Paragraph(htmllib.escape(r['owner']), small),
            Paragraph(htmllib.escape(r['date']), small),
            Paragraph(r['size_h'], right),
        ])

    tbl = Table(data, colWidths=[6*cm, 12*cm, 2.5*cm, 2.5*cm, 2.5*cm], repeatRows=1)
    style = [
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4a9a9a')),
        ('VALIGN',     (0, 0), (-1, -1), 'TOP'),
        ('GRID',       (0, 0), (-1, -1), 0.3, colors.grey),
        ('LEFTPADDING',  (0, 0), (-1, -1), 3),
        ('RIGHTPADDING', (0, 0), (-1, -1), 3),
        ('TOPPADDING',   (0, 0), (-1, -1), 2),
        ('BOTTOMPADDING',(0, 0), (-1, -1), 2),
    ]
    for i in range(1, len(data)):
        bg = colors.HexColor('#f0fafa') if i % 2 == 1 else colors.HexColor('#e2f4f4')
        style.append(('BACKGROUND', (0, i), (-1, i), bg))
    tbl.setStyle(TableStyle(style))
    story.append(tbl)
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph(
        "Note: PDF has no interactive sorting. Rows sorted by filename. "
        "Open the HTML version for click-to-sort.", small))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph(
        f"Generated by findpdf.py {__version__} — {__author__} &lt;{__email__}&gt;",
        small))
    doc.build(story)
    return True

# ---------------- main ----------------

def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("phrase", nargs="?")
    ap.add_argument("-h", "--help", action=_UsageAction)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--version", action="version",
                    version=f"findpdf.py {__version__}")
    ap.add_argument("--only-pdf",  action="store_true")
    ap.add_argument("--only-html", action="store_true")
    ap.add_argument("--out", default=None)
    ap.add_argument("--gui-notify", action="store_true",
                    help=argparse.SUPPRESS)
    args = ap.parse_args()

    if args.check:
        missing = check_deps()
        sys.exit(1 if missing else 0)

    # GUI context with no phrase: prompt for one
    if not args.phrase and in_nautilus():
        phrase = prompt_for_phrase()
        if phrase is None:
            sys.exit(0)          # user cancelled
        args.phrase = phrase
        args.gui_notify = True

    if not args.phrase:
        print_usage(1)

    if args.only_pdf and args.only_html:
        ap.error("--only-pdf and --only-html are mutually exclusive")

    # Verify deps before escalating
    missing = check_deps(quiet=True)
    if missing:
        check_deps()
        sys.exit(1)

    escalate_if_needed(args, args.phrase)

    # ---- from here we are root ----

    orig = get_orig_user()
    home = orig.pw_dir if orig else "/tmp"
    slug = "".join(c if c.isalnum() or c in "-_" else "_"
                   for c in args.phrase)[:40]
    base = args.out or os.path.join(home, f"findpdf_{slug}")

    print(f"Searching for: {args.phrase!r}", file=sys.stderr)
    matches = run_search(args.phrase)
    print(f"Found {len(matches)} match(es)", file=sys.stderr)
    if not matches:
        sys.exit(1)

    meta = collect_meta([m[0] for m in matches])
    rows = build_rows(matches, meta)

    outputs = []
    html_out = None
    if not args.only_pdf:
        html_out = base + ".html"
        generate_html(rows, html_out, args.phrase)
        outputs.append(html_out)
    if not args.only_html:
        pdf_out = base + ".pdf"
        if generate_pdf(rows, pdf_out, args.phrase):
            outputs.append(pdf_out)

    if orig:
        for o in outputs:
            try:
                os.chown(o, orig.pw_uid, orig.pw_gid)
            except Exception:
                pass

    for o in outputs:
        print(f"Written: {o}", file=sys.stderr)

    # Best-effort: open the HTML report in the user's session if we were
    # invoked from GNOME Files.
    if args.gui_notify and html_out:
        open_report_as_user(orig, html_out)

if __name__ == "__main__":
    main()

