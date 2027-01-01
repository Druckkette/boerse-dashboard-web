# Tooltips und Glossar

Bereitgestellt am 15.11.2026 in privatem Dashboard und Beta. Beide nutzen dasselbe Frontend-Image und denselben Begriffskatalog.

## Bedienung

- Einzelne Fachbegriffe sind gestrichelt unterstrichen. Hover, Tastaturfokus oder Antippen öffnet die Erklärung; Antippen hält sie offen.
- Mehrteilige Kriterien erhalten ein Fragezeichen mit eigener Schaltfläche. Klick oder Enter öffnet die Erklärung. Bei dynamischen Prüfungen werden die verfügbaren Regel- und Messwertdetails ergänzt.
- Escape, erneutes Antippen oder ein Druck außerhalb schließt das Fenster. Die Darstellung liegt oberhalb von Tabellen und Karten und bleibt innerhalb des Bildschirmrands.
- `/glossary` bietet Suche über Begriffe und Erklärungen sowie einen Bereichsfilter. Der Link steht in beiden Navigationsvarianten; mobil im Menü „Mehr“.

## Pflege

Die redaktionelle Quelle ist `docs/dashboard-tooltip-glossar.md`. Nach Textänderungen `python3 frontend/scripts/sync-glossary.py` ausführen. Der Generator aktualisiert `frontend/src/lib/glossary/entries.json` und `aliases.json`. Zusätzliche Oberflächenkürzel und die begrenzte Liste der Begriffe in Fließtexten stehen in `frontend/src/lib/glossary/index.ts`.

`GlossaryLabel` bindet Kennzahlen und Kriterien ein; `GlossaryText` erklärt bekannte Begriffe in Fließtexten. `Explanation` übernimmt die Bedienung und Positionierung. Formularfelder, Navigation und Texte werden nicht nachträglich durch DOM-Manipulation umgeschrieben.

## Prüfung und Bereitstellung

- TypeScript, ESLint und produktiver Next-Build erfolgreich.
- 65 bestehende Komponententests erfolgreich.
- 12 Browserprüfungen: Glossarsuche und Navigation, Hover/Touch, gestrichelte Darstellung, Escape, Außenklick, Bildschirmbegrenzung und Kriterienhilfe; jeweils private/Beta-Ansicht auf Desktop und Handy.
- Zusätzlich 27 Seitenadressen der privaten Vorschau einschließlich Detailseiten geöffnet: keine JavaScript-Fehler und keine verschachtelten Link-/Button-Schaltflächen.
- `tests/e2e/glossary.spec.ts` enthält die wiederholbaren Bedienprüfungen. Browserzugriffe blockieren schreibende API-Aufrufe.
- Das Release ersetzt ausschließlich `frontend` und `frontend-beta`. Der zuvor verwendete Image-Stand und die Compose-Datei wurden für einen Rückfall gesichert. Die Image- und HTTP-Nachweise stehen in `docs/dashboard-glossary-release-20261115.json`.

Die Glossarseite enthält allgemeine Erklärungen, keine persönlichen Depotdaten. Die Beta-Freigabe wurde ausschließlich um diese lesende Seite erweitert.

## Ergänzung: Treiber und Warnungen

Am 15.11.2026 wurden 31 weitere Begriffseinträge ergänzt; das gemeinsame Glossar enthält damit 329 Erklärungen. Dazu gehören vollständige RS-, CMF-, EPS-, Umsatz- und ROE-Kriterien, institutionelle Unterstützung sowie Daten- und Earnings-Warnungen.

Die Treiber-/Warnkarten lösen ihre Hilfetexte anhand des unveränderten Quelltexts auf, bevor Vergleichszeichen ausgeschrieben oder Messwerte abgetrennt werden. Dadurch bleiben etwa „RS-Bewertung >=80“ und „RS-Bewertung mindestens 80“ derselben Erklärung zugeordnet. Meldungen ohne Doppelpunkt erhalten ebenfalls eine Hilfe. Fließtexte innerhalb der Messwertdetails erklären einzelne Fachbegriffe. Die gemeinsamen Textbausteine werden auch in Recherchekarten, Tagesauswahl und historischen Journal-Listen verwendet.

Geprüft: 74 inventarisierte Treiber-/Warntextformen, insgesamt 69 Komponententests, TypeScript, ESLint und produktiver Build. Die 16 Browserprüfungen umfassen zusätzlich konkrete Treiber- und Warnkarten mit unveränderten Zahlen und Quartalsvergleichen. Sie laufen in beiden Varianten auf Desktop- und Handygröße. Der Nachweis dieses Releases steht in `dashboard-glossary-reasons-release-20261115.json`.
