#!/usr/bin/env python3
"""Download the files listed in a dataset folder's sources.csv.

Each folder that uses this script has a sources.csv with columns:
  file     name to save the file under in the folder
  url      where to download it from
  extract  for a .zip download, the name of the member to save as `file`
           (blank: save the download as-is)
  link_pattern  optional regular expression. If set, `url` is a web page:
           the script downloads it, takes the first match of the pattern
           as the file's address, and downloads that. Use it where the
           source changes its file address on every update.

Files are saved unmodified (a zip member is written byte-for-byte). After a
full run the script rewrites the folder's MANIFEST.csv (file, bytes, sha256)
and LAST_REFRESH.txt. Standard library only.

Before replacing a stored file, each download is checked: its first bytes must
match its file type (zip, xlsx, xls, or text rather than an HTML page for csv),
and it must be at least MIN_SIZE_RATIO of the stored file's size. A download
that fails either check is reported as a failure and the stored file is kept.
Sources sometimes answer with an error page or a truncated file and a success
status.

Usage:
  python scripts/fetch_sources.py FOLDER [FOLDER ...]
  python scripts/fetch_sources.py --all     # every folder with a sources.csv
"""
import csv, hashlib, io, os, re, sys, time, urllib.error, urllib.request, zipfile
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "economic-history-data refresh (https://github.com/UstDoesTech/economic-history-data)"
MIN_SIZE_RATIO = 0.5
MAGIC = {".zip": b"PK\x03\x04", ".xlsx": b"PK\x03\x04", ".xls": b"\xd0\xcf\x11\xe0"}


def check(name, data, base):
    """Raise ValueError if `data` does not look like a good copy of file `name`."""
    ext = os.path.splitext(name)[1].lower()
    if ext in MAGIC and not data.startswith(MAGIC[ext]):
        raise ValueError(f"not a {ext} file (starts {data[:16]!r})")
    if ext == ".csv" and data.lstrip()[:1] == b"<":
        raise ValueError("looks like an HTML page, not CSV")
    old = os.path.join(base, name)
    if os.path.exists(old):
        size = os.path.getsize(old)
        if size and len(data) < MIN_SIZE_RATIO * size:
            raise ValueError(f"download is {len(data)} bytes against {size} stored; kept the stored file")


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(10 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3:
                raise
            time.sleep(10 * (attempt + 1))


def refresh(folder):
    base = os.path.join(ROOT, folder)
    with open(os.path.join(base, "sources.csv"), newline="") as fh:
        rows = list(csv.DictReader(fh))
    failed = []
    for r in rows:
        try:
            url = r["url"]
            if r.get("link_pattern"):
                page = download(url).decode("utf-8", "replace")
                m = re.search(r["link_pattern"], page)
                if not m:
                    raise ValueError("link_pattern not found on page")
                url = m.group(0)
            data = download(url)
            if r.get("extract"):
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    data = z.read(r["extract"])
            if not data:
                raise ValueError("empty download")
            check(r["file"], data, base)
            with open(os.path.join(base, r["file"]), "wb") as out:
                out.write(data)
            print("ok", folder, r["file"], len(data), flush=True)
        except Exception as e:  # keep going; report at the end
            failed.append((r["file"], repr(e)))
            print("FAILED", folder, r["file"], e, flush=True)
        time.sleep(1)

    names = sorted(r["file"] for r in rows if os.path.exists(os.path.join(base, r["file"])))
    with open(os.path.join(base, "MANIFEST.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "bytes", "sha256"])
        for n in names:
            b = open(os.path.join(base, n), "rb").read()
            w.writerow([n, len(b), hashlib.sha256(b).hexdigest()])
    if not failed:
        with open(os.path.join(base, "LAST_REFRESH.txt"), "w") as fh:
            fh.write(date.today().isoformat() + "\n")
    return failed


def main(argv):
    if argv == ["--all"]:
        folders = sorted(d for d in os.listdir(ROOT)
                         if os.path.isfile(os.path.join(ROOT, d, "sources.csv")))
    else:
        folders = argv
    if not folders:
        sys.exit(__doc__)
    failures = {f: refresh(f) for f in folders}
    failures = {f: v for f, v in failures.items() if v}
    if failures:
        print("failures:", failures)
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
