# coauthors

Explore my collaboration network: who I have written papers with, and who among
them has written with whom. Point at a link to see the papers behind it, or click a
person to list theirs. The colours show where people worked at the time.

[![The network page: co-authors as dots, coloured by place and linked when they have written together](screenshot.png)](https://dominiquemakowski.com/coauthors/)

The page is `index.html`, a single file that needs nothing else. Open it in a browser.

## Rebuild it

```bash
python make_coauthors.py             # about 20 seconds
python make_coauthors.py --bib-only  # skips OpenAlex, so nearly no affiliations
```

Needs Python and nothing else. Run it again after adding a paper to
`publications.bib`, which lives in the [CV repo](https://github.com/DominiqueMakowski/CV).
The script reads the copy in a `CV` folder next to this one if there is one, and the
copy on GitHub otherwise.

Read what it prints: co-authors it could not find in OpenAlex, names that may be one
person spelled two ways, papers OpenAlex credits to me that are not in the `.bib`, and
co-authors with no known affiliation.

OpenAlex allows 1,000 requests a day without an account, and a rebuild uses about 100.
Past that, the script says OpenAlex is not answering and writes nothing.

## What is in it

**People.** Every co-author in `publications.bib`, including those on preprints and
papers under review.

**The second circle.** The rings are people who have not written with me but have with
several of my co-authors: at least 2 papers, with at least 4 of them. Papers with more
than 20 authors do not count. That is 49 people in December 2026. Everybody would be about
8,300, and asking for 3 co-authors instead of 4 would give 168, mostly the colleagues of a
few large laboratories. The three limits are at the top of `make_coauthors.py`.

**Links.** The papers two people wrote together. Those with me come from the `.bib`.
Those without me come from [OpenAlex](https://openalex.org), and are used only to link
the co-authors and to find the second circle. Co-authors are matched to OpenAlex through
the papers we share rather than by name, which avoids namesakes. OpenAlex is not used for
the main list because it counts every CRAN release of an R package as a separate work.

**Colours.** Where each co-author worked when we wrote together, from the affiliations
OpenAlex reads off our papers. Institutions are grouped by place, because one laboratory
can appear under six names. Somebody whose papers with me came from places of different
colours gets a split dot, in proportion to the papers.

A quarter of the co-authors have no affiliation on our papers, preprints above all. They
get the place that comes up most in their own papers from the same years (two either
side), and the page says so. That is less certain, as OpenAlex sometimes files a
namesake's papers with them: correct it in `PLACES`, at the top of `make_coauthors.py`,
and list the person in `NAMESAKES` if their whole OpenAlex record is mixed up. The second
circle is placed the same way, by the papers written with my co-authors.
An empty dot means unknown. The colours themselves are in `GROUPS`, in `template.html`.

**Sizes.** The dots show the h-index from OpenAlex or, from the menu, the papers written
with me. Expect the h-index to differ from Google Scholar, which counts more citations.
Somebody without one gets the smallest dot. The larger the dot, the larger the name. Where
there is no room for all the names, those of my co-authors come before those of the second
circle, then larger dots before smaller ones. Zoom in to see the rest.

## Files

| File | Content |
|------|---------|
| `index.html` | The page. Generated, do not edit |
| `template.html` | The page without its data. Edit this one, then run the script |
| `screenshot.png` | The picture above, taken by hand in December 2026 |
| `make_coauthors.py` | Builds `data/coauthors.json` and `index.html` |
| `bibtex.py` | Reads the `.bib` |
| `data/coauthors.json` | The data, described below |
| `old/` | The previous version: an R script that drew the network from Google Scholar, with its data and figure |

`data/coauthors.json` holds:

| Field | Content |
|-------|---------|
| `nodes` | `id` (the name), `papers` with me, `first_year` (null if nothing is published yet), `openalex` ids, `h_index` (null if unknown), `places` (`city`, `country`, and `papers` with me from there), `places_from` (`shared papers`, `own papers`, `by hand`, or null if unknown) |
| `links` | `source`, `target`, `weight` (all papers together), `weight_with_root` (those with me), `papers` (ids) |
| `second_circle` | as in `nodes`, without the papers with me, and `with`: the co-authors they wrote with, each with the paper ids |
| `papers` | by id: `title`, `year`, `status` (if there is no year), `venue`, `url`, `authors`, `with_root`. For papers without me, `authors` lists only the co-authors in the network |

## The old version

`old/make_data_coauthors.R` scraped the co-author lists of my Google Scholar profile
into `old/data/data_network.csv` and drew `old/img/collaboration_network.png`. Scholar
only lists co-authors who have a profile and whom I accepted by hand, so it
undercounts. Run it from inside `old/`, and first remove line 111, which writes to a
lab website folder that no longer exists.
