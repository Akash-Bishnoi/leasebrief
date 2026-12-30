"""Compare the portable parser with Python on example data. Requires Node.js 20+."""

import json
import random
import subprocess
from ipaddress import IPv4Address, IPv6Address

from leasebrief import as_text, summarize
from tools.build_offline import ROOT, parser_script

HARNESS = r"""
const examples = JSON.parse(require("node:fs").readFileSync(0, "utf8"));
const results = examples.map(text => {
  try {
    const items = summarize(text);
    return { items, text: asText(items) };
  } catch (err) {
    if (err.message === "unsupported") return null;
    throw err;
  }
});
process.stdout.write(JSON.stringify(results));
"""


def capture(*lines: str) -> str:
    return "Ethernet adapter Example:\r\n" + "".join(f"   {line}\r\n" for line in lines)


def samples():
    """Use fictional inputs only. No local interface data is read."""
    demo = (ROOT / "examples/office.txt").read_text(encoding="utf-8")
    yield demo
    yield "\r\n".join("\t" + row for row in demo.splitlines())
    yield "   PPP adapter Example:\n      DHCP Enabled....: No\n      IPv4 Address....: 192.0.2.1"
    yield "   Ethernet adapter Office:\n      DHCP Enabled: Yes\n   Other section:\n      DNS Servers: ::1"
    yield ""
    yield "Not a Windows capture"
    yield capture("Description: an adapter named example:")
    yield capture("Description: Ethernet adapter example:", "IPv4 Address: 192.0.2.1")
    yield capture(
        "Default Gateway:", "           fe80::1%15", "DNS Servers: ::1", "     192.0.2.53"
    )
    yield capture("DHCP Enabled: Yes", "IPv4 Address: 169.254.1.1", "IPv4 Address: 192.0.2.4")
    yield capture("IPv4 Address: 192.0.2.4(Duplicate)", "Media State: Media disconnected")
    for state in ("Tentative", "Deprecated", "Invalid", "Duplicate", "Tentative PRIVATE"):
        yield capture(
            "DHCP Enabled: Yes", f"IPv4 Address: 169.254.3.4({state})", "Default Gateway:"
        )
        yield capture(
            f"IPv6 Address: 2001:db8::2 ({state})",
            f"Link-local IPv6 Address: fe80::1%5({state.upper()})",
            "IPv4 Address: 192.0.2.1(Preferred)",
            "Default Gateway:",
        )
        yield capture(f"IPv4 Address: 192.0.2.1({state})", "Media State: Media disconnected")
        yield capture(f"IPv4 Address: ::1({state})", f"DNS Servers: 192.0.2.53({state})")
    yield capture(
        "DHCP Enabled: constructor", "DNS Servers: hidden.example", "__proto__: unknown"
    )
    yield capture("Media State: Media disconnected") + capture(
        "Temporary IPv6 Address: 2001:db8::4"
    )
    yield capture("IPv4 Address: ::1", "IPv6 Address: 192.0.2.1", "Default Gateway: ?")
    yield capture("IPv4 Address: 192.0.2.1", "Default Gateway:", "DNS Servers:")
    yield capture("DNS Servers: 192.0.2.2", "Next label: 198.51.100.4", "  2001:db8::53")
    yield capture("DNS Servers: 192.0.2.2 (Unencrypted)", "    2001:db8::53 (Unencrypted)")
    yield capture("DNS Servers: 192.0.2.53 (Unencrypted)", "    fe80::53%10 (Unencrypted)")
    yield capture(
        "DNS Servers: 2001:db8::53", "Other field: 192.0.2.1 (Example)", "  192.0.2.53"
    )
    yield capture("DNS Servers: fe80::1%1", "    192.0.2.1", "   0.0.0.0")
    yield capture("DHCP Enabled: Yes", "." * 100_000 + "unknown: unknown")
    yield capture("DHCP Enabled: Yes", "IPv6 Address: " + "%" * 200_000)
    yield "Ethernet adapter ...:\n  DHCP Enabled: Yes\n"
    for addr in (
        "169.254.6.7",
        "192.0.2.3",
        "127.0.0.5",
        "0.0.0.0",
        "192.0.2.08",
        "1.2.3.256",
        "1.2.3",
        "172.16..4",
        ".1.2.3.4",
        "",
        "unparsed",
    ):
        for suffix in ("", "(Preferred)", " (Duplicate)"):
            yield capture(
                "DHCP Enabled: Yes", f"IPv4 Address: {addr}{suffix}", "Default Gateway:"
            )
    for addr in (
        "::",
        "::1",
        "::%4",
        "::ffff:127.0.0.1",
        "::ffff:0:0",
        "::ffff:169.254.5.6",
        "fe80::1%17",
        "febf::6:1%8",
        "2001:db8::2",
        "2001:db8::1%2%3",
        "FE80::1234",
        "fe80::1%",
        "fe80::1%5/64",
        "2001:::1",
        "2001:db8::1/64",
        "gg::1",
    ):
        yield capture(f"IPv6 Address: {addr}", "Default Gateway:")
    rng = random.Random(1024)
    for _ in range(100):
        v4 = IPv4Address(rng.getrandbits(32))
        v6 = IPv6Address(rng.getrandbits(128))
        yield capture(
            f"IPv4 Address: {v4}", f"IPv6 Address: {v6.exploded}", "Default Gateway:"
        )
        yield capture(f"DNS Servers: {v6}", f"    {v4}", f"Default Gateway: {v6}")


def check(cases: list[str]) -> None:
    """Fail on any difference in validity, JSON fields or rendered ticket text."""
    output = subprocess.run(
        ["node", "-e", parser_script() + HARNESS],
        input=json.dumps(cases),
        text=True,
        check=True,
        capture_output=True,
        timeout=20,
    )
    parsed = json.loads(output.stdout)
    for index, (source, actual) in enumerate(zip(cases, parsed, strict=True)):
        try:
            items = summarize(source)
            expected = {"items": items, "text": as_text(items)}
        except ValueError:
            expected = None
        if actual != expected:
            raise AssertionError(
                f"Case {index} differs\nPython: {expected!r}\nBrowser: {actual!r}"
            )
    print(f"Matched Python and JavaScript on {len(cases)} cases.")


if __name__ == "__main__":
    check(list(samples()))
