# github-config-security-workflow

[English version](README.md)

Ein wiederverwendbarer GitHub-Actions-Workflow, der ein Identitäts-Gate und vier
Security-Scanner ausführt und jeden davon zum blockierenden Check macht:

| Check | Bricht ab bei | Ausnahmen |
|---|---|---|
| Identität | privaten Namen (aus einem Secret-Muster) oder öffentlichen/privaten IPv4-Adressen in einer versionierten Datei | nur IPv4: `.identityignore` |
| [gitleaks](https://github.com/gitleaks/gitleaks) | jedem Fund in der gesamten Git-History | `.gitleaks.toml`, `.gitleaksignore` |
| [TruffleHog](https://github.com/trufflesecurity/trufflehog) | Schlüsseln, die live als noch gültig geprüft wurden | keine: Schlüssel rotieren |
| [Trivy](https://github.com/aquasecurity/trivy) | HIGH/CRITICAL mit verfügbarem Fix (Abhängigkeiten, Fehlkonfiguration, optional Image) | `.trivyignore.yaml` mit `statement` und `expired_at` |
| [Semgrep](https://github.com/semgrep/semgrep) | **neuen** Funden gegenüber dem Vorgänger-Commit bzw. der PR-Basis | `# nosemgrep: <regel-id>` mit Begründung |

## Voraussetzungen

- GitHub Actions auf `ubuntu-latest`
- eine `validate.yml` mit sammelndem Gate-Job (empfohlen)
- ein Secret `IDENTITY_PATTERN` (Repo oder Organisation) für das Identitäts-Gate

## Verwendung

Im Workflow des aufrufenden Repos einen Job ergänzen und in die `needs` des Gates eintragen:

```yaml
jobs:
  security:
    uses: studio-prisma/github-config-security-workflow/.github/workflows/security.yml@<commit-sha> # vX.Y.Z
    with:
      semgrep-rules: "p/php p/security-audit"   # Python: "p/python p/security-audit"
      dockerfile: Dockerfile                    # weglassen = kein Image-Scan
    secrets:
      identity-pattern: ${{ secrets.IDENTITY_PATTERN }}
```

Immer auf den **Commit** eines Release-Tags pinnen, nie auf einen Branch.
Dependabot (Ökosystem `github-actions`) schlägt Updates vor.

### Eingaben

| Eingabe | Standard | Bedeutung |
|---|---|---|
| `semgrep-rules` | `p/security-audit` | Semgrep-Regelpakete, die immer laufen, durch Leerzeichen getrennt |
| `semgrep-language-packs` | `true` | ergänzt die Pakete der gefundenen Sprachen: PHP (`p/php`, `p/phpcs-security-audit`), Python, JavaScript, TypeScript, Dockerfile, Workflows (`p/github-actions`) |
| `semgrep-own-rules` | `true` | ergänzt die Regeln aus `rules/` dieses Repositories: Shell-Aufruf mit Variable, `unserialize()` auf Request-Eingaben, Request-Eingaben in `db_query()` von osTicket ohne `db_input()`, Geheimnis im Log, Request-Eingaben im LLM-Prompt |
| `semgrep-exclude-rules` | leer | Semgrep-Regel-IDs, die in diesem Repository nicht laufen, durch Leerzeichen getrennt, vollständige IDs wie Semgrep sie ausgibt. Für Regeln, die dort nur Fehlalarme liefern |
| `semgrep-full-scan-blocks` | `false` | Ein Vollscan ohne Vergleichsstand (Zeitplan, manueller Lauf, erster Push eines Zweigs) schlägt bei jedem Fund fehl. Einschalten, sobald das Repository keine offenen Funde mehr hat; akzeptierte Stellen mit `nosemgrep` und Grund markieren. |
| `semgrep-timeout` | `30` | Sekunden, die eine Regel für eine Datei brauchen darf. Zeitlimits stehen in der Job-Zusammenfassung; ein blockierender Vollscan schlägt bei einem Zeitlimit fehl. |
| `sarif-upload` | `false` | lädt die Ergebnisse eines Vollscans nach GitHub Code Scanning. Der aufrufende Job braucht `permissions: security-events: write`; Code Scanning muss verfügbar sein (öffentliche Repositories). Unabhängig davon liegt jeder Vollscan 30 Tage als Artefakt `semgrep-sarif` am Lauf |
| `identity-check` | `true` | Identitäts-Gate ausführen. `false` nur in privaten Repositories, in denen private Namen erlaubt sind |
| `dockerfile` | leer | Dockerfile, das gebaut und gescannt wird; leer = kein Image-Scan |
| `docker-context` | `.` | Build-Kontext für den Image-Scan |

| Secret | Bedeutung |
|---|---|
| `identity-pattern` | erweiterter Regex der Namen, die nie vorkommen dürfen (ohne Groß-/Kleinschreibung). Fehlt es, scheitert der Identitäts-Job, außer bei Pull Requests aus Forks, die keine Secrets bekommen |

## Identitäts-Gate

Das Muster liegt in einem Secret, damit die Namensliste nicht selbst veröffentlicht
wird. Bei einem Treffer gibt der Job nur `Datei:Zeile` aus, nie den gefundenen
Text, denn auch das Log eines öffentlichen Repos ist öffentlich.

IPv4-Adressen sind nur aus den Dokumentations-Bereichen (RFC 5737: `192.0.2.x`,
`198.51.100.x`, `203.0.113.x`), Loopback, `0.0.0.0` und Netzmasken erlaubt.
Private Bereiche zählen als Fund, sie verraten interne Netze. Dateien mit
vierstelligen Versionsnummern oder Beispiel-Fixtures können in `.identityignore`
stehen (ein Glob je Zeile); das nimmt sie nur von der IPv4-Prüfung aus. Die
Namensprüfung kennt keine Ausnahmen.

## Verhalten ohne Vergleichsstand

Zeitgesteuerte Läufe, manuelle Starts und der erste Push eines Branches haben
keinen Vergleichsstand. Semgrep scannt dann alles und berichtet nur; die
anderen Checks blockieren wie gewohnt. Bestehende Semgrep-Funde blockieren damit
nie eine Änderung, neue immer.

## Workflow-Lint

Eine Composite-Action für den Lint-Job, ebenfalls auf den Commit eines
Release-Tags gepinnt:

```yaml
      - name: actionlint
        uses: studio-prisma/github-config-security-workflow/.github/actions/actionlint@<commit-sha> # vX.Y.Z
```

Sie lädt actionlint aus dem offiziellen Release und prüft die Prüfsumme.

## Weitere Prüfungen

Drei weitere Composite-Actions für den Lint-Job. Jede kennt `enforce` (Standard `"false"`:
Funde erscheinen als Warnung, der Schritt bleibt grün). `enforce: "true"` setzen, sobald das
Repository sauber ist.

| Action | Meldet | Ausnahmen |
|---|---|---|
| `zizmor` | Workflow- und Action-Probleme aus [zizmor](https://github.com/zizmorcore/zizmor): Template-Injection, zu weite Rechte, gespeicherte Zugangsdaten. Läuft offline, `min-severity` steht auf `medium` | `.github/zizmor.yml` |
| `invisible-chars` | Bidi-Steuerzeichen, Zeichen ohne Breite und Unicode-Tag-Zeichen in versionierten Textdateien. Damit lassen sich Anweisungen vor dem Reviewer verstecken, die ein KI-Agent trotzdem liest | `.invisibleignore`, ein Muster je Zeile |
| `new-deps` | Abhängigkeiten, die eine Änderung erstmals einführt (`package.json`, `composer.json`, `requirements*.txt`, `pyproject.toml`) und die es in der Registry nicht gibt oder die vor weniger als `min-age-days` (14) Tagen erstmals erschienen sind | keine: warten oder ein anderes Paket wählen |

`new-deps` braucht den Basis-Commit, also Checkout mit `fetch-depth: 0`. Die Action fragt
registry.npmjs.org, repo.packagist.org und pypi.org; ist eine Registry nicht erreichbar, gibt es
eine Warnung, nie einen Fehlschlag. Aufruf-Beispiele stehen in der englischen README.

### Weniger abgerechnete Minuten

`already-tested` beantwortet beim Push auf den Haupt-Branch eine Frage: Hat ein grüner PR-Lauf
genau diesen Git-Tree in den letzten 24 Stunden schon geprüft? Dann ist die Ausgabe `same`
gleich `true`, und die anderen Jobs können entfallen. Im Zweifel und bei jedem Fehler ist sie
`false`, dann läuft alles. Nötig sind `actions: read` und ein Job namens `Gate`, der scheitert,
sobald ein anderer Job nicht erfolgreich war. Ein Beispiel steht oben in der `action.yml`.

Zusammen mit `if: ${{ github.event.pull_request.draft != true }}` an jedem Job und
`ready_for_review` in den `pull_request`-Typen kostet ein Entwurf nichts, und jede Änderung
wird einmal geprüft, vor dem Merge. Das Gate braucht in Entwürfen einen anderen Namen, wie in
der `validate.yml` hier. Sonst kann ein übersprungener Pflicht-Check als bestanden zählen.

## Lieferkette

- Scanner-Versionen sind fest und bei Übernahme mindestens zwei Wochen alt
- Binaries werden gegen die Prüfsummen-Datei ihres Releases geprüft
- keine Actions von Dritten, nur `actions/checkout` und `actions/setup-python`, beide per Commit-ID gepinnt
- Semgrep und alle Abhängigkeiten werden mit `pip --require-hashes` installiert; die Liste steht in
  `security.yml` und wird mit `tools/semgrep_lock.py` neu erzeugt
- Checkouts behalten das Token nicht (`persist-credentials: false`)
- der Workflow fordert `contents: read` an; das einzige Secret, das er annimmt, ist
  das Identitäts-Muster, genutzt in einem Schritt

Bekannte Grenzen: Die Prüfsummen-Datei stammt aus demselben Release wie das
Binary; sie schützt vor beschädigten Downloads, nicht vor einem kompromittierten
Release. Die Semgrep-Regelpakete kommen zur Laufzeit aus der Semgrep-Registry und
sind nicht gepinnt; ein Ausfall der Registry lässt den Semgrep-Job scheitern.

## Lizenz

[MIT](LICENSE)
