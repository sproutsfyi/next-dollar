"""Safe file intake: reads CSV, TSV and XLSX exports on this computer.

Every file is treated as hostile until checked:
- real type from the first bytes, never the extension alone
- size, row, column and cell-length caps
- XLSX: zip-bomb checks, macros refused, formulas never evaluated
- text cells that start with = + - @ (spreadsheet formulas) are neutralized
- text that looks like instructions to an AI is flagged and replaced
Nothing here touches the network.
"""
from __future__ import annotations

import csv
import io
import os
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .errors import NextDollarError

MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_UNZIPPED_BYTES = 200 * 1024 * 1024
MAX_ZIP_RATIO = 100
MAX_ROWS = 1_000_000
MAX_COLS = 300
MAX_CELL = 1000
MAX_FILES = 20
ALLOWED_EXT = {".csv", ".tsv", ".txt", ".xlsx"}

_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
_INJECTION = re.compile(
    r"(ignore (all |any )?(previous|prior|above) (instructions|prompts?)|system prompt|you are (now )?(an?|the) "
    r"(ai|assistant|model)|disregard (the|all|your)|<\s*/?\s*(script|system|instructions?)\b|\{\{|\}\}|"
    r"\bassistant\s*:|\buser\s*:|\btool_call|\bfunction_call|execute (this|the following)|run this command|"
    r"curl\s+https?://|rm\s+-rf|base64\s*-d|exfiltrat|api[_ ]?key)",
    re.IGNORECASE,
)
_NUM_RE = re.compile(r"^\(?-?[\d.,\s]+\)?%?$")


@dataclass
class Table:
    path: str
    frame: pd.DataFrame
    issues: list[str] = field(default_factory=list)
    flagged_cells: int = 0
    formula_cells: int = 0


def _check_path(raw: str) -> Path:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 1024 or "\x00" in raw:
        raise NextDollarError("bad_path", "File paths must be plain text.")
    p = Path(os.path.expanduser(raw.strip()))
    try:
        p = p.resolve(strict=True)
    except (OSError, RuntimeError):
        raise NextDollarError("not_found", f"File not found: {Path(raw).name}") from None
    if not p.is_file():
        raise NextDollarError("not_a_file", f"Not a regular file: {p.name}")
    if p.suffix.lower() not in ALLOWED_EXT:
        raise NextDollarError("bad_type", f"{p.name}: only CSV, TSV and XLSX exports are accepted.")
    size = p.stat().st_size
    if size == 0:
        raise NextDollarError("empty", f"{p.name} is empty.")
    if size > MAX_FILE_BYTES:
        raise NextDollarError("too_big", f"{p.name} is over {MAX_FILE_BYTES // (1024 * 1024)} MB. Export a shorter date range.")
    return p


def _decode(data: bytes, name: str) -> str:
    if data.startswith(b"\xff\xfe") or data.startswith(b"\xfe\xff"):
        return data.decode("utf-16")
    if b"\x00" in data[:8192]:
        raise NextDollarError("binary", f"{name} looks like a binary file, not a text export.")
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise NextDollarError("encoding", f"{name}: unreadable text encoding.")


def _read_text_table(p: Path) -> list[list[str]]:
    text = _decode(p.read_bytes(), p.name)
    sample = text[:20000]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delim = dialect.delimiter
    except csv.Error:
        delim = "\t" if p.suffix.lower() == ".tsv" else ","
    csv.field_size_limit(MAX_CELL * 20)
    rows = []
    try:
        for i, row in enumerate(csv.reader(io.StringIO(text), delimiter=delim)):
            if i >= MAX_ROWS + 20:
                raise NextDollarError("too_many_rows", f"{p.name} has over {MAX_ROWS:,} rows. Export weekly or a shorter range.")
            if len(row) > MAX_COLS:
                raise NextDollarError("too_many_columns", f"{p.name} has over {MAX_COLS} columns.")
            rows.append(row)
    except csv.Error:
        raise NextDollarError("bad_csv", f"{p.name} isn't a valid CSV file.") from None
    return rows


