"""Build one network-free HTML file with the standard library (Python 3.11+)."""

import base64
import hashlib
import html
import json
from pathlib import Path

import tomllib

from leasebrief import ADDRESS_STATES, DHCP, HINTS, LABELS, MAX_BYTES

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parser_script() -> str:
    config = {
        "labels": LABELS,
        "dhcp": DHCP,
        "addressStates": ADDRESS_STATES,
        "hints": HINTS,
        "limit": MAX_BYTES,
        "example": read(ROOT / "examples/office.txt"),
    }
    data = json.dumps(config, ensure_ascii=True).replace("<", r"\u003c")
    return f"const config = {data};\n" + read(WEB / "parser.js")


def digest(content: str) -> str:
    hashed = hashlib.sha256(content.encode("utf-8")).digest()
    return "sha256-" + base64.b64encode(hashed).decode("ascii")


def build() -> str:
    version = tomllib.loads(read(ROOT / "pyproject.toml"))["project"]["version"]
    script = '"use strict";\n(() => {\n' + parser_script() + read(WEB / "app.js") + "\n})();"
    style = read(WEB / "style.css")
    if "</script" in script.lower() or "</style" in style.lower():
        raise ValueError("Unexpected closing tag in embedded asset")
    page = read(WEB / "template.html")
    tokens = {
        "@@SCRIPT_HASH@@": digest(script),
        "@@STYLE_HASH@@": digest(style),
        "@@VERSION@@": version,
        "@@LICENSE@@": html.escape(read(ROOT / "LICENSE")),
        "@@STYLE@@": style,
        "@@SCRIPT@@": script,
    }
    for token, value in tokens.items():
        if token not in page:
            raise ValueError(f"Missing token {token}")
        page = page.replace(token, value)
    return page


if __name__ == "__main__":
    target = ROOT / "dist/leasebrief-offline.html"
    target.parent.mkdir(exist_ok=True)
    target.write_text(build(), encoding="utf-8", newline="\n")
    print(target)
