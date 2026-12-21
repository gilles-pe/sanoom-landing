# Sicherheitsprüfungen in CI

Die Workflow-Datei `security-baseline.yml` prüft PRs und die Integrationsbranches sowie täglich den Standardbranch. Die Prüfungen installieren oder starten die Anwendung nicht.

- Gitleaks: vollständige ausgecheckte Git-Historie, redigierte Ergebnisse.
- Trivy: erkannte Lockfiles einschließlich Entwicklungsabhängigkeiten, Infrastruktur und Secrets. HIGH/CRITICAL blockieren, auch ohne verfügbare Korrektur. Keine neuen Ausnahmen oder Baselines.
- Semgrep OSS: `p/security-audit`, `p/github-actions` und `p/dockerfile`; jeder Fund und Analysefehler blockiert. Regeln werden zur Laufzeit heruntergeladen; der Scanner ist per Digest festgelegt. Metriken sind deaktiviert. Vendor- und node_modules-Verzeichnisse sind für SAST und Trivy ausgenommen; ihre Lockfiles außerhalb dieser Verzeichnisse werden geprüft.
- Ein abschließender Gate-Job schlägt auch bei abgebrochenen oder übersprungenen Prüfungen fehl. Bestehende Anwendungstests bleiben erforderlich.

Quellcode und Rohreports werden nicht an einen Scandienst gesendet oder als Artefakte veröffentlicht. Ausgaben enthalten nur Kennung, Pfad und Position/Schweregrad; keine Quellausschnitte oder Secret-Werte. Die Scanner laden Images, Regeln und Schwachstellendatenbanken herunter. Es werden keine Paketlisten an einen Auditdienst geschickt. Bereits bestehende Audit-Workflows behalten ihr bisheriges Verhalten.

## Grenzen und Aktivierung

Nach Review und Merge die neuen Checks in GitHub als verpflichtend für die Integrationsbranches festlegen; außerdem Änderungen an `.github/` durch unabhängige Reviewer schützen, Umgehungen einschränken und Production-Environments schützen. Diese Repository-Einstellungen werden durch einen Datei-PR nicht aktiviert. Die genaue Check-Bezeichnung dem ersten CI-Lauf entnehmen (Job „Security gate“). PRs aus Forks benötigen eventuell die GitHub-Freigabe. Geplante Workflows starten erst nach Merge in den Standardbranch und können von GitHub bei Inaktivität deaktiviert werden.

Die Scans ersetzen keine Prüfung von Zugriffskontrolle, Geschäftslogik, WordPress-/Host-Patches, extern eingebundenen CDN-Skripten oder externen Ports. Semgrep OSS hat sprach- und regelabhängige Grenzen; insbesondere ist Monkey C nicht abgedeckt. Fehlende Lockfiles bedeuten fehlende oder unvollständige Versionsprüfung; ein grüner Scan bestätigt keine vollständige Abdeckung. Abhängigkeiten aktualisieren und Fehlalarme nur nach konkretem Review behandeln; niemals pauschal Fehler ignorieren.

## Inventar dieser Änderung

Erkannte eigene Lockfiles bzw. Python-Abhängigkeitslisten:

- `package-lock.json`

Manifeste ohne benachbartes erkanntes Lockfile:

- Keine festgestellt.

Lokaler Gate-Test: `python3 -m unittest discover -s .github/security -p "test_*.py" -v`. Scanner mit Docker: `python3 .github/security/scan.py gitleaks` (entsprechend `trivy` oder `semgrep`). Bei Scannerfehlern lokal reproduzieren; Rohdiagnosen können vertrauliche Daten enthalten und werden daher nicht veröffentlicht.