def _read_xlsx(p: Path) -> list[list[str]]:
    with open(p, "rb") as f:
        if f.read(4) != b"PK\x03\x04":
            raise NextDollarError("bad_xlsx", f"{p.name} is not a real Excel workbook.")
    try:
        with zipfile.ZipFile(p) as z:
            infos = z.infolist()
            if len(infos) > 2000:
                raise NextDollarError("bad_xlsx", f"{p.name} has too many parts to be a normal export.")
            total = sum(i.file_size for i in infos)
            packed = max(sum(i.compress_size for i in infos), 1)
            if total > MAX_UNZIPPED_BYTES or total / packed > MAX_ZIP_RATIO:
                raise NextDollarError("zip_bomb", f"{p.name} expands to an unsafe size and was refused.")
            names = {i.filename.lower() for i in infos}
            if any("vbaproject" in n or n.endswith(".bin") for n in names):
                raise NextDollarError("macros", f"{p.name} contains macros or embedded programs and was refused.")
            if any(".." in n or n.startswith("/") for n in names):
                raise NextDollarError("bad_xlsx", f"{p.name} has unsafe internal paths.")
    except zipfile.BadZipFile:
        raise NextDollarError("bad_xlsx", f"{p.name} is not a valid Excel workbook.") from None
    import defusedxml  # noqa: F401  (hardens the XML parser against entity attacks)
    from defusedxml.common import DefusedXmlException
    import openpyxl
    try:
        openpyxl.reader.excel.warnings.simplefilter("ignore")
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True, keep_links=False)
    except DefusedXmlException:
        raise NextDollarError("bad_xlsx", f"{p.name} contains unsafe XML and was refused.") from None
    except Exception:
        raise NextDollarError("bad_xlsx", f"{p.name} could not be opened as a workbook.") from None
    try:
        ws = wb.worksheets[0]
        rows = []
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            if i >= MAX_ROWS + 20:
                raise NextDollarError("too_many_rows", f"{p.name} has over {MAX_ROWS:,} rows.")
            if len(row) > MAX_COLS:
                row = row[:MAX_COLS]
            rows.append(["" if v is None else str(v) for v in row])
    finally:
        wb.close()
    return rows


def clean_cell(value: str) -> tuple[str, bool, bool]:
    """Returns (safe_text, was_formula, was_injection)."""
    v = str(value).replace("\x00", "").strip()
    if len(v) > MAX_CELL:
        v = v[:MAX_CELL]
    formula = False
    if v.startswith(_FORMULA_START) and not _NUM_RE.match(v.replace("$", "").replace("€", "").replace("£", "")):
        formula = True
        v = "'" + v.lstrip("=+@\t\r")
    injection = bool(_INJECTION.search(v))
    return v, formula, injection


def _header_row(rows: list[list[str]], known: set[str]) -> int:
    best, best_hits = 0, -1
    for i, row in enumerate(rows[:15]):
        hits = sum(1 for c in row if norm(c) in known)
        if hits > best_hits:
            best, best_hits = i, hits
    return best


def norm(name: str) -> str:
    n = re.sub(r"\s+", " ", str(name).strip().lower().lstrip("\ufeff"))
    return n.strip('"').strip()


def read_table(raw_path: str, known_headers: set[str]) -> Table:
    p = _check_path(raw_path)
    rows = _read_xlsx(p) if p.suffix.lower() == ".xlsx" else _read_text_table(p)
    rows = [r for r in rows if any(str(c).strip() for c in r)]
    if len(rows) < 2:
        raise NextDollarError("no_rows", f"{p.name} has no data rows.")
    h = _header_row(rows, known_headers)
    header = [norm(c) or f"col_{i}" for i, c in enumerate(rows[h])]
    seen: dict[str, int] = {}
    for i, c in enumerate(header):
        if c in seen:
            seen[c] += 1
            header[i] = f"{c}__{seen[c]}"
        else:
            seen[c] = 0
    body = rows[h + 1:]
    if len(body) > MAX_ROWS:
        raise NextDollarError("too_many_rows", f"{p.name} has over {MAX_ROWS:,} rows.")
    width = len(header)
    t = Table(path=p.name, frame=pd.DataFrame())
    clean_rows = []
    for r in body:
        r = (list(r) + [""] * width)[:width]
        out = []
        for c in r:
            v, f, inj = clean_cell(c)
            t.formula_cells += f
            if inj:
                t.flagged_cells += 1
                v = "[flagged text removed]"
            out.append(v)
        clean_rows.append(out)
    t.frame = pd.DataFrame(clean_rows, columns=header)
    if t.formula_cells:
        t.issues.append(f"{t.formula_cells} cell(s) looked like spreadsheet formulas and were stored as plain text.")
    if t.flagged_cells:
        t.issues.append(f"{t.flagged_cells} cell(s) contained text that looked like instructions to an AI; it was removed.")
    return t


def to_number(series: pd.Series) -> pd.Series:
    s = series.astype(str).str.strip()
    s = s.str.replace("'", "", regex=False)
    neg = s.str.match(r"^\(.*\)$")
    s = s.str.replace(r"[\$€£¥₹,\s%()]|[A-Z]{3}$", "", regex=True)
    s = s.replace({"": "0", "--": "0", "-": "0", "nan": "0", "None": "0", "N/A": "0", "n/a": "0"})
    out = pd.to_numeric(s, errors="coerce")
    out[neg] = -out[neg]
    return out
