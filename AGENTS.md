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
  enter a place found on a paper or on the person's own page.
- The colours in `template.html` were chosen as a set, so that any two can be told
  apart by colour-blind readers, in light and in dark. Do not change one on its own.
- The script and the page have no dependencies. Keep it that way: no Python
  packages, no JavaScript library, nothing loaded from another server.
- `old/` is the previous version (R, Google Scholar), kept for reference. Do not
  develop it.

## Plan: one page here, both websites pointing to it

**Status: the page is online (step 1), the rest is not started (29 December 2026).**
Dominique asked for the plan to be written down and not carried out yet. Do not edit
either website until asked.
Update this section as steps are done.

The aim is a single copy. This repo's page shows the network; the lab website and
the personal website point to it and hold no network data of their own, so an
update here reaches both.

### 1. Publish the page

- [x] Commit and push this repo. Pushing again is what updates the page.
- [x] Push the CV repo after this one.
- [ ] Make this repo public, if wanted. It still answered 404 to anonymous visitors on
      29 December 2026, so it appears to be private, but the page is online anyway.
- [x] GitHub > Settings > Pages > Deploy from a branch > `main`, `/ (root)`.
- [x] Check https://dominiquemakowski.com/coauthors/. That is the address to use
      in links: `dominiquemakowski.github.io/coauthors/` redirects to it, because
      the personal website has a custom domain.

### 2. Prepare the page for its two uses

It is now a bare figure, which suits neither use fully.

- [ ] On its own: add a title, a sentence of introduction, and links back to the
      two websites.
- [ ] Inside another page: add an `?embed` option that hides the title and the
      table and removes the outer margin.
- [ ] When embedded, do not let the mouse wheel zoom until the figure has been
      clicked. Otherwise a reader scrolling down the page gets stuck in it.
- [ ] When embedded, let the host page choose light or dark (`?theme=dark`). The
      page follows the visitor's own setting, which can clash with the site around it.

### 3. Lab website (`RealityBending/RealityBending.github.io`)

Read that repo's own `AGENTS.md` and the `docs/` file for the area first.

The People > Collaborations tab already shows a network, built from the old Google
Scholar data: 181 people, including co-authors of co-authors, and no paper titles.
It is drawn by `collaborations/collaborations.js` into `#collaboration-network` in
`index.html`.

- [ ] Replace `#collaboration-network` with an `<iframe>` of
      `https://dominiquemakowski.com/coauthors/?embed`, with a `title` and
      `loading="lazy"`, and a link under it to open the full page.
- [ ] Reword the introduction. It describes the lab's network, while this one is
      Dominique's co-authors.
- [ ] Remove what is then unused: `collaborations/data_graph.json`,
      `collaborations/data_layout.json`, the network code in `collaborations.js` and
      the `.collaboration-network*` rules in `css/09-collaborations.css`.
- [ ] **Keep** the Close Collaborators and Consultants lists. They are in the same
      tab, script and stylesheet, and read `collaborations_manifest.json`.
- [ ] Check it with the tab opened from another tab. The panel is `hidden` at
      first, so the frame starts with no size; the figure should refit when shown.

### 4. Personal website (`DominiqueMakowski/DominiqueMakowski.github.io`)

A one-page signpost, so a link is enough, not an embedded copy.

- [ ] Add a card to `index.html`, either beside the lab in Research or in
      Miscellaneous. Cards need an 800 x 450 px thumbnail in `img/`: a screenshot
      of the network would do.
- [ ] Add the address to `sitemap.xml` and `llms.txt`, as that repo's README asks.

### To decide with Dominique

- Lab website: embed the figure (suggested, since that tab already shows a network)
  or only link to it?
- Personal website: Research or Miscellaneous?

### Possible later

- Rebuild on a schedule with GitHub Actions. The script already reads
  `publications.bib` from GitHub when there is no local CV repo, so it can run there
  as it is.
- Co-authors of co-authors. The README has the numbers.
