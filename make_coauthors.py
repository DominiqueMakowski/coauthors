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
    co-authors wrote together WITHOUT Dominique. It also says where each of them was
    working, which gives the dots their colour, and their h-index. And it finds the
    second circle: people who never wrote with Dominique, but did with several of the
    co-authors. They are kept apart, and drawn as rings.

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
from collections import Counter, defaultdict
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
# OpenAlex by name can return a namesake. The same goes for somebody whose h-index is far
# too low, because OpenAlex has split their papers over several ids.
OPENALEX_IDS = {
    "Louise Kirsch": ["A5009035757"],  # at Paris Cité, as on the paper with Dominique
    "Magdalena Pfaff": ["A5039282412"],  # confirmed by Dominique
}

# Co-authors whose OpenAlex record is mixed up with that of a namesake: a biologist in
# Korea, an engineer in Capua. Their h-index and their own papers are not used.
NAMESAKES = {"Hyojun Lee", "Marco Marini"}

# Where somebody was, as {"First Last": ("City", "country code")}, when OpenAlex is
# wrong or does not know. According to Dominique, unless noted.
PLACES = {
    "Clara Wakonigg Alonso": ("Brighton", "GB"),
    "Etienne Bacher": ("Luxembourg", "LU"),  # on doi.org/10.21105/joss.04684; since at UCL
    "Giulia Cabbai": ("London", "GB"),  # UCL
    "Hyojun Lee": ("Paris", "FR"),
    "Joy Zogheib": ("Paris", "FR"),
    "Lucie Daudé": ("Paris", "FR"),
    "Marco Marini": ("Rome", "IT"),  # as on their psychology papers in OpenAlex
}

# Places that count as one: the Paris laboratory is in Boulogne-Billancourt.
PART_OF = {
    "Boulogne-Billancourt": "Paris", "Champs-sur-Marne": "Paris", "Créteil": "Paris",
    "Gif-sur-Yvette": "Paris", "Palaiseau": "Paris",
    "Saint-Denis": "Paris", "Villejuif": "Paris", "Jurong West": "Singapore",
}

# Employers with a head office in the capital and laboratories everywhere. They say
# where somebody was only when the paper names nothing else.
NATIONWIDE = {
    "Centre National de la Recherche Scientifique", "Inserm",
    "Institut Universitaire de France", "National Research Council",
}

# Co-authors with no affiliation on a shared paper are placed by their own papers,
# up to this many years before or after it.
YEARS_AROUND = 2

# The second circle: who wrote at least so many papers with at least so many of the
# co-authors. A long author list says little about who works with whom, so papers with
# more authors than this do not count. With 3 co-authors instead of 4, three times as
# many people come in, and they mostly show how large a few laboratories are.
SECOND_CIRCLE_COAUTHORS = 4
SECOND_CIRCLE_PAPERS = 2
SECOND_CIRCLE_MAX_AUTHORS = 20

# What counts as a paper. Leaves out datasets, software, errata, peer reviews,
# conference abstracts, registrations and the like.
PAPER_TYPES = {
    "article", "review", "preprint", "book", "book-chapter",
    "conference-paper", "letter", "editorial",
}

API = "https://api.openalex.org/"
PER_PAGE = 100
IDS_PER_QUERY = 50  # institutions or people looked up at once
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


def fetch(what: str, **query) -> dict:
    url = f"{API}{what}?{urllib.parse.urlencode(query)}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise SystemExit(f"OpenAlex refused ({error.code}): {error.read()[:300]!r}")
        except (urllib.error.URLError, TimeoutError):
            pass
        time.sleep(2 * (attempt + 1))
    raise SystemExit("OpenAlex is not answering. Nothing was written; try again later.")


def fetch_works(author_ids: list, page: int) -> dict:
    return fetch("works", **{
        "filter": "author.id:" + "|".join(author_ids),
        "select": "id,doi,title,type,publication_year,primary_location,authorships",
        "per-page": PER_PAGE,
        # Numbered pages: `cursor=` paging needs an API key, this does not.
        "page": page,
    })


