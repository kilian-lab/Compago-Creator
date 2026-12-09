"""Data Center rules without Qt: typed values, CSV in/out, filters, statistics, chart series.

A dataset has columns [{"name": "Datum", "type": "date"}, {"name": "Aufrufe", "type": "number"}]
and rows {column name: value}. Types: text, number, date ('YYYY-MM-DD').
"""

import csv
import io
import re
import statistics
from datetime import date
from compago.i18n import tr

TYPES = [("text", tr("Text")), ("number", tr("Zahl")), ("date", tr("Datum"))]
TYPE_LABEL = dict(TYPES)


def parse_number(text):
    """'1.234,5' / '1234.5' / '2.000' (German thousands) / '12 %' -> float; '' -> None;
    garbage -> ValueError. A lone dot followed by exactly three digits counts as a
    thousands separator, because Compago is German ('0.125' therefore reads as 125)."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        return float(text)
    t = str(text).strip().replace("%", "").replace(" ", "").replace(" ", "")
    if not t:
        return None
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", t):   # German thousands: "2.000" = 2000
        t = t.replace(".", "")
    return float(t)


def parse_date(text):
    """'2026-11-29' or '29.11.2026' -> '2026-11-29'; '' -> None."""
    t = (str(text) if text is not None else "").strip()
    if not t:
        return None
    if "." in t:
        d, m, y = t.split(".")[:3]
        return date(int(y), int(m), int(d)).isoformat()
    return date.fromisoformat(t[:10]).isoformat()


def parse(value, kind):
    if kind == "number":
        return parse_number(value)
    if kind == "date":
        return parse_date(value)
    return "" if value is None else str(value)


def show(value, kind):
    """For the table: 1234.5 -> '1234,5', '2026-11-29' -> '29.11.2026'."""
    if value in (None, ""):
        return ""
    if kind == "number":
        return (f"{value:.0f}" if float(value).is_integer() else f"{value:.2f}".rstrip("0")).replace(".", ",")
    if kind == "date":
        d = date.fromisoformat(value)
        return f"{d.day:02d}.{d.month:02d}.{d.year}"
    return str(value)


def infer_type(values):
    filled = [v for v in values if str(v).strip()]
    if not filled:
        return "text"
    for kind in ("number", "date"):
        try:
            for v in filled:
                parse(v, kind)
            return kind
        except (ValueError, TypeError):
            continue
    return "text"


def read_csv(text):
    """CSV text -> (columns, rows). Separator ; or , is detected; types are guessed."""
    sample = text[:2048]
    delimiter = ";" if sample.count(";") >= sample.count(",") else ","
    reader = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    reader = [r for r in reader if any(cell.strip() for cell in r)]
    if not reader:
        raise ValueError(tr("Die Datei ist leer"))
    header = [h.strip() or f"Spalte {i + 1}" for i, h in enumerate(reader[0])]
    seen, names = set(), []
    for h in header:                                    # unique column names
        name, n = h, 2
        while name.lower() in seen:
            name, n = f"{h} {n}", n + 1
        seen.add(name.lower())
        names.append(name)
    raw = [r + [""] * (len(names) - len(r)) for r in reader[1:]]
    columns = [{"name": name, "type": infer_type([r[i] for r in raw])} for i, name in enumerate(names)]
    rows = [{c["name"]: parse(r[i], c["type"]) for i, c in enumerate(columns)} for r in raw]
    return columns, rows


def write_csv(columns, rows):
    """German-friendly CSV: ';' separator, decimal comma, dates as DD.MM.YYYY."""
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\n")
    w.writerow([c["name"] for c in columns])
    for row in rows:
        w.writerow([show(row.get(c["name"]), c["type"]) for c in columns])
    return out.getvalue()


def filter_rows(rows, query="", column=None, op=None, value=None, columns=None):
    """Text search over all cells, plus an optional column condition (=, >, <, enthält)."""
    q = (query or "").strip().lower()
    out = [r for r in rows if not q or any(q in show(v, "text").lower() for v in r.values())]
    if column and op and value not in (None, ""):
        kind = next((c["type"] for c in columns or [] if c["name"] == column), "text")
        try:
            target = parse(value, kind)
        except (ValueError, TypeError):
            return []
        def keep(r):
            v = r.get(column)
            if v in (None, ""):
                return False
            if op == "enthält":
                return str(target).lower() in str(v).lower()
            if op == "=":
                return v == target
            return v > target if op == ">" else v < target
        out = [r for r in out if keep(r)]
    return out


def stats(rows, column):
    """Count, sum, average, min, max, median of a number column (missing values skipped)."""
    values = [r.get(column) for r in rows if isinstance(r.get(column), (int, float))]
    if not values:
        return {"count": 0}
    return {"count": len(values), "sum": sum(values), "avg": statistics.fmean(values),
            "min": min(values), "max": max(values), "median": statistics.median(values)}


def series(rows, x_column, y_column, aggregate="sum"):
    """[(x, y)] sorted by x; equal x values are combined (sum/avg/count)."""
    groups = {}
    for r in rows:
        x, y = r.get(x_column), r.get(y_column)
        if x in (None, ""):
            continue
        groups.setdefault(x, []).append(y if isinstance(y, (int, float)) else None)
    out = []
    for x in sorted(groups, key=lambda v: (isinstance(v, str), v)):
        ys = [v for v in groups[x] if v is not None]
        if aggregate == "count":
            out.append((x, float(len(groups[x]))))
        elif ys:
            out.append((x, sum(ys) / len(ys) if aggregate == "avg" else sum(ys)))
    return out
