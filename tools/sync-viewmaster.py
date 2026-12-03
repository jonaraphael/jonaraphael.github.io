"""Publish the View-Master print page at /viewmaster/ from the project's printing/ folder.

The page's example pair comes from the project's scenes/02-cat, a CC0 photograph.
The framing page at /viewmaster/framing/ comes from the project's framing/ folder.

    python tools/sync-viewmaster.py                      # from the project's main branch on GitHub
    python tools/sync-viewmaster.py --from ../view-master-reel-maker/printing
"""

import argparse
import re
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

SOURCE = "https://raw.githubusercontent.com/jonaraphael/view-master-reel-maker/main/printing/"
PAGES = ("index.html", "print-resolution.html")
FILES = PAGES + (
    "assets/dots/original.webp",
    "assets/dots/dots-230.webp",
    "assets/dots/dots-170.webp",
    "assets/dots/blocks-230.webp",
    "assets/dots/blocks-170.webp",
    "proofs/fit-test-film.pdf",
    "proofs/fit-test-faces.pdf",
    "proofs/fit-test-film-4x5.pdf",
    "proofs/fit-test-chips.pdf",
)
# Published path -> path from printing/, for files that live elsewhere in the project.
ELSEWHERE = {
    "example/02-L.png": "../scenes/02-cat/out/02-L.png",
    "example/02-R.png": "../scenes/02-cat/out/02-R.png",
    "framing/index.html": "../framing/index.html",
}
FRAMING = "framing/index.html"
# `vmreel reel` writes a copy of the page with a reel's pictures listed in this
# element, for use beside those pictures. The published page carries none.
EMPTY_MANIFEST = b'<script id="reel-manifest" type="application/json">null</script>'
EMBEDDED_PICTURE = re.compile(rb"[A-Za-z0-9+/]{512,}")
# `vmreel frame` serves the framing page with this element set to true, which
# makes the page talk to that tool. Published, it stays null: the page keeps
# the photographs in the browser, and its own policy allows no network request.
NO_TOOL = b'<script id="frame-host" type="application/json">null</script>'
NO_NETWORK = re.compile(rb"""<meta http-equiv="Content-Security-Policy" content="(default-src 'none';[^"]*)">""")


def read(source, name):
    """Bytes of one file, or None when the source does not have it."""
    name = ELSEWHERE.get(name, name)
    if isinstance(source, Path):
        path = source / name
        return path.read_bytes() if path.is_file() else None
    try:
        with urlopen(Request(urljoin(source, name), headers={"Cache-Control": "no-cache"}), timeout=45) as response:
            return response.read()
    except HTTPError as error:
        if error.code == 404:
            return None
        raise


def check(name, data):
    if name == "index.html" and EMPTY_MANIFEST not in data:
        raise SystemExit("index.html has a filled or missing reel manifest; nothing published")
    if name == FRAMING and NO_TOOL not in data:
        raise SystemExit(f"{name} is set to talk to a framing tool, or has lost that setting; nothing published")
    if name == FRAMING and (not (policy := NO_NETWORK.search(data)) or b"connect-src" in policy[1] or b"http" in policy[1]):
        raise SystemExit(f"{name} has no content policy that forbids network requests; nothing published")
    if name in PAGES + (FRAMING,) and EMBEDDED_PICTURE.search(data):
        raise SystemExit(f"{name} embeds base64 data; nothing published")
    if name.endswith(".webp") and not (data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        raise SystemExit(f"{name} is not a WebP image; nothing published")
    if name.endswith(".png") and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise SystemExit(f"{name} is not a PNG image; nothing published")
    if name.endswith(".pdf") and not data.startswith(b"%PDF-"):
        raise SystemExit(f"{name} is not a PDF; nothing published")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from", dest="source", type=Path, help="a local printing/ folder in place of GitHub")
    source = parser.parse_args().source or SOURCE

    found = {name: read(source, name) for name in FILES + tuple(ELSEWHERE)}
    if found["index.html"] is None:
        # Exit 0: the hourly run stays green while the project has no page there.
        print(f"no index.html at {source}; the published copy stays as it is")
        raise SystemExit(0)
    for name, data in found.items():
        if data is not None:
            check(name, data)

    output = Path(__file__).resolve().parents[1] / "viewmaster"
    for name, data in found.items():
        if data is None:
            # A file the source lacks keeps its published copy.
            print(f"kept   {name}")
            continue
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        changed = not target.is_file() or target.read_bytes() != data
        if changed:
            target.write_bytes(data)
        print(f"{'wrote ' if changed else 'same  '} {name}")
