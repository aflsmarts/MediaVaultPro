"""CSV + single-file HTML reports (open report.html in any browser)."""
from __future__ import annotations

import csv
import html
from collections import Counter
from datetime import datetime
from pathlib import Path


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return str(n)


INV_COLS = ["path", "category", "animation", "animation_score", "size", "duration",
            "width", "height", "bitrate_kbps", "vcodec", "rating", "rating_source",
            "low_rated", "quality_issues", "dup_of", "category_reasons",
            "animation_reasons"]


def write_csvs(out: Path, records: list[dict], dupes: list[dict], plan: list[dict] | None):
    with open(out / "inventory.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(INV_COLS)
        for r in records:
            row = []
            for c in INV_COLS:
                v = r.get(c, "")
                if isinstance(v, list):
                    v = "; ".join(v)
                row.append(v)
            w.writerow(row)
    with open(out / "duplicates.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["group", "role", "path", "size", "verified"])
        for i, d in enumerate(dupes, 1):
            w.writerow([i, "keep", d["keeper"], d["size"], d["verified"]])
            for c in d["copies"]:
                w.writerow([i, "extra copy", c, d["size"], d["verified"]])
    if plan is not None:
        with open(out / "plan.csv", "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["src", "dst", "kind", "category", "reason"])
            for s in plan:
                w.writerow([s["src"], s["dst"], s["kind"], s["category"], s["reason"]])


def _table(headers, rows, limit=500):
    h = "".join(f"<th>{html.escape(str(x))}</th>" for x in headers)
    body = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>"
                   for r in rows[:limit])
    more = f"<p class=note>Showing {limit} of {len(rows)} rows. See the CSV for all.</p>" \
        if len(rows) > limit else ""
    return f"<table><thead><tr>{h}</tr></thead><tbody>{body}</tbody></table>{more}"


def write_html(out: Path, records: list[dict], dupes: list[dict], plan: list[dict] | None,
               roots: list[str]) -> Path:
    total = sum(r["size"] for r in records)
    cats = Counter(r["category"] for r in records)
    cat_size = Counter()
    for r in records:
        cat_size[r["category"]] += r["size"]
    anim = Counter(r["animation"] for r in records)
    lowq = [r for r in records if r.get("quality_issues")]
    lowr = [r for r in records if r.get("low_rated")]
    unc = [r for r in records if r.get("animation") == "Uncertain"]
    wasted = sum(d["wasted_bytes"] for d in dupes)

    tiles = [("Video files", f"{len(records):,}"), ("Library size", human(total)),
             ("Duplicate groups", f"{len(dupes):,}"), ("Space wasted by copies", human(wasted)),
             ("Low quality", f"{len(lowq):,}"), ("Low rated", f"{len(lowr):,}")]
    tiles_html = "".join(f"<div class=tile><div class=v>{html.escape(v)}</div>"
                         f"<div class=k>{html.escape(k)}</div></div>" for k, v in tiles)

    cat_rows = [(c, n, human(cat_size[c])) for c, n in cats.most_common()]
    anim_rows = [(a, n) for a, n in anim.most_common()]
    dup_rows = []
    for i, d in enumerate(dupes, 1):
        dup_rows.append((i, "KEEP", d["keeper"], human(d["size"])))
        for c in d["copies"]:
            dup_rows.append((i, "extra", c, human(d["size"])))
    lowq_rows = [(r["path"], "; ".join(r["quality_issues"])) for r in lowq]
    lowr_rows = [(r["path"], r.get("rating"), r.get("rating_source")) for r in lowr]
    unc_rows = [(r["path"], r["animation_score"], "; ".join(r["animation_reasons"])) for r in unc]
    uns_rows = [(r["path"], human(r["size"])) for r in records if r["category"] == "Unsorted"]

    plan_html = ""
    if plan is not None:
        moves = [p for p in plan if p["kind"] == "video"]
        plan_html = (f"<h2>Move plan ({len(moves)} videos, {len(plan) - len(moves)} sidecars)</h2>"
                     "<p class=note>Preview only. Nothing has moved until you run the "
                     "apply step.</p>"
                     + _table(["From", "To", "Why"], [(p["src"], p["dst"], p["reason"]) for p in moves]))

    page = f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8>
<title>Media Library Audit</title><style>
body{{font:14px/1.45 Segoe UI,system-ui,sans-serif;margin:24px;color:#1d1d1f;background:#fafafa}}
h1{{margin:0 0 4px}} h2{{margin-top:32px;border-bottom:1px solid #ddd;padding-bottom:4px}}
.note{{color:#666}} .tiles{{display:flex;flex-wrap:wrap;gap:12px;margin:16px 0}}
.tile{{background:#fff;border:1px solid #e3e3e3;border-radius:8px;padding:12px 16px;min-width:150px}}
.tile .v{{font-size:22px;font-weight:600}} .tile .k{{color:#666}}
table{{border-collapse:collapse;width:100%;background:#fff;font-size:13px}}
th,td{{border:1px solid #e6e6e6;padding:4px 8px;text-align:left;vertical-align:top;word-break:break-all}}
th{{background:#f0f0f0}}
</style></head><body>
<h1>Media Library Audit</h1>
<p class=note>{html.escape(', '.join(roots))} &middot; {datetime.now():%Y-%m-%d %H:%M}</p>
<div class=tiles>{tiles_html}</div>
<h2>Categories</h2>{_table(["Category", "Files", "Size"], cat_rows)}
<h2>Live-action vs. animation</h2>{_table(["Type", "Files"], anim_rows)}
<h2>Exact duplicates</h2>{_table(["Group", "Role", "Path", "Size"], dup_rows)}
<h2>Low quality (movies & TV)</h2>{_table(["Path", "Issues"], lowq_rows)}
<h2>Low rated movies</h2>{_table(["Path", "Rating", "Source"], lowr_rows)}
<h2>Animation uncertain (please check)</h2>{_table(["Path", "Score", "Signals"], unc_rows)}
<h2>Unsorted (no strong clue)</h2>{_table(["Path", "Size"], uns_rows)}
{plan_html}
</body></html>"""
    path = out / "report.html"
    path.write_text(page, encoding="utf-8")
    return path
