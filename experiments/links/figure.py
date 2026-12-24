"""Render the release warning audit using the two saved aggregate reports."""
from collections import Counter
import json
from pathlib import Path

ROOT = Path(__file__).parent
GROUPS = [
    ("Review candidates", "#0d6957", ("other-anchor", "slash-after-file", "parenthesized-url")),
    ("Includes or generators", "#356288", ("included-heading", "generated-page")),
    ("Test sources", "#935128", ("test-tree",)),
    ("Declared IDs", "#67528a", ("explicit-id",)),
]


def totals(name, *, exclude_tests=False):
    projects = json.loads((ROOT / name).read_text(encoding="utf-8"))["projects"]
    counts = Counter()
    for project in projects.values():
        for interval in project["intervals"]:
            row = interval["excluding_tests"] if exclude_tests else interval
            counts.update(row["new_evidence"])
    values = [sum(counts[key] for key in keys) for _, _, keys in GROUPS]
    if sum(values) != sum(counts.values()):
        raise ValueError("An evidence group is missing from the figure.")
    return values


def render():
    rows = [
        ("Initial checker", totals("before.json")),
        ("Revised checker", totals("after.json")),
        ("Excluding tests", totals("after.json", exclude_tests=True)),
    ]
    desc = " ".join(f"{name}. " + ", ".join(
        f"{value} {group[0].lower()}" for value, group in zip(values, GROUPS)
    ) + "." for name, values in rows)
    svg = [f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 355" role="img" aria-labelledby="title desc">
<title id="title">Where did the new warnings come from?</title>
<desc id="desc">{desc}</desc>
<rect width="900" height="355" rx="16" fill="#f6f4eb"/>
<g font-family="Arial, sans-serif" fill="#143f38">
<text x="32" y="35" font-size="13" letter-spacing="2" font-weight="bold">INKDIFF   /   SIX RELEASE COMPARISONS</text>
<text x="32" y="78" font-size="32" font-family="Georgia, serif">Where did the new warnings come from?</text>''']
    for x, (title, color, _) in zip((32, 241, 491, 679), GROUPS):
        svg.append(f'<rect x="{x}" y="104" width="14" height="14" rx="3" fill="{color}"/>')
        svg.append(f'<text x="{x + 22}" y="117" font-size="16">{title}</text>')
    scale = 600 / max(map(lambda row: sum(row[1]), rows))
    for y, (label, values) in zip((165, 216, 267), rows):
        svg.append(f'<text x="32" y="{y+6}" font-size="18">{label}</text>')
        x = 205
        for value, (_, color, _) in zip(values, GROUPS):
            if value:
                width = value * scale
                svg.append(f'<rect x="{x:.3f}" y="{y-16}" width="{width:.3f}" height="32" fill="{color}"/>')
                svg.append(f'<text x="{x + width/2:.3f}" y="{y+6}" font-size="17" text-anchor="middle" fill="white">{value}</text>')
                x += width
        svg.append(f'<text x="{x+13:.3f}" y="{y+6}" font-size="19" font-weight="bold">{sum(values)}</text>')
    svg.append('''<path d="M32 303h836" stroke="#c9d2c8"/>
<text x="32" y="333" font-size="16">Each warning counts one occurrence. The last row repeats the revised scan without test sources.</text>
</g></svg>''')
    return "\n".join(svg) + "\n"


if __name__ == "__main__":
    print(render(), end="")
