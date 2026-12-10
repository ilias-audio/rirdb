"""The home page, the one page to read: what RIRDB is, ways in, how it works, the guide and the about sections."""

from __future__ import annotations

from collections import Counter

from rirdb import client
from rirdb.select import by_dataset, download_text, human, plural, select
from rirdb.site import words
from rirdb.site.guide import about_sections, guide_sections
from rirdb.site.layout import e, page

# The search shown in the terminal: the first of these that finds IRs in the release.
EXAMPLES = [{"format": "binaural", "grade": "A"}, {"grade": "A"}, {}]


def terminal() -> str:
    """What `rirdb search --format binaural --grade A` prints, run on the release when the site is built."""
    for example in EXAMPLES:
        sel = select(**example)
        if not sel.table.empty:
            break
    t = sel.table
    options = "".join(f" --{k} {v}" for k, v in example.items())
    s = sel.sizes()
    plan = sel.plan()
    rows = by_dataset(t, plan).head(5)
    width = max(len(d) for d in rows.index)
    lines = [f'<span class="prompt">$</span> rirdb search{options}',
             f'{plural(len(t), "IR")} in {plural(t["space"].nunique(), "space")} from '
             f'{plural(t["dataset"].nunique(), "dataset")} (release {client.version()})', ""]
    lines += [f'{e(d.ljust(width))}  {r["irs"]:>5,} IRs  {r["spaces"]:>2} {"space " if r["spaces"] == 1 else "spaces"}  {e(r["licence"])}' for d, r in rows.iterrows()]
    if len(t["dataset"].unique()) > len(rows):
        lines.append(f'<span class="faint">… and {t["dataset"].nunique() - len(rows)} more datasets</span>')
    lines += ["", f'<b>Download</b>  {e(download_text(plan["size_bytes"]))}, each download taken whole',
              f'<b>As WAV</b>    {human(s.output_bytes)}', ""]
    # the get example, and what it writes: --max-archive keeps the download small
    get = {**example, "balance": "space", "n": 200, "max_archive": "500MB"}
    got, hand, n_out = select(**get).without_by_hand()
    lines += ['<span class="prompt">$</span> rirdb get' + "".join(f" --{k.replace('_', '-')} {v}" for k, v in get.items()),
              f'<span class="faint">{len(got.table):,} IRs, every room equally likely. '
              f'Download: {e(download_text(got.plan()["size_bytes"]))}.</span>',
              '<span class="faint">One folder with irs.csv, LICENSES.md, references.bib and selection.lock.</span>']
    if hand:
        lines.append(f'<span class="faint">Left out: {n_out} IRs that rirdb can\'t download (see --from).</span>')
    return f'<pre class="terminal" aria-label="An example in the terminal">{chr(10).join(lines)}</pre>'


