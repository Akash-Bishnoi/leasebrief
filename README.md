# Leasebrief

Turn English Windows `ipconfig /all` output into a short summary for a support ticket. Leasebrief runs offline with Python 3.10 or newer and has no runtime dependencies.

A laptop can have a working Wi-Fi connection and a wired adapter with only a link-local address. Leasebrief keeps the adapters separate, flags what to check and leaves out the machine name, adapter names, domains, hardware addresses and IP addresses.

## Try it

Download the source ZIP from [GitHub Releases](https://github.com/Akash-Bishnoi/leasebrief/releases) and extract it, or clone the repository. From the project folder, run the included fictional example on any platform.

```console
python -m leasebrief examples/office.txt
```

The first adapter produces this summary.

```text
Adapter 1 | DHCP enabled
  IPv4     link-local
  IPv6     unlisted
  Gateway  empty
  DNS      unlisted
  - Only link-local IPv4 is listed with DHCP enabled. Check the lease if you need IPv4.
```

On Windows, open PowerShell in the project folder. Pipe the capture directly to avoid saving a file with identifiers.

```powershell
ipconfig /all | py -m leasebrief
```

To install the command in a Python environment, run `python -m pip install .` in the project folder. You can then call `leasebrief` from other directories. Add `--json` for scripts, or give a local file instead of a pipe.

```powershell
ipconfig /all | leasebrief --json
leasebrief .\capture.txt
```

## Read the results

Adapter numbers follow the order of the capture. Check the original privately to identify an adapter. Numbers can change between captures.

| Observation | What to check |
| --- | --- |
| DHCP enabled and only link-local IPv4 | If IPv4 is needed, check the DHCP lease. An IPv6 connection might still work. |
| Duplicate address | Check for another device using the same address before changing settings. |
| Empty gateway with a non-link-local address | Check whether this adapter needs a default route. Local-only networks and VPNs may work without one. |
| Media disconnected | Check the cable or Wi-Fi connection if the adapter should be active. |

`unlisted` means no matching field was found. `empty` means a field was present but blank. `unparsed` means a value could not be classified. A gateway or DNS family such as IPv6 only indicates that the capture listed an address of that family. Connectivity, DNS resolution and lease expiry require separate checks.

## Use in Python

```python
from pathlib import Path
from leasebrief import summarize

reports = summarize(Path("examples/office.txt").read_text(encoding="utf-8"))
for report in reports:
    print(report["adapter"], report["checks"])
```

The JSON output has the same structure. `checks` can contain `check_link`, `duplicate`, `check_lease` or `check_gateway`. An empty list means no rule fired. The CLI exits with 0 for a parsed capture, even if there are suggested checks. Input errors exit with 2.

## Privacy and limits

- The parser recognizes English [ipconfig](https://learn.microsoft.com/windows-server/administration/windows-commands/ipconfig) headings and fields. Preserve indentation and line breaks. The CLI accepts up to 1 MiB of input, including UTF-8 and UTF-16 with a byte order mark.
- The report is built from fixed categories and adapter numbers. It still reveals network characteristics such as adapter count, address families and DHCP use. Review it before sharing.
- Leasebrief does not collect telemetry, contact a server, change network settings or save the capture. Avoid posting raw captures, including in bug reports.
- Run the tests with `python -m unittest discover -s tests -v`. See [contributing](CONTRIBUTING.md) for how to report a missed case.

## License

[MIT](LICENSE). The initial implementation, tests and documentation were prepared with OpenAI Codex.
