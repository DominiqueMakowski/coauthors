"""Build the co-author network: who wrote what with whom, and which papers.

    python make_coauthors.py             # publications.bib + OpenAlex (~20 s)
    python make_coauthors.py --bib-only  # publications.bib alone

Writes data/coauthors.json (the data) and index.html (the web page: template.html
with that data embedded).

Two sources, for two different questions:

  - publications.bib, in the CV repo, says who the co-authors are and what they wrote with
    Dominique. It is curated, so a paper counts once and a name is spelled one
    way. OpenAlex cannot be used for this: it files every CRAN release of an R
    package as a separate work, which would swamp the easystats links.
  - OpenAlex adds what the .bib cannot know: papers that two or more of those
    co-authors wrote together WITHOUT Dominique. It never adds a person.

Co-authors are matched to OpenAlex author ids through the papers they share with
Dominique, not by searching for their name, so a namesake is not picked up. An
id that lumps two people together does little harm either, because a paper only
counts here when it has at least two of the co-authors on it.
"""

from __future__ import annotations

import argparse
import datetime
import itertools
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import bibtex

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "template.html"
OUT_JSON = HERE / "data" / "coauthors.json"
OUT_HTML = HERE / "index.html"

# The CV repo is the only home of the .bib. A copy of that repo next to this one
# is used first, so that edits count before they are pushed; otherwise GitHub.
BIB_LOCAL = HERE.parent / "CV" / "publications.bib"
BIB_URL = "https://raw.githubusercontent.com/DominiqueMakowski/CV/main/publications.bib"

ROOT = "Dominique Makowski"
ROOT_OPENALEX = "A5070809891"  # https://orcid.org/0000-0001-5375-9967

# OpenAlex ids to add by hand, as {"First Last": ["A123"]}, for a co-author the
# script reports as having none. Check that person's papers first: searching
# OpenAlex by name can return a namesake.
OPENALEX_IDS = {}

# What counts as a paper. Leaves out datasets, software, errata, peer reviews,
# conference abstracts, registrations and the like.
PAPER_TYPES = {
    "article", "review", "preprint", "book", "book-chapter",
    "conference-paper", "letter", "editorial",
}

API = "https://api.openalex.org/works?"
PER_PAGE = 100
AUTHORS_PER_QUERY = 30  # keeps each query under the 10,000 results that can be paged


# --- text matching ----------------------------------------------------------


def words(text: str) -> list:
    """Lower-case ASCII words: `Gaston‐Bellegarde` -> [gaston, bellegarde]."""
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.findall(r"[a-z0-9]+", text.lower())


def title_key(title: str) -> str:
    """Titles compare on their first 60 letters, which survives a changed subtitle."""
    return "".join(words(re.sub(r"<[^>]+>", "", title or "")))[:60]


def is_same_person(name: str, other: str) -> bool:
    """Same surname and first initial. Only used within one paper's author list."""
    a, b = words(name), words(other)
    if not a or a[-1] not in b:
        return False
    rest = list(b)
    rest.remove(a[-1])
    return any(w[0] == a[0][0] for w in rest)


# --- publications.bib -------------------------------------------------------


def read_bib() -> list:
    if BIB_LOCAL.exists():
        print(f"Reading {BIB_LOCAL}")
        text = BIB_LOCAL.read_text(encoding="utf-8")
    else:
        print(f"Reading {BIB_URL}")
        with urllib.request.urlopen(BIB_URL, timeout=60) as response:
            text = response.read().decode("utf-8")
    papers = []
    for key, entry in bibtex.parse(text).items():
        authors = [f"{given} {last}".strip() for last, given in bibtex.split_authors(entry["author"])]
        if ROOT not in authors:
            raise SystemExit(f"{key}: {ROOT} is not among the authors")
        papers.append({
            "id": key,
            "title": entry["title"],
            "year": int(entry["year"]) if entry.get("year") else None,
            "status": entry.get("status"),  # stands in for the year until there is one
            "venue": entry.get("journal") or entry.get("booktitle"),
            "url": bibtex.link_for(entry),
            "authors": authors,
            "with_root": True,
        })
    return papers


def warn_name_variants(names) -> None:
    """One person spelled two ways would become two nodes, so say so."""
    for a, b in itertools.combinations(sorted(names), 2):
        if words(a)[-1] == words(b)[-1] and words(a)[0][0] == words(b)[0][0]:
            print(f"  ! same person? {a} / {b} - if so, use one spelling in publications.bib")