def fetch_by_id(what: str, ids, fields: str) -> list:
    """The OpenAlex records with these ids, with the given fields only."""
    ids = sorted(set(ids))
    queries = [ids[i : i + IDS_PER_QUERY] for i in range(0, len(ids), IDS_PER_QUERY)]
    with ThreadPoolExecutor(8) as pool:
        results = pool.map(lambda some: fetch(what, **{
            "filter": "openalex:" + "|".join(some), "select": fields, "per-page": PER_PAGE,
        }), queries)
        return [record for result in results for record in result["results"]]


def works_by(author_ids: list) -> list:
    """Every OpenAlex work with at least one of these authors, once each."""
    works = {}
    with ThreadPoolExecutor(8) as pool:
        for i in range(0, len(author_ids), AUTHORS_PER_QUERY):
            ids = author_ids[i : i + AUTHORS_PER_QUERY]
            first = fetch_works(ids, 1)
            count = first["meta"]["count"]
            if count > 10_000:
                raise SystemExit(f"{count} works in one query; lower AUTHORS_PER_QUERY")
            last_page = -(-count // PER_PAGE)
            rest = pool.map(lambda page, ids=ids: fetch_works(ids, page), range(2, last_page + 1))
            for result in itertools.chain([first], rest):
                works.update((w["id"], w) for w in result["results"])
    return list(works.values())


def is_paper(work: dict) -> bool:
    title = work["title"] or ""
    return bool(title_key(title)) and work["type"] in PAPER_TYPES and "[R package" not in title


def by_author(work: dict):
    """(OpenAlex id, name on the paper, name on the profile) for each author."""
    for a in work["authorships"]:
        yield short_id(a["author"]["id"]), a.get("raw_author_name") or "", a["author"]["display_name"] or ""


def short_id(url: str) -> str:
    return (url or "").rsplit("/", 1)[-1]


def shared_authorships(papers: list, root_works: list):
    """(paper, its OpenAlex work, co-author, authorship) for the papers with Dominique.

    A paper can come up more than once, as OpenAlex may hold its preprint too.
    """
    by_doi = {w["doi"].lower(): w for w in root_works if w["doi"]}
    by_title = defaultdict(list)
    for w in root_works:
        by_title[title_key(w["title"])].append(w)

    for paper in papers:
        works = list(by_title[title_key(paper["title"])])
        if (paper["url"] or "").lower() in by_doi:
            works.append(by_doi[paper["url"].lower()])
        for work in works:
            for a, (author_id, raw, display) in zip(work["authorships"], by_author(work)):
                if author_id == ROOT_OPENALEX:
                    continue
                for name in paper["authors"]:
                    if name != ROOT and (is_same_person(name, raw) or is_same_person(name, display)):
                        yield paper, work, name, a


def match_ids(papers: list, root_works: list) -> dict:
    """{co-author: [OpenAlex ids]}, read off the papers shared with Dominique."""
    ids = {name: set(known) for name, known in OPENALEX_IDS.items()}
    for _, _, name, a in shared_authorships(papers, root_works):
        if a["author"]["id"]:
            ids.setdefault(name, set()).add(short_id(a["author"]["id"]))
    return {name: sorted(found) for name, found in ids.items()}


def without_root(works: list, ids: dict, known_titles: set, at_least: int):
    """(work, co-authors on it) for papers by enough of the co-authors, without Dominique."""
    name_of = {i: name for name, found in ids.items() for i in found}
    seen = set(known_titles)
    # Published versions first, so a preprint of the same title is the one dropped.
    for work in sorted(works, key=lambda w: (w["type"] == "preprint", w["publication_year"] or 0, w["id"])):
        key = title_key(work["title"])
        if not is_paper(work) or key in seen:
            continue
        authors = list(by_author(work))
        if any(i == ROOT_OPENALEX or is_same_person(ROOT, raw) for i, raw, _ in authors):
            continue
        members = list(dict.fromkeys(name_of[i] for i, _, _ in authors if i in name_of))
        if len(members) >= at_least:
            seen.add(key)
            yield work, members


def describe(work: dict, authors: list) -> dict:
    """An OpenAlex work as an entry of `papers`."""
    source = (work["primary_location"] or {}).get("source") or {}
    return {
        "id": short_id(work["id"]),
        "title": " ".join(re.sub(r"<[^>]+>", "", work["title"]).split()),
        "year": work["publication_year"],
        "venue": source.get("display_name"),
        "url": work["doi"] or work["id"],
        "authors": authors,  # the co-authors on it, not the full author list
        "with_root": False,
    }


def papers_without_root(works: list, ids: dict, known_titles: set) -> list:
    """Papers by two or more of the co-authors that Dominique is not on."""
    return [describe(work, members) for work, members in without_root(works, ids, known_titles, 2)]


def find_second_circle(works: list, ids: dict, known_titles: set) -> tuple:
    """(people, papers): who else several of the co-authors have written with."""
    ids = {name: found for name, found in ids.items() if name not in NAMESAKES}
    by_surname = defaultdict(list)
    for name in [ROOT, *ids]:
        by_surname[words(name)[-1]].append(name)

    def is_known(name: str) -> bool:
        """A co-author under an OpenAlex id that match_ids did not come across."""
        return any(is_same_person(known, name) for word in words(name) for known in by_surname[word])

    member_ids = {i for found in ids.values() for i in found}
    found = defaultdict(list)  # (id, name) -> [(work, co-authors on it, authorship)]
    for work, members in without_root(works, ids, known_titles, 1):
        if len(work["authorships"]) > SECOND_CIRCLE_MAX_AUTHORS:
            continue
        for a in work["authorships"]:
            person = short_id(a["author"]["id"]), a["author"]["display_name"]
            if all(person) and person[0] not in member_ids:
                found[person].append((work, members, a))

    people, papers = {}, {}
    for (author_id, name), shared in sorted(found.items()):
        together = defaultdict(list)
        for work, members, _ in shared:
            for member in members:
                together[member].append(short_id(work["id"]))
        if (len(together) < SECOND_CIRCLE_COAUTHORS or len(shared) < SECOND_CIRCLE_PAPERS
                or is_known(name) or name in people):
            continue
        people[name] = {
            "id": name, "openalex": [author_id], "with": dict(sorted(together.items())),
            "institutions": {short_id(work["id"]): a["institutions"] for work, _, a in shared},
        }
        for work, members, _ in shared:
            papers.setdefault(work["id"], describe(work, members))
    return list(people.values()), list(papers.values())


# --- where the co-authors were ----------------------------------------------


def locate(institutions) -> dict:
    """{institution id: (city, country code)}, from OpenAlex."""
    where = {}
    for i in fetch_by_id("institutions", (short_id(i["id"]) for i in institutions), "id,geo"):
        city, country = i["geo"]["city"], i["geo"]["country_code"]
        if city and country:
            where[i["id"]] = (PART_OF.get(city, city), country)
    return where


def count_places(by_paper: dict, where: dict) -> list:
    """[(place, papers)], most papers first and, if equal, in the order of the papers."""
    places = Counter()
    for _, institutions in sorted(by_paper.items()):
        known = [i for i in institutions if i["id"] in where]
        local = [i for i in known if i["display_name"] not in NATIONWIDE]
        places.update(sorted({where[i["id"]] for i in local or known}))
    return places.most_common()


def find_places(papers: list, root_works: list, works: list, ids: dict, second_circle: list) -> dict:
    """{co-author: (source, {(city, country): papers})}: where they were at the time.

    Read off the papers shared with Dominique, so somebody who moved has several
    places. Those papers may not say, preprints above all. The co-author's own papers
    from the same years are used then, and only for the place that comes up most:
    they are less certain, since OpenAlex can file a namesake's papers with them. The
    second circle is placed the same way, by the papers that bring them in.
    """
    shared = defaultdict(lambda: defaultdict(list))  # name -> paper -> institutions
    years = defaultdict(set)
    for paper, work, name, a in shared_authorships(papers, root_works):
        if a["institutions"]:
            shared[name][paper["id"]] += a["institutions"]
        # A preprint has no year in the .bib, but OpenAlex knows when it was posted.
        years[name].add(paper["year"] or work["publication_year"] or 0)
    name_of = {i: name for name, found in ids.items() for i in found
               if name not in shared and name not in NAMESAKES}
    own = defaultdict(lambda: defaultdict(list))
    for work in works:
        for a in work["authorships"]:
            name = name_of.get(short_id(a["author"]["id"]))
            if not name or not a["institutions"]:
                continue
            # No year to compare with if OpenAlex has none of the shared papers: any will do.
            distance = min((abs((work["publication_year"] or 0) - year) for year in years[name]), default=0)
            if distance <= YEARS_AROUND:
                own[name][distance, work["id"]] += a["institutions"]  # nearest in time first
    for person in second_circle:
        own[person["id"]] = person["institutions"]

    where = locate(i for found in (shared, own) for by_paper in found.values()
                   for institutions in by_paper.values() for i in institutions)
    found = {name: ("shared papers", dict(count_places(by_paper, where))) for name, by_paper in shared.items()}
    # Without a number of papers: these are not papers with Dominique.
    found |= {name: ("own papers", {place: None for place, _ in count_places(by_paper, where)[:1]})
              for name, by_paper in own.items()}
    return {name: (source, places) for name, (source, places) in found.items() if places}


def find_h_index(ids: dict) -> dict:
    """{name: h-index}. Somebody OpenAlex has under several ids gets the highest."""
    h_of = {short_id(a["id"]): a["summary_stats"]["h_index"]
            for a in fetch_by_id("authors", (i for found in ids.values() for i in found), "id,summary_stats")}
    return {name: max(h_of[i] for i in found if i in h_of) for name, found in ids.items()
            if name not in NAMESAKES and any(i in h_of for i in found)}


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


def build(papers: list, ids: dict, places: dict, h_index: dict, second_circle: list, more_papers: list) -> dict:
    def profile(name: str) -> dict:
        source, found = places.get(name, (None, {}))
        return {
            "h_index": h_index.get(name),
            "places_from": source,
            "places": [{"city": city, "country": country, "papers": n} for (city, country), n in found.items()],
        }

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
        node.update(profile(name))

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
        "second_circle": [
            {"id": p["id"], "openalex": p["openalex"], **profile(p["id"]), "with": p["with"]}
            for p in sorted(second_circle, key=lambda p: (-len(p["with"]), p["id"]))
        ],
        "papers": {p["id"]: {k: v for k, v in p.items() if k != "id"} for p in papers + more_papers},
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):  # names do not fit a cp1252 console
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bib-only", action="store_true", help="skip OpenAlex")
    args = parser.parse_args()

    papers, ids, places, h_index, second_circle, more_papers = read_bib(), {}, {}, {}, [], []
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
        second_circle, more_papers = find_second_circle(works, ids, known_titles)
        places = find_places(papers, root_works, works, ids, second_circle)
        h_index = find_h_index({ROOT: [ROOT_OPENALEX], **ids, **{p["id"]: p["openalex"] for p in second_circle}})
        report_missing(root_works, papers, names)
        papers += papers_without_root(works, ids, known_titles)

    for name, place in PLACES.items():
        places[name] = ("by hand", {place: None})
    unknown = sorted(names - set(places))
    if unknown and not args.bib_only:
        print(f"  ! no known place for {', '.join(unknown)}: an empty dot in the figure (see PLACES)")

    network = build(papers, ids, places, h_index, second_circle, more_papers)
    data = json.dumps(network, ensure_ascii=False, indent=1)
    OUT_JSON.write_text(data + "\n", encoding="utf-8", newline="\n")
    # `</` would end the <script> element the data is embedded in.
    page = TEMPLATE.read_text(encoding="utf-8")
    embedded = json.dumps(network, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    OUT_HTML.write_text(page.replace("__NETWORK__", embedded), encoding="utf-8", newline="\n")

    print(f"\n{len(names)} co-authors, {n_shared} papers with {ROOT}, "
          f"{len(papers) - n_shared} more between co-authors, {len(network['links'])} links, "
          f"{len(second_circle)} people in the second circle")
    print(f"Wrote {OUT_JSON.relative_to(HERE)} and {OUT_HTML.relative_to(HERE)}")


if __name__ == "__main__":
    main()
