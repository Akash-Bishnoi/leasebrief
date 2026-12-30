"""Create a support summary from English ipconfig output without echoing it."""

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from ipaddress import ip_address
from pathlib import Path

MAX_BYTES = 1024 * 1024
HEADER = re.compile(r"\badapter\s+\S", re.IGNORECASE | re.ASCII)
LABELS = {
    "ipv4 address": "ipv4",
    "autoconfiguration ipv4 address": "ipv4",
    "ipv6 address": "ipv6",
    "temporary ipv6 address": "ipv6",
    "link-local ipv6 address": "ipv6",
    "default gateway": "gateway",
    "dns servers": "dns",
    "dhcp enabled": "dhcp",
    "media state": "media",
}
DHCP = {"yes": "enabled", "no": "disabled"}
# A non-preferred Windows address state takes priority over the address range.
ADDRESS_STATES = ("duplicate", "invalid", "tentative", "deprecated")
HINTS = {
    "check_link": "If you expected this adapter to be in use, check its cable or Wi-Fi connection.",
    "duplicate": "Windows flagged a duplicate address. Check for an address conflict.",
    "invalid": "Windows marked an address invalid. Check for a valid address on this adapter.",
    "tentative": "Windows is checking an address for conflicts. Check its state again shortly.",
    "deprecated": "An address is deprecated. Check for a preferred address for new connections.",
    "check_lease": "Only link-local IPv4 is listed with DHCP enabled. Check the lease if you need IPv4.",
    "check_gateway": "The gateway field is empty. Check whether this adapter needs a default route.",
}


@dataclass
class _Adapter:
    dhcp: str = "unknown"
    disconnected: bool = False
    ipv4: set[str] = field(default_factory=set)
    ipv6: set[str] = field(default_factory=set)
    gateway: set[str] = field(default_factory=set)
    dns: set[str] = field(default_factory=set)
    seen: set[str] = field(default_factory=set)
    invalid: set[str] = field(default_factory=set)

    def observe(self, key: str, value: str) -> None:
        """Retain categories only. No source strings are included in the report."""
        self.seen.add(key)
        if key == "dhcp":
            self.dhcp = DHCP.get(value.lower(), "unknown")
            return
        if key == "media":
            self.disconnected = value.lower() == "media disconnected"
            return
        if not value:
            return
        literal, _, status = value.partition("(")
        try:
            addr = ip_address(literal.strip())
        except ValueError:
            self.invalid.add(key)
            return
        values = getattr(self, key)
        state, closed, _ = status.lower().partition(")")
        if key in ("dns", "gateway"):
            values.add(f"IPv{addr.version}")
        elif addr.version != int(key[-1]):
            self.invalid.add(key)
        elif closed and state in ADDRESS_STATES:
            values.add(state)
        elif addr.is_unspecified:
            values.add("unspecified")
        elif addr.is_loopback:
            values.add("loopback")
        elif addr.is_link_local:
            values.add("link-local")
        else:
            values.add("non-link-local")

    def categories(self, key: str) -> list[str]:
        items = set(getattr(self, key))
        if key in self.invalid:
            items.add("unparsed")
        if not items:
            items.add("empty" if key in self.seen else "unlisted")
        return sorted(items)

    def report(self, number: int) -> dict:
        hints = []
        if self.disconnected:
            hints.append("check_link")
        else:
            kinds = self.ipv4 | self.ipv6
            hints.extend(state for state in ADDRESS_STATES if state in kinds)
            if self.dhcp == "enabled" and self.categories("ipv4") == ["link-local"]:
                hints.append("check_lease")
            if self.categories("gateway") == ["empty"] and "non-link-local" in kinds:
                hints.append("check_gateway")
        return {
            "adapter": number,
            "media": "disconnected" if self.disconnected else "unknown",
            "dhcp": self.dhcp,
            **{key: self.categories(key) for key in ("ipv4", "ipv6", "gateway", "dns")},
            "checks": hints,
        }


def summarize(text: str) -> list[dict]:
    """Return one summary per recognized adapter, or raise ValueError for unsupported input."""
    adapters = []
    current = None
    continuation = None
    header_indent = 0
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continuation = None
            continue
        indent = len(line) - len(line.lstrip())
        label, sep, value = stripped.partition(":")
        # A pasted capture may be indented as a whole. Look for "adapter" only
        # before the first colon so a description cannot start another section.
        if stripped.endswith(":") and HEADER.search(label):
            header_indent = indent
            current = _Adapter()
            adapters.append(current)
            continuation = None
            continue
        if current is None:
            continue
        if indent <= header_indent:
            continuation = None
            current = None
            continue
        key = LABELS.get(label.rstrip(". \t").lower()) if sep else None
        if key:
            current.observe(key, value.strip())
            continuation = key if key in ("dns", "gateway") else None
        elif continuation and re.fullmatch(
            r"[0-9a-fA-F:.]+(?:%[0-9]+)?", stripped.partition("(")[0].rstrip()
        ):
            # Wrapped addresses can have the same status suffix as the first.
            current.observe(continuation, stripped)
        else:
            continuation = None

    if not any(adapter.seen for adapter in adapters):
        raise ValueError("No supported adapter fields. Use English ipconfig /all output.")
    return [a.report(n) for n, a in enumerate(adapters, start=1)]


def as_text(reports: list[dict]) -> str:
    blocks = []
    for report in reports:
        media = " (disconnected)" if report["media"] == "disconnected" else ""
        lines = [f"Adapter {report['adapter']}{media} | DHCP {report['dhcp']}"]
        for label, key in (
            ("IPv4", "ipv4"),
            ("IPv6", "ipv6"),
            ("Gateway", "gateway"),
            ("DNS", "dns"),
        ):
            lines.append(f"  {label:<8} {', '.join(report[key])}")
        lines.extend(f"  - {HINTS[code]}" for code in report["checks"])
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def _decode(data: bytes) -> str:
    if len(data) > MAX_BYTES:
        raise ValueError("Input exceeds 1 MiB. Supply a single ipconfig capture.")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    # The supported labels and address literals are all ASCII.
    return data.decode("utf-8-sig", errors="replace")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", type=Path, help="saved capture (default: stdin)")
    parser.add_argument("--json", action="store_true", help="write a JSON array")
    parser.add_argument(
        "--adapter", metavar="N", help="include only adapter N in capture order"
    )
    args = parser.parse_args()
    try:
        if args.file is None:
            data = sys.stdin.buffer.read(MAX_BYTES + 1)
        else:
            with args.file.open("rb") as source:
                data = source.read(MAX_BYTES + 1)
        reports = summarize(_decode(data))
        if args.adapter is not None:
            reports = [row for row in reports if str(row["adapter"]) == args.adapter]
            if not reports:
                raise ValueError(
                    "Choose an adapter number listed in this capture, starting at 1."
                )
    except OSError:
        print("Cannot read input. Check the file or pipe.", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(reports, indent=2) if args.json else as_text(reports))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