def home(search: dict, n_irs: int) -> str:
    """The one page to read: what RIRDB is and ways in, how it works, then the guide and the about sections
    (guide.py), under a bar of the sections that stays in view."""
    ds, sp = search["datasets"], search["spaces"]
    measured = sum(d["status"] == "measured" for d in ds)
    rooms = sum(s["rooms"] for s in sp)
    kind_count = Counter(k for s in sp for k in [s["kind"]] * s["rooms"])
    prov_count = Counter(p for d in ds for p in d["provides"])
    # the datasets each link lists, counted as the datasets page counts them (site.js): a measured dataset by its
    # IRs (mono: also the W channel of an Ambisonic room without a mono layout), the others by their pages
    c = {k: i for i, k in enumerate(search["columns"])}
    rows = {i: [] for i in range(len(ds))}
    for r in search["counts"]:
        rows[sp[r[c["space"]]]["d"]].append(r)

    def listed(irs_ok, page_ok) -> int:
        return sum(any(irs_ok(r) for r in rows[i]) if d["status"] == "measured" else page_ok(d) for i, d in enumerate(ds))
    fmt_count = {f: listed(lambda r, f=f: r[c["format"]] == f or (f == "mono" and r[c["mono_w"]]),
                           lambda d, f=f: f in d["formats"]) for f in words.SEARCH_FORMATS}
    use_count = {u: listed(lambda r, u=u: r[c["primary"]] and r[c[u]], lambda d, u=u: d["uses"][u] == "yes")
                 for u in ("commercial", "training", "redistribute")}
    browse = [
        ("By format", [(f"datasets.html?format={f}", words.FORMATS[f], f"{fmt_count[f]} datasets") for f in words.SEARCH_FORMATS]),
        ("By kind of space", [(f"datasets.html?kind={k}&amp;tab=get", label, plural(kind_count[k], "room"))
                              for k, label in words.KINDS.items()]),
        ("By what you may do", [
            ("datasets.html?use=commercial", "Commercial use allowed", f'{use_count["commercial"]} datasets'),
            ("datasets.html?use=training", "Machine learning allowed", f'{use_count["training"]} datasets'),
            ("datasets.html?use=redistribute", "Redistribution allowed", f'{use_count["redistribute"]} datasets'),
            ("datasets.html?provides=positions", "With source and receiver positions", f'{prov_count["positions"]} datasets'),
            ("datasets.html?provides=geometry", "With a 3D model or plans", f'{prov_count["geometry"]} datasets')]),
    ]
    browse_html = "".join(
        f'<div><h3>{e(title)}</h3><ul>' + "".join(f'<li><a href="{href}">{e(label)}</a><span>{e(count)}</span></li>'
                                                  for href, label, count in items) + "</ul></div>" for title, items in browse)
    numbers = [(len(ds), "datasets catalogued"), (measured, "measured by RIRDB"), (n_irs, "impulse responses"),
               (rooms, "rooms and other spaces")]
    sections = [("top", "RIRDB"), ("inside", "What's inside"), ("how", "How it works"), ("start", "Get started"),
                ("choose", "Choose what you get"), ("glossary", "Glossary"), ("cite", "Cite"), ("about", "About")]
    body = f"""
<section class="hero" id="top"><div class="wrap">
<h1>Room impulse responses from {len(ds)} public datasets, in one place</h1>
<p class="lead">Find IRs by format, licence, room and reverberation time. See what each dataset contains, and what a
selection gives you, before you download it. Get them as one checked folder, with their licences and citations.</p>
<p class="cta"><a class="button" href="datasets.html">Explore the datasets</a>
<a href="#start">or start with the guide</a></p>
<dl class="numbers">{"".join(f"<div><dt>{e(t)}</dt><dd>{n:,}</dd></div>" for n, t in numbers)}</dl>
</div></section>

<nav class="sectionbar" aria-label="On this page"><div class="wrap">{"".join(f'<a href="#{a}">{t}</a>' for a, t in sections)}</div></nav>

<section class="browse" id="inside"><div class="wrap"><h2>What's inside</h2><div class="browse-grid">{browse_html}</div></div></section>

<section class="how" id="how"><div class="wrap how-grid">
<div class="steps"><h2>How it works</h2>
<div><span class="n">Find</span><p>Filter the datasets by what they contain, when they were published and what their
licence allows; pick the ones you want or leave some out.</p></div>
<div><span class="n">Check</span><p>Every measured dataset has its reverberation time per octave, direct-to-reverberant
ratio, clarity and a decay-quality grade, all measured the same way, and what its authors publish about the rooms.
<a href="datasets.html?tab=get">What you get</a> shows the reverberation times, rooms and datasets of a selection
before you download it.</p></div>
<div><span class="n">Get</span><p><code>pip install rirdb</code>, then the command the page writes. Every file is
downloaded from its authors' site and checked against its checksum; every IR is checked against the hash of its
samples.</p></div></div>
{terminal()}
</div></section>
{guide_sections()}
{about_sections(len(ds), measured, n_irs)}"""
    return page("RIRDB: room impulse response datasets", body)
