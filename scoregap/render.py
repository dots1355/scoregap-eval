"""Render a static, self-contained report with no network requirements."""
from fractions import Fraction
from html import escape
from .core import Comparison, Run


def pct(value: Fraction | None, *, signed: bool = False) -> str:
    if value is None:
        return "—"
    number = float(value * 100)
    return f"{number:+.1f}" if signed else f"{number:.1f}%"


def table(headers: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    heading = "".join(f'<th scope="col">{escape(head)}</th>' for head in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(value)}</td>" for value in row) + "</tr>"
        for row in rows
    )
    return f'<div class="scroll"><table><thead><tr>{heading}</tr></thead><tbody>{body}</tbody></table></div>'


def render(runs: tuple[Run, ...], pairs: tuple[Comparison, ...]) -> str:
    score_rows = [
        (r.name, f"{r.observed} / {r.total}", str(r.missing),
         pct(r.observed_rate), pct(r.low), pct(r.high))
        for r in runs
    ]
    detail_rows = [
        (p.a.name, p.b.name, f"{pct(p.low, signed=True)} to {pct(p.high, signed=True)} pp",
         p.verdict, "Yes" if p.can_reverse else "No")
        for p in pairs
    ]
    scores = table(("Run", "Known outcomes", "Unknown", "Known-only score", "Fixed-roster floor", "Ceiling"), score_rows)
    details = table(("Run A", "Run B", "A − B", "Possible result", "Can flip known-only lead?"), detail_rows)
    flips = sum(p.can_reverse for p in pairs)
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scoregap · Benchmark coverage</title>
<style>
:root {{ color-scheme: light; color:#13223b; background:#f3f6fc; font: 16px system-ui,sans-serif; }}
body {{ margin:0; }}
main {{ max-width:1024px; margin:auto; padding:clamp(18px,5vw,62px); }}
header {{ color:#fff; background:#142d61; padding:clamp(24px,4vw,48px); border-radius:20px; }}
h1 {{ margin:.12em 0; font-size:clamp(36px,8vw,65px); letter-spacing:-.06em; }}
h2 {{ margin-top:2em; letter-spacing:-.03em; }}
.eyebrow {{ text-transform:uppercase; letter-spacing:.13em; font-size:.75rem; font-weight:700; color:#aee8eb; }}
.badge {{ display:inline-block; padding:8px 13px; border-radius:9px; background:#e1f7f4; color:#083f43; font-weight:700; }}
.scroll {{ overflow:auto; border:1px solid #dce4f0; border-radius:12px; background:white; }}
table {{ width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }}
th,td {{ padding:12px 14px; border-bottom:1px solid #dce4f0; text-align:left; }}
th {{ background:#eaf1fb; font-size:.85rem; }}
tr:last-child td {{ border-bottom:0; }}
p {{ line-height:1.55; }}
footer {{ margin-top:2em; color:#415170; }}
</style><main>
<header><div class="eyebrow">Fixed-roster audit</div><h1>Scoregap</h1>
<p>Could missing results change who won?</p>
<span class="badge">{flips} of {len(pairs)} pairwise leads could flip</span></header>
<h2>Coverage and score bounds</h2>{scores}
<h2>Head-to-head</h2>{details}
<footer>Bounds treat unknown outcomes as either pass or fail; known failures never change.
They are not statistical confidence intervals. If a benchmark counts missing cases as failures, use the fixed-roster floor.
Verdicts use exact arithmetic; displayed values are rounded.</footer></main></html>"""
