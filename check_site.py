"""Offline sanity checks for the static website (no server needed)."""

import re
from html.parser import HTMLParser
from pathlib import Path

SITE = Path(__file__).resolve().parent / "website"


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.anchors: list[str] = []
        self.assets: list[str] = []
        self.external_scripts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        data = {key: value or "" for key, value in attrs}
        if "id" in data:
            self.ids.add(data["id"])
        if tag == "a" and data.get("href", "").startswith("#"):
            self.anchors.append(data["href"][1:])
        for key in ("href", "src"):
            value = data.get(key, "")
            if value and not re.match(r"^(https?:|data:|#|mailto:)", value):
                self.assets.append(value)
        if tag == "script" and data.get("src", "").startswith("http"):
            self.external_scripts.append(data["src"])


for filename in ("index.html", "privacy.html"):
    page = Page()
    page.feed((SITE / filename).read_text(encoding="utf-8"))

    missing_anchors = sorted(set(page.anchors) - page.ids)
    assert not missing_anchors, f"{filename}: broken anchors {missing_anchors}"

    missing_assets = sorted(
        asset.split("#")[0]
        for asset in page.assets
        if not (SITE / asset.split("#")[0]).exists()
    )
    assert not missing_assets, f"{filename}: missing assets {missing_assets}"

    assert not page.external_scripts, f"{filename}: external scripts found"

    print(f"{filename}: {len(page.ids)} ids, {len(page.assets)} local assets - OK")

print("SITE CHECK PASSED")
