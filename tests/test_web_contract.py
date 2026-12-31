"""Static dashboard contracts complement, but do not replace, browser QA."""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re


WEB=Path(__file__).resolve().parents[1]/"web"


class Dashboard(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=[]
        self.tabs=[]
        self.links=[]
        self.assets=[]
        self.viewport=False

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if "data-tab" in a:
            self.tabs.append(a["data-tab"])
        if "data-open-tab" in a:
            self.links.append(a["data-open-tab"])
        if tag=="meta" and a.get("name")=="viewport" and "width=device-width" in a.get("content",""):
            self.viewport=True
        for key in ("src","href"):
            if a.get(key,"").startswith("/static/"):
                self.assets.append(a[key].split("?",1)[0].removeprefix("/static/"))


def test_dashboard_has_unique_ids_navigation_and_local_assets():
    d=Dashboard();d.feed((WEB/"index.html").read_text(encoding="utf-8"))
    assert d.viewport
    assert not [id for id,n in Counter(d.ids).items() if n>1]
    assert len(d.tabs)==12 and all(t in d.ids for t in d.tabs+d.links)
    assert d.assets and all((WEB/a).is_file() for a in d.assets)
    from src.deployment import STATIC_ASSETS
    assert {"/static/"+a for a in d.assets}==STATIC_ASSETS
    assert "ucl-private-fixtures" in d.ids and "demo-notice" in d.ids


def test_literal_dom_references_resolve_to_existing_dashboard_elements():
    d=Dashboard();d.feed((WEB/"index.html").read_text(encoding="utf-8"))
    pattern=re.compile(r'\$\(\s*["\']([^"\']+)["\']\s*\)|(?<![.\w])set\(\s*["\']([^"\']+)["\']\s*,')
    missing=[]
    for script in WEB.glob("*.js"):
        for match in pattern.finditer(script.read_text(encoding="utf-8")):
            target=match.group(1) or match.group(2)
            if target not in d.ids:
                missing.append((script.name,target))
    assert not missing


def test_dashboard_uses_text_sinks_and_no_inline_event_handlers():
    for script in WEB.glob("*.js"):
        source=script.read_text(encoding="utf-8")
        assert not re.search(r"\b(?:innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b|\beval\s*\(",source),script.name
    source=(WEB/"index.html").read_text(encoding="utf-8")
    assert not re.search(r"\son\w+\s*=",source,flags=re.I)
    assert ".textContent=" in (WEB/"app.js").read_text(encoding="utf-8")
