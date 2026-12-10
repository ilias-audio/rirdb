"""The website (rirdb.site), built from the generated dataset's release over local HTTP (conftest.py, `user`)."""

from __future__ import annotations

import json

import pandas as pd
import pytest

from rirdb import client
from rirdb.select import Query, matching
from rirdb.site import build
from rirdb.site.data import T30_EDGES, bin_index, search_data
from rirdb.site.words import REVERB, licence_short, room_label

pytestmark = pytest.mark.xdist_group("toy")


@pytest.fixture
def site(user, tmp_path):
    return build(tmp_path / "site")


def test_the_site_has_its_pages(site):
    pages = sorted(p.relative_to(site).as_posix() for p in site.rglob("*.html"))
    assert pages == ["about.html", "columns.html", "d/toy.html", "datasets.html", "guide.html", "index.html",
                     "reference.html", "rooms.html", "spaces.html"]
    for f in ("style.css", "site.js", "search-data.js", "icon.svg", "fonts/plex-sans.woff2"):
        assert (site / f).exists(), f
    assert 'url=reference.html' in (site / "columns.html").read_text()           # the v2 address still works
    # the pages of v3 that moved: the rooms page to What you get, the guide and about pages to the home page
    assert 'location.replace("datasets.html"' in (site / "rooms.html").read_text()
    assert "tab=get" in (site / "rooms.html").read_text()
    assert 'url=index.html#guide' in (site / "guide.html").read_text()
    assert 'url=index.html#about' in (site / "about.html").read_text()
    home = (site / "index.html").read_text()
    assert "Room impulse responses from 1 public datasets" in home and "rirdb search" in home
    assert 'href="https://github.com/ilias-audio"' in home                       # the maintainer, in the footer
    for part in ("guide", "start", "choose", "python", "glossary", "cite", "add", "about", "g-grades", "g-defect"):
        assert f'id="{part}"' in home, part                                       # every old address of the guide
    # the home page is an overview: one way into the datasets page, no search box of its own (Ilias, 2 Dec 2026)
    assert '<a class="button" href="datasets.html">Explore the datasets</a>' in home
    assert 'role="search"' not in home and 'id="inside"' in home


def test_a_measured_dataset_page_has_every_part(site):
    toy = (site / "d" / "toy.html").read_text()
    assert "Toy dataset (generated for the tests)" in toy and "rirdb get --dataset toy" in toy
    for part in ('id="about"', 'id="provides"', 'id="rooms"', 'id="measured"', 'id="quality"', 'id="examples"',
                 'id="defect"'):
        assert part in toy, part
    assert "The booth files are too short to trust." in toy and "2 IRs of the table have it" in toy    # its known defect
    assert toy.count('<svg class="chart"') == 4                                  # T30, per octave, DRR, C50
    assert 'id="room-hall"' in toy and 'id="room-booth"' in toy and 'id="room-stairs"' in toy
    assert "Measured by RIRDB" in toy and "CC0" in toy


def test_the_datasets_page_has_its_two_views_and_its_search_data(site):
    text = (site / "search-data.js").read_text()
    data = json.loads(text.removeprefix("window.RIRDB = ").rstrip().removesuffix(";"))
    assert [s["id"] for s in data["spaces"]] == ["toy/booth", "toy/hall", "toy/stairs"]
    assert [d["id"] for d in data["datasets"]] == ["toy"] and data["datasets"][0]["defect"]
    c, n = data["columns"].index("kd"), data["columns"].index("n")
    assert sum(r[n] for r in data["counts"] if r[c]) == 2      # the booth's two IRs: its known defect
    page = (site / "datasets.html").read_text()
    assert 'src="search-data.js"' in page
    for part in ('id="tab-list"', 'id="tab-get"', 'id="cards"', 'id="tablebox"', 'id="get"', 'id="cmd"', 'id="since"',
                 'id="ch-t30"', 'name="per"', 'name="n"'):
        assert part in page, part
    assert page.count('class="card item"') == 1 and page.count('class="dsrow item"') == 1
    assert "Known defect" in page
    assert page.index('id="roomlist"') < page.index('id="defects"')     # the known-defect note comes last


