# coauthors

Explore my collaboration network: who I have written papers with, and who among
them has written with whom. Point at a link to see the papers behind it, or click a
person to list theirs.

The page is `index.html`, a single file that needs nothing else. Open it in a browser.

## Rebuild it

```bash
python make_coauthors.py             # about 20 seconds
python make_coauthors.py --bib-only  # skips OpenAlex
```

Needs Python and nothing else. Run it again after adding a paper to
`publications.bib`, which lives in the [CV repo](https://github.com/DominiqueMakowski/CV).
The script reads the copy in a `CV` folder next to this one if there is one, and the
copy on GitHub otherwise.

Read what it prints: co-authors it could not find in OpenAlex, names that may be one
person spelled two ways, and papers OpenAlex credits to me that are not in the `.bib`.

## What is in it

**People.** Every co-author in `publications.bib`, including those on preprints and
papers under review. Nobody else: co-authors of co-authors would add roughly 11,700
people (December 2026; 7,600 leaving out papers with more than 20 authors). About 480
of those have written with three or more of the co-authors here, which would be the
place to start.

**Links.** The papers two people wrote together. Those with me come from the `.bib`.
Those without me come from [OpenAlex](https://openalex.org), and are used only to link
people already in the network. Co-authors are matched to OpenAlex through the papers we
share rather than by name, which avoids namesakes. OpenAlex is not used for the main
list because it counts every CRAN release of an R package as a separate work.

## Files

| File | Content |
|------|---------|
| `index.html` | The page. Generated, do not edit |
| `template.html` | The page without its data. Edit this one, then run the script |
| `make_coauthors.py` | Builds `data/coauthors.json` and `index.html` |
| `bibtex.py` | Reads the `.bib` |
| `data/coauthors.json` | The data, described below |
| `old/` | The previous version: an R script that drew the network from Google Scholar, with its data and figure |

`data/coauthors.json` holds:

| Field | Content |
|-------|---------|
| `nodes` | `id` (the name), `papers` with me, `first_year` (null if nothing is published yet), `openalex` ids |
| `links` | `source`, `target`, `weight` (all papers together), `weight_with_root` (those with me), `papers` (ids) |
| `papers` | by id: `title`, `year`, `status` (if there is no year), `venue`, `url`, `authors`, `with_root`. For papers without me, `authors` lists only the co-authors in the network |

## The old version

`old/make_data_coauthors.R` scraped the co-author lists of my Google Scholar profile
into `old/data/data_network.csv` and drew `old/img/collaboration_network.png`. Scholar
only lists co-authors who have a profile and whom I accepted by hand, so it
undercounts. Run it from inside `old/`, and first remove line 111, which writes to a
lab website folder that no longer exists.
