import json
import subprocess
import sys
import unittest
from pathlib import Path

from leasebrief import MAX_BYTES, as_text, summarize

ROOT = Path(__file__).resolve().parents[1]
DEMO = (ROOT / "examples" / "office.txt").read_text(encoding="utf-8")


def record(*lines):
    return "Ethernet adapter Office:\r\n" + "".join(f"    {line}\r\n" for line in lines)


def cli(*args, data=b""):
    return subprocess.run(
        [sys.executable, "-m", "leasebrief", *args],
        cwd=ROOT,
        input=data,
        capture_output=True,
        check=False,
        timeout=10,
    )


class SummaryTests(unittest.TestCase):
    def test_indented_ticket_with_two_adapters_and_a_prompt(self):
        capture = (
            "PS> ipconfig /all\r\n"
            "   PPP adapter Example:\r\n"
            "      DHCP Enabled....................: No\r\n"
            "      IPv4 Address....................: 192.0.2.5(Preferred)\r\n"
            "      Default Gateway.................:\r\n"
            "\r\n"
            "   Ethernet adapter Spare:\r\n"
            "      Media State . . . . . . . . . . : Media disconnected\r\n"
        )
        vpn, spare = summarize(capture)
        self.assertEqual(vpn["dhcp"], "disabled")
        self.assertEqual(vpn["ipv4"], ["non-link-local"])
        self.assertEqual(vpn["gateway"], ["empty"])
        self.assertEqual(spare["checks"], ["check_link"])

    def test_unknown_section_ends_indented_adapter(self):
        pasted = (
            "  Ethernet adapter Office:\n"
            "     DHCP Enabled: Yes\n"
            "  Unrelated section:\n"
            "     DNS Servers: 192.0.2.1\n"
        )
        self.assertEqual(summarize(pasted)[0]["dns"], ["unlisted"])

    def test_field_value_containing_adapter_does_not_start_an_adapter(self):
        report = summarize(
            record("Description: virtual adapter private:", "DHCP Enabled: Yes")
        )
        self.assertEqual(len(report), 1)
        self.assertEqual(report[0]["dhcp"], "enabled")

    def test_indented_demo_preserves_categories(self):
        indented = "\n".join("\t" + line for line in DEMO.splitlines())
        self.assertEqual(summarize(indented), summarize(DEMO))

    def test_separate_adapters_and_wrapped_lists(self):
        a, b, c = summarize(DEMO)
        self.assertEqual([a["adapter"], b["adapter"], c["adapter"]], [1, 2, 3])
        self.assertEqual(a["checks"], ["check_lease"])
        self.assertEqual(a["dns"], ["unlisted"])
        self.assertEqual(b["gateway"], ["IPv4", "IPv6"])
        self.assertEqual(b["dns"], ["IPv4", "IPv6"])
        self.assertEqual(b["ipv6"], ["link-local"])
        self.assertEqual(b["checks"], [])
        self.assertEqual(c["checks"], ["check_link"])
        self.assertEqual(c["ipv4"], ["unlisted"])

    def test_mixed_ipv4_does_not_suggest_lease_failure(self):
        text = record(
            "DHCP Enabled: Yes", "IPv4 Address: 169.254.1.1", "IPv4 Address: 192.0.2.1"
        )
        obj = summarize(text)[0]
        self.assertEqual(obj["ipv4"], ["link-local", "non-link-local"])
        self.assertEqual(obj["checks"], [])

    def test_static_link_local_is_not_dhcp(self):
        sample = record("DHCP Enabled: No", "IPv4 Address: 169.254.3.3")
        self.assertEqual(summarize(sample)[0]["checks"], [])

    def test_unavailable_media_suppresses_address_checks(self):
        sample = record(
            "Media State: Media disconnected", "IPv4 Address: 192.0.2.1(Duplicate)"
        )
        self.assertEqual(summarize(sample)[0]["checks"], ["check_link"])

    def test_missing_gateway_differs_from_explicitly_empty(self):
        row = "IPv4 Address: 192.0.2.5(Preferred)"
        self.assertEqual(summarize(record(row))[0]["checks"], [])
        self.assertEqual(
            summarize(record(row, "Default Gateway:"))[0]["checks"], ["check_gateway"]
        )

    def test_ipv6_only_adapter(self):
        obj = summarize(
            record(
                "Temporary IPv6 Address: 2001:db8::1(Preferred)",
                "Default Gateway:",
                "           fe80::1%14",
            )
        )[0]
        self.assertEqual(obj["gateway"], ["IPv6"])
        self.assertEqual(obj["ipv6"], ["non-link-local"])
        self.assertEqual(obj["ipv4"], ["unlisted"])
        self.assertEqual(obj["checks"], [])

    def test_duplicate(self):
        obj = summarize(record("IPv4 Address: 192.0.2.10 (Duplicate)"))[0]
        self.assertEqual(obj["checks"], ["duplicate"])

    def test_windows_address_state_takes_priority_over_range(self):
        for label, address in (
            ("IPv4 Address", "192.0.2.10"),
            ("Autoconfiguration IPv4 Address", "169.254.3.4"),
            ("Temporary IPv6 Address", "2001:db8::10"),
            ("Link-local IPv6 Address", "fe80::10%4"),
        ):
            for state in ("Tentative", "Deprecated", "Invalid", "Duplicate"):
                with self.subTest(label=label, state=state):
                    capture = record(
                        "DHCP Enabled: Yes",
                        f"{label}: {address}({state})",
                        "Default Gateway:",
                    )
                    obj = summarize(capture)[0]
                    family = "ipv6" if ":" in address else "ipv4"
                    self.assertEqual(obj[family], [state.lower()])
                    self.assertEqual(obj["checks"], [state.lower()])
                    self.assertNotIn(address, as_text([obj]))

    def test_mixed_address_states_keep_the_preferred_address_and_deduplicate_hints(self):
        obj = summarize(
            record(
                "IPv4 Address: 192.0.2.2 (Preferred)",
                "IPv4 Address: 192.0.2.3 (Tentative)",
                "IPv6 Address: 2001:db8::1 (TENTATIVE)",
                "Default Gateway:",
            )
        )[0]
        self.assertEqual(obj["ipv4"], ["non-link-local", "tentative"])
        self.assertEqual(obj["ipv6"], ["tentative"])
        self.assertEqual(obj["checks"], ["tentative", "check_gateway"])

    def test_states_require_a_valid_interface_address_and_known_label(self):
        obj = summarize(
            record(
                "IPv4 Address: ::1(Invalid)",
                "IPv6 Address: 2001:db8::2(Tentative PRIVATE)",
                "Default Gateway: 192.0.2.1(Deprecated)",
                "DNS Servers: 192.0.2.53(Tentative)",
            )
        )[0]
        self.assertEqual(obj["ipv4"], ["unparsed"])
        self.assertEqual(obj["ipv6"], ["non-link-local"])
        self.assertEqual(obj["gateway"], ["IPv4"])
        self.assertEqual(obj["dns"], ["IPv4"])
        self.assertEqual(obj["checks"], [])
        self.assertNotIn("PRIVATE", json.dumps(obj))

    def test_invalid_values_and_mismatched_families(self):
        obj = summarize(
            record(
                "IPv4 Address: 2001:db8::3",
                "DNS Servers: secret.example",
                "DHCP Enabled: ???",
            )
        )[0]
        self.assertEqual(obj["ipv4"], ["unparsed"])
        self.assertEqual(obj["dns"], ["unparsed"])
        self.assertEqual(obj["dhcp"], "unknown")

    def test_continuations_end_on_new_label(self):
        obj = summarize(
            record("DNS Servers: 192.0.2.1", "Unknown field: hidden", "  2001:db8::2")
        )[0]
        self.assertEqual(obj["dns"], ["IPv4"])

    def test_dns_continuation_with_status_annotations(self):
        obj = summarize(
            record(
                "DNS Servers: 192.0.2.53 (Unencrypted)",
                "             fe80::53%10 (Unencrypted)",
            )
        )[0]
        self.assertEqual(obj["dns"], ["IPv4", "IPv6"])
        self.assertNotIn("Unencrypted", as_text([obj]))

    def test_annotation_on_another_field_ends_the_dns_list(self):
        obj = summarize(
            record(
                "DNS Servers: 2001:db8::53",
                "Other field: 192.0.2.1 (Example)",
                "             192.0.2.53 (Example)",
            )
        )[0]
        self.assertEqual(obj["dns"], ["IPv6"])

    def test_loopback_and_unspecified(self):
        obj = summarize(record("IPv4 Address: 0.0.0.0", "IPv6 Address: ::1"))[0]
        self.assertEqual(obj["ipv4"], ["unspecified"])
        self.assertEqual(obj["ipv6"], ["loopback"])

    def test_unsupported_input(self):
        for text in ("", "IPv4 Address: 192.0.2.4", record("Physical Address: 00-00")):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "English"):
                summarize(text)

    def test_identifiers_do_not_change_reports(self):
        other = DEMO
        for original, replacement in (
            ("EXAMPLE-PC", "PC-PRIVATE"),
            ("office.example", "private.example"),
            ("Work", "Customer X"),
            ("02-00-00-00-00-01", "02-00-00-00-00-02"),
            ("192.0.2.45", "198.51.100.44"),
            ("2001:db8::53", "2001:db8:3::53"),
            ("fe80::1%6", "fe80::2%8"),
        ):
            other = other.replace(original, replacement)
        self.assertEqual(summarize(DEMO), summarize(other))
        self.assertEqual(as_text(summarize(DEMO)), as_text(summarize(other)))


