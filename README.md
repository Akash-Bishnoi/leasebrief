# Leasebrief

Turn English Windows `ipconfig /all` output into a short summary for a support ticket. Leasebrief runs offline in a browser or from the command line.

A laptop can have a working Wi-Fi connection and a wired adapter with only a link-local address. Leasebrief keeps the adapters separate, suggests what to check and leaves out machine names, adapter names, domains, hardware addresses and IP addresses.

## Try it in a browser

1. Download [leasebrief-offline.html](https://github.com/Akash-Bishnoi/leasebrief/releases/latest/download/leasebrief-offline.html) from the [latest release](https://github.com/Akash-Bishnoi/leasebrief/releases/latest). Open the saved file in a current desktop browser with JavaScript enabled. It needs no installation or internet connection.
2. Choose **Preview an example** to try a fictional capture. Choose **Use my own capture** to clear the example.
3. Run `ipconfig /all` in PowerShell. Paste the output, then select **Create summary**. You can also open a local text file to process it directly.
4. For a ticket about one connection, select its adapter number from the menu next to **Save**. Check the **Text** or **JSON** view before copying or saving the report.

Processing clears the input field, including on error. It leaves the original file and clipboard alone.

![Fictional example with a link-local address on adapter 1, a gateway and DNS on adapter 2 and a disconnected adapter 3](docs/example.png)

## Use the command line

The CLI uses Python 3.10 or newer and only the standard library. This option also works where browser policies restrict local HTML files.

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

To install the command in a Python environment, run `python -m pip install .` in the project folder. You can also download the wheel from [GitHub Releases](https://github.com/Akash-Bishnoi/leasebrief/releases/latest) and install it locally with `py -m pip install .\leasebrief-0.3.0-py3-none-any.whl`.

Once installed, you can call `leasebrief` from other directories. Add `--json` for scripts, or give a local file instead of a pipe.

```powershell
ipconfig /all | leasebrief --json
leasebrief .\capture.txt
```

### Include one adapter

For a Wi-Fi ticket, you may want to omit the details of other connections. If Wi-Fi is the second adapter in the capture, use `--adapter 2`. The report keeps the number 2. JSON still returns an array. A number outside the capture gives an error and no report.

```powershell
ipconfig /all | leasebrief --adapter 2
leasebrief --json --adapter 2 .\capture.txt
```

## Read the results

Adapter numbers follow the order of the capture. Check the original privately to identify an adapter. Numbers can change between captures.

| Observation | What to check |
| --- | --- |
| DHCP enabled and only link-local IPv4 | If IPv4 is needed, check the DHCP lease. An IPv6 connection might still work. |
| Duplicate address | Check for another device using the same address before changing settings. |
| Tentative address | Windows is checking for a conflict. Wait briefly and capture the output again. |
| Invalid address | Check whether the adapter has a valid address of that family. |
| Deprecated address | Existing connections can continue. Look for a preferred address for new connections. |
| Empty gateway with a non-link-local address | Check whether this adapter needs a default route. Local-only networks and VPNs may work without one. |
| Media disconnected | Check the cable or Wi-Fi connection if the adapter should be active. |

For each IPv4 or IPv6 address, a [Windows address state](https://learn.microsoft.com/powershell/module/nettcpip/get-netipaddress#-addressstate) such as `(Tentative)` takes priority over its range. Preferred addresses and addresses without a state keep their range category. If several addresses are listed, you can see both a state and a range on one adapter.

`unlisted` means no matching field was found. `empty` means a field was present but blank. `unparsed` means a value could not be classified. A gateway or DNS family such as IPv6 only indicates that the capture listed an address of that family. Connectivity, DNS resolution and lease expiry require separate checks.

## Use in Python

```python
from pathlib import Path
from leasebrief import summarize

reports = summarize(Path("examples/office.txt").read_text(encoding="utf-8"))
for report in reports:
    print(report["adapter"], report["checks"])
```

The JSON output has the same structure. `checks` can contain `check_link`, `duplicate`, `invalid`, `tentative`, `deprecated`, `check_lease` or `check_gateway`. An empty list means no rule fired. The CLI exits with 0 for a parsed capture, even if there are suggested checks. Input errors exit with 2.

## Privacy and limits

- The parser recognizes English [ipconfig](https://learn.microsoft.com/windows-server/administration/windows-commands/ipconfig) headings and fields. Keep line breaks and relative indentation. The CLI and browser accept up to 1 MiB per capture. Use UTF-8, or UTF-16 with a byte order mark.
- The report is built from fixed categories and adapter numbers. It still reveals network characteristics such as adapter count, address families and DHCP use. Review it before sharing.
- Leasebrief does not collect telemetry, contact a server, change network settings or save the capture. Browser extensions, clipboard history and the original file are outside its control. Use the CLI with a pipe to keep raw input out of your clipboard. Avoid posting raw captures, including in bug reports.
- Run the tests with `python -m unittest discover -s tests -v`. See [contributing](CONTRIBUTING.md) to build the offline file, compare the parsers or report a missed case.

## License

[MIT](LICENSE) · AI-assisted.
