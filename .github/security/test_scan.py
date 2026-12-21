"""Regression tests for malformed reports, secret-safe output and image boundaries."""

import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('scan', Path(__file__).with_name('scan.py'))
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)


class GateTests(unittest.TestCase):
    def test_clean_reports(self):
        for tool, report in [('gitleaks', []), ('semgrep', {'results': [], 'errors': []}),
                             ('trivy', {'SchemaVersion': 2, 'Results': []})]:
            self.assertEqual([], scan.findings(tool, report))

    def test_missing_and_malformed_reports_fail(self):
        for tool in ['gitleaks', 'semgrep', 'trivy']:
            for report in [None, '', {'unexpected': 'data'}]:
                with self.subTest(tool=tool, report=report), self.assertRaises((ValueError, TypeError)):
                    scan.findings(tool, report)

    def test_scanner_errors_fail_even_without_findings(self):
        with self.assertRaises(ValueError):
            scan.findings('semgrep', {'results': [], 'errors': [{'message': 'parse error'}]})

    def test_secret_values_never_reach_summary(self):
        row = {'RuleID': 'token', 'File': 'test.env', 'StartLine': 2,
               'Secret': 'sensitive-value', 'Match': 'sensitive-value'}
        self.assertEqual([('token', 'test.env', 2)], scan.findings('gitleaks', [row]))
        report = {'SchemaVersion': 2, 'Results': [{'Target': 'test.env',
                  'Secrets': [{'RuleID': 'token', 'Severity': 'HIGH', 'Match': 'sensitive-value'}]}]}
        self.assertEqual([('token', 'test.env', 'HIGH')], scan.findings('trivy', report))

    def test_unfixed_vulnerability_still_blocks(self):
        report = {'SchemaVersion': 2, 'Results': [{'Target': 'composer.lock',
                  'Vulnerabilities': [{'VulnerabilityID': 'CVE-example', 'Severity': 'HIGH',
                                       'FixedVersion': ''}]}]}
        self.assertEqual([('CVE-example', 'composer.lock', 'HIGH')], scan.findings('trivy', report))

    def test_scanner_image_requires_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            pins = Path(tmp) / 'Dockerfile'
            pins.write_text('FROM example:latest AS trivy\n')
            with patch.object(scan, 'PINS', pins), self.assertRaises(ValueError):
                scan.image('trivy')

    def test_mutable_image_ref_rejected_before_docker(self):
        with patch.object(scan.subprocess, 'run') as command:
            with self.assertRaises(ValueError):
                scan.run('image', 'ghcr.io/example/image:latest')
            command.assert_not_called()


if __name__ == '__main__':
    unittest.main()