class CommandTests(unittest.TestCase):
    def test_select_one_adapter_preserves_its_capture_number(self):
        selected = summarize(DEMO)[1:2]
        result = cli("--adapter", "2", "examples/office.txt")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.decode().splitlines(), as_text(selected).splitlines())
        result = cli("--json", "--adapter", "2", data=DEMO.encode("utf-16"))
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout), selected)

    def test_invalid_adapter_never_falls_back_to_the_full_report(self):
        for number in ("0", "-1", "4", "1.5", "PRIVATE", "9" * 5000):
            with self.subTest(number=number[:10]):
                result = cli("--adapter", number, data=DEMO.encode())
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertNotIn(b"PRIVATE", result.stderr)
                self.assertNotIn(b"Traceback", result.stderr)
                self.assertIn(b"adapter", result.stderr.lower())

    def test_pipe_encodings(self):
        for enc in ("utf-8", "utf-8-sig", "utf-16"):
            with self.subTest(enc=enc):
                result = cli("--json", data=DEMO.encode(enc))
                self.assertEqual(result.returncode, 0)
                self.assertEqual(json.loads(result.stdout), summarize(DEMO))
                self.assertEqual(result.stderr, b"")

    def test_saved_file(self):
        result = cli("examples/office.txt")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(
            result.stdout.decode().splitlines(), as_text(summarize(DEMO)).splitlines()
        )

    def test_private_data_absent_even_on_errors(self):
        malicious = record(
            "DHCP Enabled: SECRET",
            "IPv4 Address: SECRET",
            "DNS Servers: SECRET",
            "Physical Address: SECRET",
            "Default Gateway: SECRET",
        )
        for args, data, status in [
            ([], malicious.encode(), 0),
            (["--json"], malicious.encode(), 0),
            ([], b"SECRET", 2),
            (["nonexistent-SECRET.txt"], b"", 2),
            ([], b"SECRET" + b"x" * MAX_BYTES, 2),
        ]:
            with self.subTest(args=args, size=len(data)):
                result = cli(*args, data=data)
                self.assertEqual(result.returncode, status)
                self.assertNotIn(b"SECRET", result.stdout + result.stderr)
                if status:
                    self.assertEqual(result.stdout, b"")
                    self.assertTrue(result.stderr)


if __name__ == "__main__":
    unittest.main()
