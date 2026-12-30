# Contributing to Leasebrief

If a summary looks wrong, first check that the capture uses English Windows labels and preserves indentation. To report a parsing problem, include the operating system, browser or Python version, expected category and actual category.

Build a small example from scratch. Use invented adapter names, a domain ending in `.example`, and documentation addresses such as `192.0.2.10` or `2001:db8::10`. Keep any spacing that triggers the problem. **Do not attach real captures or customer tickets.** The file in `examples/` demonstrates the format.

For a code change, add a test reproducing the problem, run the suite from the project root and describe the observable difference in the pull request.

```console
python -m unittest discover -s tests -v
python -m leasebrief --json examples/office.txt
```

Keep user-supplied values out of reports and error messages. If a field adds a new output category, document what it means and how a support technician can check it. Both editions should work offline without runtime dependencies.

## Build the browser edition

From the project root, use Python 3.11 or newer for the build tools. The build reads the version, labels, hints, example and license from this checkout. It embeds the styles and scripts from `web/` and computes the content security policy hashes. It makes no network requests.

```console
python -m tools.build_offline
```

Open `dist/leasebrief-offline.html` locally. Edit the source files, then rebuild. Keep generated HTML out of git.

The Python and JavaScript parsers share the same output format. Add a regression test to `tests/test_leasebrief.py` and a fictional input to `tools/check_offline.py`. With Node.js 20 or newer on the path, run `python -m tools.check_offline` to compare the text and JSON results.

## Test in Chromium

Playwright is optional for local development. In a development environment, run the following commands. The first two download the testing tools.

```console
python -m pip install playwright==1.62.0
python -m playwright install chromium
python -m tools.check_browser -v
```

To use an existing Chrome installation, set `CHROME_BIN` to its executable path and skip the browser download. The tests open a freshly built local file with the browser context offline. On managed systems that block local files, `LEASEBRIEF_IN_MEMORY=1` tests the same HTML in memory. This mode does not verify file navigation.

## Releases

After the Windows and Linux checks pass, maintainers can publish a GitHub release from the reviewed commit. The tag must be `v` followed by the version in `pyproject.toml`. The release workflow tests the code, compares both parsers, builds the offline page and Python packages, checks package metadata and runs the installed command outside the checkout. A separate job attaches the HTML, wheel and source archive to that release. The workflow does not publish to a package registry.
