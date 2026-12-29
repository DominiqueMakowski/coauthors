# AGENTS.md

Notes for AI agents working in this repository. This file is committed and
public, so keep anything private out of it.

## What this repo is

Dominique Makowski's co-author network: a script that builds the data and a web
page that shows it. `README.md` explains what is in the network, how to rebuild
it and what the data file holds. Read it first.

- `index.html` is **generated**. Edit `template.html` and run
  `python make_coauthors.py`, which writes the first from the second.
- **People and papers are corrected in `publications.bib` in the CV repo**
  (`DominiqueMakowski/CV`), never here. A wrong name in the figure is a wrong name
  in that file. Take first names from the paper or its DOI record: nine had been
  guessed from initials, and were corrected in December 2026.
- **Affiliations are corrected in `PLACES`**, at the top of `make_coauthors.py`. Only
  enter a place given by Dominique, or found on a paper or on the person's own page.
- The colours in `template.html` were chosen as a set, so that any two can be told
  apart by colour-blind readers, in light and in dark. Do not change one on its own.
  Both websites below repeat them, and the groups of places they stand for: carry a
  change over to them.
- **Two websites read `data/coauthors.json` from the published page**, so do not move or
  rename it, and change its format only together with them. They use `root`; `id`,
  `papers`, `h_index` and `places` (`city`, `country`, `papers`) in `nodes`; and
  `source`, `target` and `weight` in `links`. If the data does not load or does not fit,
  they hide the figure and keep the link here.
- The script and the page have no dependencies. Keep it that way: no Python
  packages, no JavaScript library, nothing loaded from another server.
- `old/` is the previous version (R, Google Scholar), kept for reference. Do not
  develop it.

## One set of data here, both websites drawing from it

**Status (29 December 2026): the page and the network on both websites are online.**
Update this section as things change.

The aim is a single copy of the data. This repo builds it and shows the full network;
the two websites fetch it from `https://dominiquemakowski.com/coauthors/` and draw a
light version. They hold no network data of their own, so pushing an update here
reaches both.

This replaces the first plan, which was an embedded frame on the lab website and only a
link on the personal one. There is no need for an `?embed` option any more.

### This page

- Published by GitHub Pages from `main`, `/ (root)`. Pushing is what updates it. In
  links, use https://dominiquemakowski.com/coauthors/, because
  `dominiquemakowski.github.io/coauthors/` redirects to it.
- [x] Add a title, a sentence of introduction, and links back to the two websites, which
      both send readers here.
- [ ] Make this repo public, if wanted. It still answered 404 to anonymous visitors on
      29 December 2026, so it appears to be private, but the page is online anyway.

### The light version

The same drawing on both websites: Dominique's co-authors only, with no second circle,
search, zoom or list of papers, and a link here for those. Dots follow the h-index,
except Dominique's, which is as large as the largest. Pointing at somebody shows who they
have written with. The code is copied, not shared, so a change to one is usually wanted
in the other.

- **Personal website** (`DominiqueMakowski/DominiqueMakowski.github.io`): the
  Collaboration Network section at the bottom of `index.html`, drawn by `network.js`,
  with its styles in `style.css`.
- **Lab website** (`RealityBending/RealityBending.github.io`): the top of the People >
  Collaborations tab, drawn by `collaborations/network.js`, with its styles in
  `css/09-collaborations.css`. Its `docs/people.md` has the details. The Close
  Collaborators and Consultants lists below it are separate and written by hand.

### Possible later

- Rebuild on a schedule with GitHub Actions. The script already reads
  `publications.bib` from GitHub when there is no local CV repo, so it can run there
  as it is.
