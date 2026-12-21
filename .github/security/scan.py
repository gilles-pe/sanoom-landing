"""Run pinned scanners without executing application code or publishing source/results."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path.cwd()
PINS = ROOT / '.github/security/scanners/Dockerfile'


def image(name):
    for line in PINS.read_text().splitlines():
        parts = line.split()
        if len(parts) == 4 and parts[0] == 'FROM' and parts[3] == name:
            if not re.fullmatch(r'[^\s]+@sha256:[0-9a-f]{64}', parts[1]):
                raise ValueError('Scanner must be pinned by digest')
            return parts[1]
    raise ValueError('Missing scanner: ' + name)


def findings(tool, report):
    """Return identifiers only: never print code, matched secrets or scanner messages."""
    if tool == 'gitleaks':
        if not isinstance(report, list):
            raise ValueError('Invalid gitleaks report')
        return [(r['RuleID'], r['File'], r['StartLine']) for r in report]
    if tool == 'semgrep':
        if not isinstance(report, dict) or not isinstance(report.get('results'), list):
            raise ValueError('Invalid semgrep report')
        if report.get('errors'):
            raise ValueError('Semgrep reported analysis errors; inspect locally')
        return [(r['check_id'], r['path'], r['start']['line']) for r in report['results']]
    if not isinstance(report, dict) or report.get('SchemaVersion') != 2:
        raise ValueError('Invalid Trivy report')
    result = []
    for target in report.get('Results') or []:
        for field, key in [('Vulnerabilities', 'VulnerabilityID'),
                           ('Misconfigurations', 'ID'), ('Secrets', 'RuleID')]:
            for entry in target.get(field) or []:
                result.append((entry[key], target['Target'], entry['Severity']))
    return result


def run(tool, target=None):
    with tempfile.TemporaryDirectory(prefix='security-', dir=os.environ.get('RUNNER_TEMP')) as tmp:
        out = Path(tmp)
        cmd = ['docker', 'run', '--rm', '--user', f'{os.getuid()}:{os.getgid()}',
               '-e', 'HOME=/tmp', '-v', f'{ROOT}:/src:ro', '-v', f'{out}:/out', '-w', '/src']
        if tool == 'gitleaks':
            cmd += [image(tool), 'git', '/src', '--log-opts=--all', '--no-banner',
                    '--redact', '--exit-code', '0', '--report-format', 'json',
                    '--report-path', '/out/report.json']
        elif tool == 'semgrep':
            cmd += [image(tool), 'semgrep', 'scan', '--metrics=off', '--disable-version-check',
                    '--strict', '--config', 'p/security-audit', '--config', 'p/github-actions',
                    '--config', 'p/dockerfile', '--exclude', '**/vendor/**',
                    '--exclude', '**/node_modules/**', '--json', '--output', '/out/report.json', '.']
        elif tool in ('trivy', 'image'):
            if tool == 'image':
                if not target or not re.fullmatch(r'ghcr\.io/[a-z0-9_./:-]+@sha256:[0-9a-f]{64}', target):
                    raise ValueError('Image scan requires an immutable GHCR digest')
                cmd += ['-e', 'TRIVY_USERNAME', '-e', 'TRIVY_PASSWORD']
            cmd += [image('trivy'), 'image' if tool == 'image' else 'fs',
                    '--scanners', 'vuln' if tool == 'image' else 'vuln,misconfig,secret',
                    '--severity', 'HIGH,CRITICAL', '--include-dev-deps',
                    '--ignorefile', '', '--config', '', '--exit-code', '0',
                    '--cache-dir', '/tmp/trivy', '--format', 'json', '--output', '/out/report.json']
            if tool != 'image':
                cmd += ['--skip-dirs', '.git', '--skip-dirs', '**/node_modules',
                        '--skip-dirs', '**/vendor']
            cmd += [target if tool == 'image' else '/src']
        else:
            raise ValueError('Unknown scanner')
        # Scanner diagnostics can contain source snippets; keep them ephemeral and private.
        with (out / 'diagnostics.log').open('w') as log:
            status = subprocess.run(cmd, stdout=log, stderr=log, timeout=1800).returncode
        if status != 0:
            raise ValueError(f'{tool} failed with exit code {status}; no successful scan')
        rows = findings(tool, json.loads((out / 'report.json').read_text()))
        print(f'{tool}: {len(rows)} blocking findings; identifiers only')
        for row in rows[:200]:
            print(json.dumps(row, ensure_ascii=True))
        return bool(rows)


if __name__ == '__main__':
    try:
        sys.exit(int(run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(f'Security scan failed ({type(error).__name__}); no successful result.', file=sys.stderr)
        sys.exit(2)
