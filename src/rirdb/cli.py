"""`rirdb`: find room impulse responses, and get them as one folder.

    rirdb search ...        what a selection holds, and what it costs to download (nothing is downloaded)
    rirdb info <dataset>    one dataset: licence, sizes, spaces, quality, what a cap leaves out
    rirdb get ...           download, verify, and write the output folder

The maintainer commands are under `rirdb dev` (dev_cli.py).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from rirdb.dev_cli import dev_app

app = typer.Typer(no_args_is_help=True, add_completion=False,
                  help="Find room impulse responses across public datasets, and get them as one folder.")
app.add_typer(dev_app, name="dev")
console = Console()

# The filters of `search` and `get` (release-1.0.md, A2), written once.
USE = typer.Option(None, "--use", help="Keep IRs whose licence allows it: research, commercial, training, redistribute.")
FORMAT = typer.Option(None, "--format", help="mono, stereo, binaural or ambisonic. Without it: every format, "
                                             "one layout per space.")
ORIGIN = typer.Option("any", "--origin", help="measured, simulated, device, or any.")
GRADE = typer.Option("any", "--grade", help="The lowest grade kept: S, A, B, C, D, or any (A means A or better).")
DATASET = typer.Option(None, "--dataset", help="Only these datasets (repeat the option for several).")
EXCLUDE = typer.Option(None, "--exclude-dataset", help="Leave these datasets out.")
UNKNOWN = typer.Option(False, "--include-unknown", help="With --use: also keep IRs whose licence does not say.")
FS = typer.Option(None, "--fs", help="The sample rate of the WAV files (default: as published).")
SPACE_TYPE = typer.Option(None, "--space-type", help="Only these kinds of room, e.g. concert_hall or worship "
                                                      "(repeat for several).")
T30 = typer.Option(None, "--t30", help="Reverberation time (rt_mid) range in seconds, e.g. 1.2-2.5, or 2.5- for no "
                                       "upper limit.")
KIND = typer.Option(None, "--kind", help="Only these kinds of space (repeat for several): indoor, outdoor, anechoic, "
                                         "simulated, device. --kind indoor keeps real rooms only.")
PROVIDES = typer.Option(None, "--provides", help="Only datasets whose authors provide this (repeat for several): "
                                                 "dimensions, volume, geometry, materials, positions, images, "
                                                 "reference_acoustics, conditions.")
PER_SPACE = typer.Option(None, "--per-space", help="At most this many IRs of each space (room), spread over its "
                                                     "reverberation times from the shortest to the longest.")
MAX_ARCHIVE = typer.Option(None, "--max-archive", help="Leave out IRs that come in a download (an archive or a big "
                                                         "file, always taken whole) larger than this, e.g. 2GB.")
N = typer.Option(None, "--n", help="Draw this many IRs at random (see --balance).")
BALANCE = typer.Option("none", "--balance", help="What the draw makes equally likely: space, dataset, t30 (short "
                                                 "and long reverbs), or none (every IR).")
YEAR = typer.Option(None, "--year", help="The dataset's year of publication: 2020- (2020 or later), -2015, 2018-2020 "
                                         "or 2024.")
SEED = typer.Option(0, "--seed", help="The seed of the draw, recorded in selection.lock.")
FULL = typer.Option(False, "--full", help="List every dataset, and each known defect and cap in full.")
TOP = 20                     # the datasets `search` lists without --full (the ones with the most IRs)


@app.command()
def search(use: str = USE, format: str = FORMAT, origin: str = ORIGIN, grade: str = GRADE,
           dataset: list[str] = DATASET, exclude_dataset: list[str] = EXCLUDE, include_unknown: bool = UNKNOWN,
           fs: int = FS, space_type: list[str] = SPACE_TYPE, t30: str = T30, provides: list[str] = PROVIDES,
           kind: list[str] = KIND, per_space: int = PER_SPACE, max_archive: str = MAX_ARCHIVE, n: int = N,
           balance: str = BALANCE, seed: int = SEED, year: str = YEAR, full: bool = FULL,
           save: Path = typer.Option(None, "--save", help="Write the selection to this file (a selection.lock): "
                                                          "`rirdb get --lock FILE` gets the same IRs.")) -> None:
    """What a selection holds: IRs, spaces, datasets, licences, grades, and its download size. Nothing is downloaded.

    The same options as `get`, so `search` shows what `get` would fetch, except `get --dataset X` alone, which gives
    every file of X as published (`rirdb info X` gives its size). With --save, the selection is written to a file
    that anyone can give to `rirdb get --lock` to get the same IRs, byte for byte."""
    from rirdb import client
    from rirdb.deliver import write_lock
    from rirdb.select import by_dataset, download_text, grade_split, human, plural, select

    sel = select(use, format, origin, grade, dataset, exclude_dataset, include_unknown, fs, n, balance, seed,
                 space_type, t30, provides, kind, per_space, max_archive, year=year)
    t = sel.table
    console.print(f"[bold]{plural(len(t), 'IR')}[/bold] in {plural(t['space'].nunique(), 'space')} from "
                  f"{plural(t['dataset'].nunique(), 'dataset')} (release {client.version()})")
    if t.empty:
        return
    console.print()
    grades = grade_split(t)
    console.print(grid(grades.loc[:, grades.sum() > 0], "origin"))            # the grades this selection has
    console.print()
    plan = sel.plan()
    rows = by_dataset(t, plan)
    shown = rows if full or len(rows) <= TOP + 5 else rows.head(TOP)
    table = Table(box=None)
    table.add_column("dataset", no_wrap=True)                  # the id to copy: never cut
    table.add_column("IRs", justify="right", no_wrap=True)
    table.add_column("spaces", justify="right", no_wrap=True)
    table.add_column("formats")
    table.add_column("licence")
    table.add_column("download", justify="right", no_wrap=True)
    for d, r in shown.iterrows():
        table.add_row(d, f"{r['irs']:,}", f"{r['spaces']:,}", r["formats"], r["licence"], r["download"])
    console.print(table)
    if len(shown) < len(rows):
        rest = rows.index[len(shown):]
        size = plan.loc[plan["dataset"].isin(rest), "size_bytes"]
        console.print(f"[dim]  ... and {len(rest):,} more datasets: {int(rows.loc[rest, 'irs'].sum()):,} IRs, "
                      f"{download_text(size)}. --full lists them.[/dim]")
    console.print()
    s = sel.sizes()
    facts = [("Download", f"[bold]{download_text(plan['size_bytes'])}[/bold], each download taken whole"),
             ("As WAV", f"[bold]{human(s.output_bytes)}[/bold], the selected IRs as `rirdb get` writes them"),
             *notes(t, full, sel.by_hand())]
    console.print(fact_table(facts))
    if save:                                      # what `rirdb get` would write: without the datasets it can't download
        kept, hand, n_out = sel.without_by_hand()
        left_out = bool(hand) and not kept.table.empty   # only those: the lock keeps them, get asks for --from
        saved = kept.table if left_out else t
        write_lock(save, saved, sel.query, None)
        console.print(f"\nWrote {save}: `rirdb get --lock {save}` gets these {len(saved):,} IRs"
                      + (f" (not the {n_out:,} IRs rirdb can't download)." if left_out else "."))


def notes(t: pd.DataFrame, full: bool, hand: list[str] = ()) -> list[tuple[str, str]]:
    """What to know about a selection, one short paragraph each: the datasets to download by hand, the datasets
    the table holds a sample of (a cap), the IRs with a known defect, the exact copies. A selection from one
    dataset, or --full, is told everything in full; for several datasets, each paragraph names the largest few."""
    from rirdb import client
    from rirdb.select import cap_of, defect_lines, plural

    whole = full or t["dataset"].nunique() == 1
    out = []
    if hand:
        names = ", ".join(hand) if full else largest(hand)
        n = int(t["dataset"].isin(hand).sum())
        then = ("Download the files yourself, then add --from <folder> to `rirdb get`." if n == len(t) else
                f"So `rirdb get` leaves out {plural(n, 'IR')}. To include them, download the files yourself and add "
                "--from <folder>.")
        out.append(("[yellow]By hand[/yellow]", f"rirdb can't download {names} (a browser or a login is needed). "
                                                + then))
    datasets = client.table("datasets").set_index("dataset")
    here = datasets.loc[sorted(t["dataset"].unique())]
    capped = here[here["cap"].notna()].sort_values("n_irs_found", ascending=False)
    if whole:
        out += [("Sampled", " ".join(line.strip() for line in cap_of(d).lines())) for d in capped.index]
    elif len(capped) == 1:
        d, r = capped.index[0], capped.iloc[0]
        out.append(("Sampled", f"Only a fixed sample of {d} is in the table (the same on every machine): "
                               f"{int(r['n_irs']):,} of its {int(r['n_irs_found']):,} IRs. `rirdb info {d}` tells "
                               "what the rest holds."))
    elif len(capped):
        sample = largest([f"{d} {int(r['n_irs']):,} of {int(r['n_irs_found']):,} IRs" for d, r in capped.iterrows()])
        out.append(("Sampled", f"Only a fixed sample of {len(capped)} datasets is in the table (the same on every "
                               f"machine): {sample}. `rirdb info <dataset>` tells what the rest holds; --full tells "
                               "it for each."))
    lines = defect_lines(t)
    if whole:
        out += [("[yellow]Known defect[/yellow]", escape(line)) for line in lines]
    elif lines:
        hit = t.loc[t["known_defect"].fillna("").ne(""), "dataset"].value_counts()
        out.append(("[yellow]Known defects[/yellow]",
                    f"{plural(int(hit.sum()), 'IR')} from {plural(len(hit), 'dataset')} "
                    f"{'has' if hit.sum() == 1 else 'have'} a known defect, so they are graded D (--grade C leaves "
                    f"them out): {largest([f'{d} {n:,}' for d, n in hit.items()])}. `rirdb info <dataset>` tells "
                    "what it is" + ("." if len(lines) == 1 else "; --full tells each.")))
    copies = int((t["duplicate_of"] != "").sum())
    if copies:
        out.append(("Copies", f"{plural(copies, 'IR')} {'is an exact copy' if copies == 1 else 'are exact copies'} "
                    "of another IR (column duplicate_of)."))
    return out


def largest(items: list[str], k: int = 5) -> str:
    """The first k items, and how many more: 'a 3, b 2, c 1' or 'a 9, b 8, c 7, d 6, e 5 and 7 more'."""
    return ", ".join(items) if len(items) <= k + 1 else ", ".join(items[:k]) + f" and {len(items) - k} more"


def fact_table(facts: list[tuple[str, str]]) -> Table:
    """A label and its text, the text wrapped under itself: what `search` and `get` print under the counts."""
    t = Table(box=None, show_header=False, padding=(0, 1))
    t.add_column(style="bold", no_wrap=True)
    t.add_column()
    for label, text in facts:
        t.add_row(label, text)
    return t


@app.command()
def info(dataset: str = typer.Argument(..., help="A dataset id, e.g. sriracha (`rirdb search` lists them).")) -> None:
    """One dataset: licence, sizes, spaces, formats, quality, and what its cap leaves out."""
    from rirdb import client
    from rirdb.fetch import scripted
    from rirdb.select import GRADES, cap_of, dataset_download_bytes, plural, size_text

    datasets = client.table("datasets").set_index("dataset")
    if dataset not in datasets.index:
        raise typer.Exit(f"rirdb: no dataset {dataset} in release {client.version()}")
    d = datasets.loc[dataset]
    irs = client.table("irs").query("dataset == @dataset")
    console.print(f"[bold]{dataset}[/bold]: {escape(d['name'])}" + (f" ({d['year']})" if pd.notna(d["year"]) else ""))
    links = [x for x in (d["homepage"], f"https://doi.org/{d['doi']}" if d["doi"] else "") if x]
    if links:
        console.print("  ".join(links))
    console.print()
    n_statements = d["licence_statements"] if pd.notna(d["licence_statements"]) else 1
    statements = f"; {n_statements} statements, the strictest used" if n_statements > 1 else ""
    facts = [("Licence", f"{d['licence']}{statements}. Research {d['use_research']}, commercial "
                         f"{d['use_commercial']}, training {d['use_training']}, redistribution {d['redistribute']}.")]
    licences = irs.groupby("licence")["space"].nunique()
    if len(licences) > 1:
        facts.append(("By space", ", ".join(f"{lic} {plural(n, 'space')}" for lic, n in licences.items())))
    if irs.empty:
        facts.append(("Status", f"{d['status']}: no IR of it is in the tables of release {client.version()}."))
        console.print(fact_table(facts))
        return
    found = f"{int(d['n_irs_found']):,} found in the files"
    stated = f", {int(d['n_irs_stated']):,} stated by the authors" if pd.notna(d["n_irs_stated"]) else ""
    facts.append(("IRs", f"{len(irs):,} in the table, {found}{stated}. Origin: {d['origin']}."))
    facts.append(("Download", f"{size_text(*dataset_download_bytes(dataset))}, every file as published."))
    cap = cap_of(dataset)
    if cap:
        facts.append(("Sampled", " ".join(line.strip() for line in cap.lines())))
    formats = ", ".join(f"{f} {n:,}" for f, n in irs["format"].value_counts().items())
    rates = ", ".join(f"{int(r)} Hz" for r in sorted(irs["fs"].unique()))
    facts.append(("Formats", f"{formats}. Sample rates: {rates}."))
    per_space = irs.groupby("space").size()
    spread = (f"{per_space.min():,}" if per_space.min() == per_space.max() else
              f"{per_space.min():,} to {per_space.max():,}, median {per_space.median():,.0f}")
    facts.append(("Spaces", f"{len(per_space):,} ({', '.join(sorted(irs['space_type'].unique()))}); IRs per space: "
                            f"{spread}."))
    of = " of the sampled IRs" if cap else ""
    grades = irs["grade"].replace("", "none").value_counts()
    facts.append(("Grades", ", ".join(f"{g} {grades.get(g, 0):,}" for g in [*GRADES, "none"] if grades.get(g, 0))
                  + (f" ({of.strip()})" if of else "")))
    flagged = {c.removeprefix("defect_").replace("_", " "): int(irs[c].fillna(False).sum())
               for c in irs if c.startswith("defect_")}
    if any(flagged.values()):
        facts.append(("Defects", ", ".join(f"{k} {n:,}" for k, n in flagged.items() if n)
                      + (f" ({of.strip()})" if of else "")))
    ranges = []
    for label, col, unit in (("rt_mid", "rt_mid", "s"), ("DRR", "drr_db", "dB"), ("distance", "distance_m", "m")):
        v = irs[col].dropna()
        if len(v):
            ranges.append(f"{label} {v.quantile(0.05):.2f} to {v.quantile(0.95):.2f} {unit}")
    if ranges:
        facts.append(("Ranges", "; ".join(ranges) + " (5th to 95th percentile)"))
    if d["known_issues"]:
        facts.append(("Known issues", escape(d["known_issues"])))
    for line in (d["known_defects"].split("\n") if d.get("known_defects") else []):
        facts.append(("[yellow]Known defect[/yellow]", escape(line)))
    urls = client.table("downloads").query("dataset == @dataset")["url"]
    if urls.map(scripted).all():
        facts.append(("Get it", f"rirdb get --dataset {dataset}   (every file as published)"))
    else:
        facts.append(("Get it", f"rirdb can't download it (a browser or a login is needed). Download the files "
                                f"yourself from {links[0] if links else 'the authors'}, then `rirdb get --dataset "
                                f"{dataset} --from <folder>` checks every file."))
    console.print(fact_table(facts))


def grid(counts: pd.DataFrame, label: str) -> Table:
    t = Table(label, box=None)
    for c in counts.columns:
        t.add_column(c, justify="right")
    for i, r in counts.iterrows():
        t.add_row(i, *(f"{v:,}" for v in r))
    return t


@app.command()
def get(use: str = USE, format: str = FORMAT, origin: str = ORIGIN, grade: str = GRADE,
        dataset: list[str] = DATASET, exclude_dataset: list[str] = EXCLUDE, include_unknown: bool = UNKNOWN,
        fs: int = FS, space_type: list[str] = SPACE_TYPE, t30: str = T30, provides: list[str] = PROVIDES,
        kind: list[str] = KIND, per_space: int = PER_SPACE, max_archive: str = MAX_ARCHIVE, n: int = N,
        balance: str = BALANCE, seed: int = SEED, year: str = YEAR,
        out: Path = typer.Option(Path("rirdb-out"), "--out", help="The output folder."),
        lock: Path = typer.Option(None, "--lock", help="A selection.lock: get the same IRs again."),
        from_dir: Path = typer.Option(None, "--from", help="A folder with the files of a dataset rirdb cannot download."),
        yes: bool = typer.Option(False, "--yes", help="Do not ask before a download above 5 GB."),
        max_download: str = typer.Option(None, "--max-download", help="Stop if the download is larger, e.g. 20GB."),
        keep_archives: bool = typer.Option(False, "--keep-archives", help="Keep downloaded archives in the cache."),
        ) -> None:
    """Download, verify, and write the output folder: audio, irs.csv, LICENSES.md, references.bib, selection.lock.

    `rirdb get --dataset X` alone gives every file of X as published, verified."""
    import json
    import sys

    from rirdb.deliver import check_by_hand, write_published, write_selection
    from rirdb.fetch import FetchError, scripted
    from rirdb.select import (Query, by_hand_note, cap_of, dataset_download_bytes, download_text, from_lock, human,
                              left_out_note, parse_size, plural, size_text, select, use_tables_of)

    recorded = json.loads(lock.read_text()) if lock else {}
    if lock:
        use_tables_of(recorded, lock)                        # the release it was made with
    if recorded.get("as_published"):                            # a lock of `get --dataset X` alone
        dataset = recorded["query"]["dataset"]
    whole = recorded.get("as_published") or (
        len(dataset or []) == 1 and not lock
        and not (use or format or exclude_dataset or include_unknown or fs or space_type or t30 or provides or kind)
        and n is None and per_space is None and max_archive is None and year is None   # --per-space 0 is checked
        and origin == "any" and grade == "any" and balance == "none")
    if whole:
        from rirdb import client

        Query(dataset=dataset).check(client.table("datasets"))
        urls = client.table("downloads").query("dataset == @dataset[0]")["url"]
        if from_dir is None and not urls.map(scripted).all():          # before asking about the size
            raise FetchError(by_hand_note(dataset))
        size, unknown = dataset_download_bytes(dataset[0])
        console.print(f"[bold]{dataset[0]}[/bold]: every file as published, {size_text(size, unknown)} to download.")
        facts = []
        cap = cap_of(dataset[0])
        if cap:
            facts.append(("Sampled", f"The table holds {cap.n_in_table:,} of its {cap.n_found:,} IRs; this gets "
                                     "every file, and all_irs.csv lists every IR found and its file."))
        known = client.table("datasets").set_index("dataset").get("known_defects")
        for line in (known[dataset[0]].split("\n") if known is not None and known[dataset[0]] else []):
            facts.append(("[yellow]Known defect[/yellow]", escape(line)))
    else:
        sel = from_lock(lock) if lock else select(use, format, origin, grade, dataset, exclude_dataset,
                                                  include_unknown, fs, n, balance, seed, space_type, t30, provides, kind,
                                                  per_space, max_archive, year=year)
        left_out = None
        if not lock and from_dir is None:          # a lock gets exactly its IRs: it asks for --from instead
            kept, hand, n_out = sel.without_by_hand()
            if hand and not kept.table.empty:
                sel, left_out = kept, left_out_note(hand, n_out)
        s = sel.sizes()
        size = s.download_bytes
        console.print(f"[bold]{plural(len(sel.table), 'IR')}[/bold] from "
                      f"{plural(sel.table['dataset'].nunique(), 'dataset')}: download "
                      f"{download_text(sel.plan()['size_bytes'])}, write {human(s.output_bytes)} of WAV.")
        if sel.table.empty:
            return
        check_by_hand(sel, from_dir)                        # before any download, and before asking
        facts = ([("[yellow]Left out[/yellow]", left_out.removeprefix("Left out "))] if left_out else []
                 ) + notes(sel.table, full=False)
    if facts:
        console.print(fact_table(facts))
    if max_download and size > parse_size(max_download):
        raise typer.Exit(f"rirdb: the download is above --max-download {max_download}: narrow the selection")
    if size > 5e9 and not yes:
        if not sys.stdin.isatty():
            raise typer.Exit(f"rirdb: the download is {human(size)}, above 5 GB: pass --yes to go on")
        if not typer.confirm(f"Download {human(size)}?"):
            raise typer.Exit(1)
    done = (write_published(dataset[0], out, from_dir, keep_archives) if whole
            else write_selection(sel, out, from_dir, keep_archives))
    console.print(f"Wrote {done}: irs.csv, LICENSES.md, references.bib, selection.lock.")


def main() -> None:
    """The `rirdb` command: an expected failure (a download, a checksum, a wrong option) is one line, not a
    traceback."""
    from rirdb.fetch import FetchError

    try:
        app()
    except (FetchError, ValueError) as e:
        console.print(f"[red]rirdb:[/red] {e}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
