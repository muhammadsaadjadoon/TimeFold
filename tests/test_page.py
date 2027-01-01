"""The page has no build step, so its parts are checked here."""

import json
import re

from fastapi.testclient import TestClient

from timefold import lab, server


def test_every_part_is_there():
    with TestClient(server.app) as c:
        page = c.get("/").text
        for name in re.findall(r'(?:href|src)="([^"#]+)"', page):
            assert c.get(f"/{name}").status_code == 200, name
        code = "".join(f.read_text(encoding="utf-8") for f in server.STATIC.glob("*.js"))
        for part in set(re.findall(r"\$\('([a-z]+)'\)", code)):
            assert f'id="{part}"' in page, part
        for name in re.findall(r"from '\./([a-z]+\.js)'", code):
            assert c.get(f"/{name}").status_code == 200
        assert all(f"'{s}'" in code for s in lab.SCHEMES)
        assert not re.search(r"https?://(?!www\.w3\.org|github\.com/muh|muhammad|www\.linkedin)", page + code)


def test_cartridge_notes_match_the_files():
    ready = json.loads((server.READY / "index.json").read_text(encoding="utf-8"))
    for cid, i in ready.items():
        _, d = server.loaded(cid)
        assert set(i["setup"]["features"]) == set(d.X) and len(d.t) == i["rows"]
