"""A small BibTeX reader for publications.bib, so that nothing has to be installed.

Copied from cv/tools/bibtex.py in the CV repo, without the parts that format
citations. If the .bib ever uses something this cannot read, fix it there first.
"""

from __future__ import annotations

import re

# LaTeX-isms that survive in a hand-written .bib. Applied to every field value.
TEX = [
    (r"\&", "&"),
    (r"\%", "%"),
    (r"\_", "_"),
    ("---", "—"),
    ("--", "–"),
    ("``", "“"),
    ("''", "”"),
    ("~", " "),
]

ENTRY_RE = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", re.S)


def _fields(body: str) -> dict:
    """Split an entry body into fields, respecting nested braces."""
    out, i, n = {}, 0, len(body)
    while i < n:
        m = re.compile(r"\s*(\w+)\s*=\s*").match(body, i)
        if not m:
            break
        name, i = m.group(1).lower(), m.end()
        if body[i] == "{":
            depth, start = 0, i
            while i < n:
                if body[i] == "{":
                    depth += 1
                elif body[i] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            value, i = body[start + 1 : i], i + 1
        elif body[i] == '"':
            j = body.index('"', i + 1)
            value, i = body[i + 1 : j], j + 1
        else:
            m2 = re.compile(r"[^,}]*").match(body, i)
            value, i = m2.group(0).strip(), m2.end()
        out[name] = " ".join(value.split())
        m3 = re.compile(r"\s*,\s*").match(body, i)
        i = m3.end() if m3 else n
    return out


def parse(text: str) -> dict:
    """Parse the text of a .bib into {cite key: {field: value}}, with `type` and `key`."""
    # Strip whole-line % comments; they are documentation, not data.
    text = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("%"))

    entries, seen = {}, set()
    for m in ENTRY_RE.finditer(text):
        kind, key = m.group(1).lower(), m.group(2)
        if key in seen:
            raise ValueError(f"duplicate cite key: {key}")
        seen.add(key)
        depth, i = 1, m.end()
        while i < len(text) and depth:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        fields = _fields(text[m.end() : i - 1])
        for a, b in TEX:
            fields = {k: v.replace(a, b) for k, v in fields.items()}
        fields["type"], fields["key"] = kind, key
        entries[key] = fields
    return entries


def split_authors(field: str) -> list:
    """`Last, First and Last, First` -> [(last, given), ...]."""
    out = []
    for name in re.split(r"\s+and\s+", field):
        name = name.strip()
        if "," in name:
            last, given = name.split(",", 1)
        else:  # `Given Last`, which this .bib does not use but which is legal
            bits = name.rsplit(" ", 1)
            last, given = (bits[1], bits[0]) if len(bits) == 2 else (name, "")
        out.append((last.strip(), given.strip()))
    return out


def link_for(entry: dict):
    if entry.get("doi"):
        return "https://doi.org/" + entry["doi"]
    return entry.get("url") or None
