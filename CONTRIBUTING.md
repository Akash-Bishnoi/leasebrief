# Contributing to Leasebrief

If a summary looks wrong, first check that the capture uses English Windows labels and preserves indentation. To report a parsing problem, include the operating system version, Python version, expected category and actual category.

Build a small example from scratch. Use invented adapter names, a domain ending in `.example`, and documentation addresses such as `192.0.2.10` or `2001:db8::10`. Keep any spacing that triggers the problem. **Do not attach real captures or customer tickets.** The file in `examples/` demonstrates the format.

For a code change, add a test reproducing the problem, run the suite from the project root and describe the observable difference in the pull request.

```console
python -m unittest discover -s tests -v
python -m leasebrief --json examples/office.txt
```

Keep user-supplied values out of reports and error messages. If a field adds a new output category, document what it means and how a support technician can check it. Changes should work offline with the Python standard library.
