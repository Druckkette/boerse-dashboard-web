# Top 3 Aktien des Tages

Research-Shortlist, keine automatische Kaufentscheidung. Die Seite `/stocks` liest
`GET /api/v1/stocks/top-daily`; dieser GET-Endpunkt startet weder Providerabrufe
noch Bewertungsjobs.

## Ranking und Filter

Die bestehende Aktienbewertung bleibt die Qualitätsbasis. Der Daily Opportunity
Score ist standardmäßig `0,65 × overall_score + 0,35 × daily_dynamics_score`.
Die Dynamik hat einen neutralen Mittelpunkt von 50 und sechs Komponenten:

| Komponente | Gewicht | Berechnung |
| --- | ---: | --- |
| Veränderung Gesamtscore | 25 % | `clamp(50 + 8 × Delta)` |
| Veränderung Technik | 15 % | `clamp(50 + 5 × Delta)` |
| Veränderung konfiguriertes RS-Rating | 20 % | `clamp(50 + 6 × Delta)` |
| Relative Performance gegen SPY | 15 % | `clamp(50 + 5 × 1T + 3 × 5T)` |
| Volumenbestätigung | 10 % | 50 plus/minus maximal 60, je nach Volumenratio und positivem/negativem Kurstag |
| Neue bzw. verlorene positive Signale | 15 % | `clamp(50 + 12 × neu − 12 × verloren)` |

`clamp` begrenzt die Komponenten auf 0–100. Fehlende Vergleiche bleiben bei 50.
Bei Gleichstand entscheiden zuerst der höhere Gesamtscore und dann der Ticker
in alphabetischer Reihenfolge.

Ab Historienversion 3 verwenden Rangliste und Begründung dieselben Vergleiche.

- Veränderungen von Gesamt-, Technik- und RS-Wert sowie Signalen setzen zwei
  vergleichbare, abgeschlossene Sitzungen mit gleichem Regelwerk voraus.
  Fehlt ein einzelner Vergleichswert, bleibt sein Beitrag neutral. Ein leerer
  Signalbestand ist von einer fehlenden Liste zu unterscheiden.
- Die relative Performance vergleicht Aktie und SPY am Stichtag mit den Kursen
  vor genau einer bzw. fünf US-Börsensitzungen. Fehlt ein Endpunkt, entfällt nur
  dieser Summand. Feiertage und Wochenenden bestimmt der Börsenkalender.
- Die Kursrichtung für das Volumen stammt aus der Aktie selbst. Bei unverändertem
  Kurs, fehlendem Vortag oder unvollständigem Volumen bleibt die Komponente bei 50.
  Der Volumenfaktor teilt das aktuelle Volumen durch das Mittel der 50 vorherigen
  positiven Tagesvolumina im unmittelbar vorausgehenden 50er-Fenster.
- Die Signalkomponente zählt technische und Trendchecks sowie positive,
  punktrelevante Chartsignale. Reine Anzeigehinweise auf RS und gleitende
  Durchschnitte erzeugen keinen zusätzlichen Bonus.
- Als veraltet oder fehlend markierte Fundamentaldaten, RS-Ratings oder RS-Linien
  schließen die Aktie aus der Tagesauswahl aus. Für ältere Bewertungen ohne
  Aktualitätsdiagnose gelten die vorhandenen Verfügbarkeitsprüfungen. Der
  13F-Stand ist kein Pflichtfilter.

Der Kandidat muss zum erwarteten US-Handelstag einen frisch nach Marktbeginn
bzw. Marktschluss abgerufenen Schlusskurs besitzen. Standardfilter:
Overall Score ≥70, RS ≥80, Fundamental- und Trend-Score je ≥50, Kurs ≥$15,
20-Tage-Dollarvolumen ≥$30 Mio., Fundamentals und RS-Linie vorhanden.
Die Schwellen sowie die 65/35-Gewichtung sind zentral in `app.core_config.Settings`
als `DAILY_*`-Umgebungsvariablen konfigurierbar. Die sechs
Dynamik-Gewichte stehen zentral in `app.services.daily_opportunities`.

## Quellen, Historie und Aktualisierung

Die vorhandenen `stock_assessment_snapshots` liefern Scores, primäres konfiguriertes
RS-Rating (bei aktiver CSV/Fred-Quelle dieses Rating), Signal-Checks, Kurs,
Liquidität und Earnings. Für alle historisierten Werte und SPY liest der Lauf aus
`price_bars` nur die drei benötigten Sitzungen. So ist nach Überschreiten der
Qualitätsschwelle auch der Vortagswert unterhalb der Schwelle prüfbar.
Volumenratio und Chart-Signale werden vom normalen Assessment-Lauf übernommen.
Ein Providerabruf oder ein vollständiger Preis-Load findet nicht statt.

Migration `0019_daily_stock_opportunities` legt eine kompakte Tag/Ticker-Tabelle
an. Gespeichert werden Score-Kennzahlen, RS, aktive Signalnamen, Dynamik,
Opportunity Score, Rang und kurze Erläuterungen. Der Lauf historisiert
Aktien ab 20 Punkten unter dem konfigurierten Qualitätsminimum sowie Werte
aus Watchlist und Depot. Fehlt der unmittelbar vorherige Handelstag, bleiben
Deltas und Vortagsrang `null`. Nach einem Versionswechsel gilt das ebenfalls
bis zur ersten vergleichbaren Vorbewertung.

Die Tabelle wird nach dem regulären vollständigen Aktienbewertungs-Lauf
aktualisiert. Eine erneute Berechnung am selben Tag ersetzt nur diesen Handelstag
transaktional; ältere Tage bleiben erhalten. Die Web-App liest ausschließlich
vorbereitete Zeilen. Wenn die Top-3-Nachbereitung scheitert, bleiben Markt- und
Assessment-Snapshots benutzbar; der Job meldet das Teilergebnis.

## NAS-Deployment und Smoke-Test

Der bestehende Pfad `infra/update-nas.sh` zieht versionierte GHCR-Images, führt
Alembic aus und aktualisiert Backend, Frontend, Worker und Scheduler. PostgreSQL-
und Redis-Volumes sowie `.env.nas` bleiben erhalten. Auf dem NAS ist die
Migration vor einem ersten API-Aufruf erforderlich. Für einen sofortigen Start
ohne vollen Marktdatenlauf kann einmalig im Backend-Container
`python -c 'from app.services.daily_opportunities import refresh_top_daily; print(refresh_top_daily())'`
ausgeführt werden. Ohne ältere Tageshistorie zeigt die UI den fehlenden
Vortagsvergleich ausdrücklich an.

Produktiver Smoke-Test und tatsächliche Aktivierung werden nach Deployment
bestätigt; bis dahin ist diese Dokumentation keine Freigabebestätigung.