# --- OpenAlex ---------------------------------------------------------------


def fetch(author_ids: list, page: int) -> dict:
    query = urllib.parse.urlencode({
        "filter": "author.id:" + "|".join(author_ids),
        "select": "id,doi,title,type,publication_year,primary_location,authorships",
        "per-page": PER_PAGE,
        # Numbered pages: `cursor=` paging needs an API key, this does not.
        "page": page,
    })
    for attempt in range(4):
        try:
            with urllib.request.urlopen(API + query, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise SystemExit(f"OpenAlex refused ({error.code}): {error.read()[:300]!r}")
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(2 * (attempt + 1))
    raise SystemExit("OpenAlex is not answering. Nothing was written; try again later.")


def works_by(author_ids: list) -> list:
    """Every OpenAlex work with at least one of these authors, once each."""
    works = {}
    with ThreadPoolExecutor(8) as pool:
        for i in range(0, len(author_ids), AUTHORS_PER_QUERY):
            ids = author_ids[i : i + AUTHORS_PER_QUERY]
            first = fetch(ids, 1)
            count = first["meta"]["count"]
            if count > 10_000:
                raise SystemExit(f"{count} works in one query; lower AUTHORS_PER_QUERY")
            last_page = -(-count // PER_PAGE)
            rest = pool.map(lambda page, ids=ids: fetch(ids, page), range(2, last_page + 1))
            for result in itertools.chain([first], rest):
                works.update((w["id"], w) for w in result["results"])
    return list(works.values())


def is_paper(work: dict) -> bool:
    title = work["title"] or ""
    return bool(title_key(title)) and work["type"] in PAPER_TYPES and "[R package" not in title


def by_author(work: dict):
    """(OpenAlex id, name on the paper, name on the profile) for each author."""
    for a in work["authorships"]:
        author_id = (a["author"]["id"] or "").rsplit("/", 1)[-1]
        yield author_id, a.get("raw_author_name") or "", a["author"]["display_name"] or ""


def match_ids(papers: list, root_works: list) -> dict:
    """{co-author: [OpenAlex ids]}, read off the papers shared with Dominique."""
    by_doi = {w["doi"].lower(): w for w in root_works if w["doi"]}
    by_title = defaultdict(list)
    for w in root_works:
        by_title[title_key(w["title"])].append(w)

    ids = {name: set(known) for name, known in OPENALEX_IDS.items()}
    for paper in papers:
        works = list(by_title[title_key(paper["title"])])
        if (paper["url"] or "").lower() in by_doi:
            works.append(by_doi[paper["url"].lower()])
        for work in works:
            for author_id, raw, display in by_author(work):
                if not author_id or author_id == ROOT_OPENALEX:
                    continue
                for name in paper["authors"]:
                    if name != ROOT and (is_same_person(name, raw) or is_same_person(name, display)):
                        ids.setdefault(name, set()).add(author_id)
    return {name: sorted(found) for name, found in ids.items()}


def papers_without_root(works: list, ids: dict, known_titles: set) -> list:
    """Papers by two or more of the co-authors that Dominique is not on."""
    name_of = {i: name for name, found in ids.items() for i in found}
    papers, seen = [], set(known_titles)
    # Published versions first, so a preprint of the same title is the one dropped.
    for work in sorted(works, key=lambda w: (w["type"] == "preprint", w["publication_year"] or 0, w["id"])):
        key = title_key(work["title"])
        if not is_paper(work) or key in seen:
            continue
        authors = list(by_author(work))
        if any(i == ROOT_OPENALEX or is_same_person(ROOT, raw) for i, raw, _ in authors):
            continue
        members = list(dict.fromkeys(name_of[i] for i, _, _ in authors if i in name_of))
        if len(members) < 2:
            continue
        seen.add(key)
        source = (work["primary_location"] or {}).get("source") or {}
        papers.append({
            "id": work["id"].rsplit("/", 1)[-1],
            "title": " ".join(re.sub(r"<[^>]+>", "", work["title"]).split()),
            "year": work["publication_year"],
            "venue": source.get("display_name"),
            "url": work["doi"] or work["id"],
            "authors": members,  # the co-authors on it, not the full author list
            "with_root": False,
        })
    return papers


def report_missing(root_works: list, papers: list, names: set) -> None:
    """Papers OpenAlex credits to Dominique that publications.bib does not have.

    A list to read, not to trust: a preprint retitled on publication shows up too.
    """
    known_titles = {title_key(p["title"]) for p in papers}
    known_urls = {(p["url"] or "").lower() for p in papers}
    missing = {}
    for w in sorted(root_works, key=lambda w: w["type"] == "preprint"):
        if is_paper(w) and title_key(w["title"]) not in known_titles and (w["doi"] or "").lower() not in known_urls:
            missing.setdefault(title_key(w["title"]), w)
    if not missing:
        return
    print(f"\n{len(missing)} papers on OpenAlex but not in publications.bib (so not in the network):")
    for w in sorted(missing.values(), key=lambda w: w["publication_year"] or 0):
        new = [raw or display for i, raw, display in by_author(w)
               if i != ROOT_OPENALEX and not any(is_same_person(n, raw or display) for n in names)]
        print(f"  {w['publication_year']} [{w['type']}] {w['title']}\n       {w['doi'] or w['id']}"
              + (f"\n       new co-authors: {', '.join(new)}" if new else ""))


# --- network ----------------------------------------------------------------


def build(papers: list, ids: dict) -> dict:
    nodes, links = {}, defaultdict(list)
    for paper in papers:
        for name in paper["authors"]:
            nodes.setdefault(name, {"id": name, "papers": 0, "years": []})
            if paper["with_root"]:
                nodes[name]["papers"] += 1
                if paper["year"]:
                    nodes[name]["years"].append(paper["year"])
        for pair in itertools.combinations(sorted(paper["authors"]), 2):
            links[pair].append(paper["id"])

    for name, node in nodes.items():
        years = node.pop("years")
        node["first_year"] = min(years) if years else None  # None: nothing published yet
        node["openalex"] = ids.get(name, [])

    with_root = {p["id"] for p in papers if p["with_root"]}
    return {
        "root": ROOT,
        "generated": datetime.date.today().isoformat(),
        # Most shared papers first; the root, who is on all of them, leads.
        "nodes": sorted(nodes.values(), key=lambda n: (-n["papers"], n["id"])),
        "links": [
            {
                "source": a,
                "target": b,
                "weight": len(shared),
                "weight_with_root": sum(p in with_root for p in shared),
                "papers": shared,
            }
            for (a, b), shared in sorted(links.items(), key=lambda kv: (-len(kv[1]), kv[0]))
        ],
        "papers": {p["id"]: {k: v for k, v in p.items() if k != "id"} for p in papers},
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):  # names do not fit a cp1252 console
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bib-only", action="store_true", help="skip OpenAlex")
    args = parser.parse_args()

    papers, ids = read_bib(), {}
    names = {n for p in papers for n in p["authors"]} - {ROOT}
    warn_name_variants(names | {ROOT})
    n_shared = len(papers)

    if not args.bib_only:
        known_titles = {title_key(p["title"]) for p in papers}
        root_works = works_by([ROOT_OPENALEX])
        ids = match_ids(papers, root_works)
        ids = {name: found for name, found in ids.items() if name in names}
        for name in sorted(names - set(ids)):
            print(f"  ! no OpenAlex id for {name}: only their papers with Dominique are linked (see OPENALEX_IDS)")
        works = works_by(sorted({i for found in ids.values() for i in found}))
        report_missing(root_works, papers, names)
        papers += papers_without_root(works, ids, known_titles)

    network = build(papers, ids)
    data = json.dumps(network, ensure_ascii=False, indent=1)
    OUT_JSON.write_text(data + "\n", encoding="utf-8", newline="\n")
    # `</` would end the <script> element the data is embedded in.
    page = TEMPLATE.read_text(encoding="utf-8")
    embedded = json.dumps(network, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    OUT_HTML.write_text(page.replace("__NETWORK__", embedded), encoding="utf-8", newline="\n")

    print(f"\n{len(names)} co-authors, {n_shared} papers with {ROOT}, "
          f"{len(papers) - n_shared} more between co-authors, {len(network['links'])} links")
    print(f"Wrote {OUT_JSON.relative_to(HERE)} and {OUT_HTML.relative_to(HERE)}")


if __name__ == "__main__":
    main()