def kept(data: dict, format: str | None = None, grade: str | None = None, t30: list[str] = (),
         space_type: list[str] = ()) -> int:
    """The IRs the page keeps, by the rules of site.js (rowKept, spaceKept), written again in Python."""
    c = {name: i for i, name in enumerate(data["columns"])}
    ranges = {k: (lo, hi) for k, _, lo, hi in REVERB}
    bins = {b for k in t30 for b in range(len(T30_EDGES) - 1)
            if T30_EDGES[b] >= ranges[k][0] - 1e-9 and (ranges[k][1] is None or T30_EDGES[b + 1] <= ranges[k][1] + 1e-9)}
    total = 0
    for r in data["counts"]:
        if space_type and data["spaces"][r[c["space"]]]["type"] not in space_type:
            continue
        if format is None and not r[c["primary"]]:
            continue
        if format == "mono" and r[c["format"]] != "mono" and not r[c["mono_w"]]:
            continue
        if format not in (None, "mono") and r[c["format"]] != format:
            continue
        if grade and (r[c["grade"]] not in data["grades"] or
                      data["grades"].index(r[c["grade"]]) > data["grades"].index(grade)):
            continue
        if t30 and r[c["t30"]] not in bins:
            continue
        total += r[c["n"]]
    return total


@pytest.mark.parametrize("format", [None, "mono", "stereo"])
@pytest.mark.parametrize("grade", [None, "A"])
@pytest.mark.parametrize("t30", [[], ["class"], ["room", "class", "hall"]])
def test_the_search_counts_what_rirdb_search_selects(user, format, grade, t30):
    irs, spaces, datasets = client.table("irs"), client.table("spaces"), client.table("datasets")
    data = search_data(irs, spaces, datasets)
    ranges = {k: (lo, hi) for k, _, lo, hi in REVERB}
    t30_arg = f"{ranges[t30[0]][0]}-{ranges[t30[-1]][1] or ''}" if t30 else None
    want = len(matching(irs, Query(format=format, grade=grade or "any", t30=t30_arg), datasets))
    assert kept(data, format, grade, t30) == want


def test_space_types_count_as_on_the_command_line(user):
    irs, spaces, datasets = client.table("irs"), client.table("spaces"), client.table("datasets")
    data = search_data(irs, spaces, datasets)
    types = sorted({s["type"] for s in data["spaces"]})
    for t in types:
        assert kept(data, space_type=[t]) == len(matching(irs, Query(space_type=[t]), datasets)), t


def test_t30_bins_are_equal_in_log_time_and_clip_at_the_ends():
    b = bin_index(pd.Series([0.01, 0.05, 0.55, 1.0, 99.0, None]), T30_EDGES)
    assert b.tolist() == [0, 0, T30_EDGES.index(0.5), T30_EDGES.index(1), len(T30_EDGES) - 2, -1]
    assert all(lo in T30_EDGES or lo == 0 for _, _, lo, _ in REVERB)          # the filter ranges sit on bin edges


def test_words():
    assert licence_short("CC-BY-NC-SA-4.0") == "CC BY-NC-SA 4.0" and licence_short("CC0-1.0") == "CC0"
    assert licence_short("LicenseRef-per-space") == "Varies per room"
    assert room_label("aula_carolina", "x/aula-carolina") == "Aula carolina" and room_label("", "x/hall") == "Hall"


def test_the_guide_cites_the_paper(site):
    guide = (site / "index.html").read_text()
    assert "@inproceedings{ibnyahya2026rirdb" in guide and "Reiss, Joshua D." in guide and "@software{rirdb" in guide


def test_a_dataset_of_many_rooms_shows_one_entry_per_room_type_and_counts_the_same(user, monkeypatch):
    import rirdb.site.data as site_data

    irs, spaces, datasets = client.table("irs"), client.table("spaces"), client.table("datasets")
    every = search_data(irs, spaces, datasets)
    monkeypatch.setattr(site_data, "MANY_ROOMS", 1)              # every dataset of 2 rooms or more is grouped
    grouped = search_data(irs, spaces, datasets)
    assert all(s["id"].split("/")[1].startswith("all-") for s in grouped["spaces"])   # toy: 3 rooms of 3 types
    for format in (None, "mono", "stereo"):
        assert kept(grouped, format) == kept(every, format), format
    for t in sorted({s["type"] for s in every["spaces"]}):
        assert kept(grouped, space_type=[t]) == kept(every, space_type=[t]), t
    assert [d["rooms"] for d in grouped["datasets"]] == [d["rooms"] for d in every["datasets"]]
