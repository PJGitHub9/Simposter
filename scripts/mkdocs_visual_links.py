"""MkDocs hook (mkdocs.yml `hooks:`) for the visual guides.

1. `<!-- chooser-table: NAME -->` in a page becomes a table of every answer of
   the question guide NAME in docs/assets/data/choosers.json, so the answers
   are in the page for search and for readers without JavaScript.

2. It checks the links MkDocs itself can't see.

MkDocs checks Markdown links, but not:
  - the answers' links in the question guides (docs/assets/data/choosers.json),
  - `click` lines in Mermaid diagrams,
  - links inside the notes of clickable screenshots (`.sp-tip` in raw HTML).

Each one must point at a page that was built, and at an anchor that page has.
A broken one is a warning, so `mkdocs build --strict` (the Docs workflow) fails.
"""
import json
import logging
import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

log = logging.getLogger("mkdocs.hooks.visual_links")

_CLICK = re.compile(r'^\s*click\s+\S+\s+(?:href\s+)?"([^"]+)"', re.M)
_FENCE = re.compile(r"```mermaid\n(.*?)```", re.S)

_links = []  # (where, built page the link starts from, href)


class _Ids(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        for k, v in attrs:
            if k == "id" and v:
                self.ids.add(v)


class _TipLinks(HTMLParser):
    """hrefs of <a> tags inside an element whose class has sp-tip."""

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if self.depth:
            self.depth += 1
            if tag == "a" and a.get("href"):
                self.hrefs.append(a["href"])
        elif "sp-tip" in (a.get("class") or "").split():
            self.depth = 1

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1


def on_pre_build(config, **kwargs):
    _links.clear()


_TABLE = re.compile(r"^([ \t]*)<!--\s*chooser-table:\s*([a-z0-9-]+)\s*-->", re.M)


def _load_choosers(config):
    path = Path(config["docs_dir"]) / "assets" / "data" / "choosers.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _paths(tree):
    """Every (answers, result node) from the start, depth first."""
    out, nodes = [], tree.get("nodes", {})

    def walk(nid, answers, seen):
        node = nodes.get(nid)
        if not node or nid in seen:
            return
        if "q" not in node:
            out.append((answers, node))
            return
        for a in node.get("a", []):
            walk(a.get("go"), answers + [a.get("t", "")], seen | {nid})

    walk(tree.get("start"), [], frozenset())
    return out


def _cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def _table(name, tree, page_src):
    here = posixpath.dirname(page_src)
    rows = ["| If you answer | Use | Read more |", "|---|---|---|"]
    for answers, node in _paths(tree):
        links = []
        for text, path in node.get("links", [])[:2]:
            page, _, anchor = path.partition("#")
            rel = posixpath.relpath(page, here or ".")
            links.append(f"[{_cell(text)}]({rel}{'#' + anchor if anchor else ''})")
        rows.append(f"| {_cell(' → '.join(answers))} | **{_cell(node.get('r', ''))}** | {' · '.join(links)} |")
    return "\n".join(rows)


def on_page_markdown(markdown, page, config, files, **kwargs):
    if _TABLE.search(markdown):
        data = _load_choosers(config)

        def repl(m):
            indent, name = m.group(1), m.group(2)
            tree = data.get(name)
            if not tree:
                log.warning("%s: no question guide called %r in choosers.json", page.file.src_uri, name)
                return ""
            return "\n".join(indent + row for row in _table(name, tree, page.file.src_uri).split("\n"))

        markdown = _TABLE.sub(repl, markdown)
    for block in _FENCE.findall(markdown):
        for href in _CLICK.findall(block):
            _links.append((f"{page.file.src_uri} (diagram)", page.file.dest_uri, href))
    return markdown


def on_post_build(config, **kwargs):
    site = Path(config["site_dir"])

    data = _load_choosers(config)
    for name, tree in data.items():
        if name.startswith("_"):
            continue
        nodes = tree.get("nodes", {})
        if tree.get("start") not in nodes:
            log.warning("choosers.json %s: start %r is not a node", name, tree.get("start"))
        for nid, node in nodes.items():
            for a in node.get("a", []):
                if a.get("go") not in nodes:
                    log.warning("choosers.json %s/%s: answer %r goes to %r, which is not a node",
                                name, nid, a.get("t"), a.get("go"))
            for _text, path in node.get("links", []):
                page, _, anchor = path.partition("#")
                href = page[:-3] + ".html" if page.endswith(".md") else page
                _links.append((f"choosers.json {name}/{nid}", "index.html", href + (f"#{anchor}" if anchor else "")))

    for html in site.rglob("*.html"):
        text = html.read_text(encoding="utf-8", errors="replace")
        if "sp-tip" not in text:
            continue
        p = _TipLinks()
        p.feed(text)
        rel = html.relative_to(site).as_posix()
        for href in p.hrefs:
            _links.append((f"{rel} (screenshot note)", rel, href))

    ids_cache = {}
    for where, start, href in _links:
        parts = urlsplit(href)
        if parts.scheme or parts.netloc:
            continue  # outside the site
        if parts.path:
            target = posixpath.normpath(posixpath.join(posixpath.dirname(start), parts.path))
        else:
            target = start
        f = site / target
        if target.startswith("..") or not f.is_file():
            log.warning("%s: link %r goes to %s, which isn't a page on the site", where, href, target)
            continue
        if parts.fragment:
            if target not in ids_cache:
                p = _Ids()
                p.feed(f.read_text(encoding="utf-8", errors="replace"))
                ids_cache[target] = p.ids
            if parts.fragment not in ids_cache[target]:
                log.warning("%s: link %r: %s has no #%s", where, href, target, parts.fragment)
