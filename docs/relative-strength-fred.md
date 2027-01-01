# Internes RS-Rating mit Freds Originalberechnung

Stand: 17.11.2026. Aktives Modell: `fred_rs_compatible_v3`, Modell-/Kurskennung 3.

Die eigene Quartalsinterpretation aus Version 2 wurde ersetzt. Die drei mathematischen Originalfunktionen `quarters_perf`, `strength` und `relative_strength` sind unverändert aus Freds Repository übernommen. Differenztests prüfen ihre ASTs und numerischen Ergebnisse gegen die gesicherte Originaldatei. Quelle: [Fred6725/relative-strength, Revision 848d15839cfe6314ea78939331d4a438167f5e84](https://github.com/Fred6725/relative-strength/blob/848d15839cfe6314ea78939331d4a438167f5e84/rs_ranking.py).

## Übernommene Regeln

- Überlappende Fenster aus 63, 126, 189 und 252 Schlusskursen. Sie enthalten entsprechend 62, 125, 188 und 251 Renditeintervalle.
- Gewichte 40/20/20/20 Prozent auf diese Fenster. Bei kürzerer Historie verwendet Fred pro Fenster die gesamte verfügbare Reihe.
- Der Aktien- und der SPY-Score werden separat berechnet. Der veröffentlichte Rohscore lautet `100 * (1 + Aktien-Score) / (1 + SPY-Score)`, anschließend auf zwei Nachkommastellen abgeschnitten.
- Mindesthistorie: 120 Schlusskurse. Freds Filter `Rohscore < 590` wird übernommen.
- Perzentile mit `pandas.qcut(..., 100, labels=False, duplicates="drop")`, einschließlich seiner Behandlung von Gleichständen.
- Freds Nasdaq-Auswahl: ausschließlich aus Großbuchstaben bestehende Symbole, ETF=N, Test Issue=N. Das ist ausdrücklich eine andere Menge als das engere lokale Common-Stock-Universum. Symbole mit zugleich unbekanntem Sektor und unbekannter Branche werden wie bei Fred ausgeschlossen.

Freds rohe Perzentile reichen von 0 bis 99. Die vorhandene Dashboarddarstellung bleibt bei 1–99, ebenso wie beim bisherigen Fred-CSV-Import: 0 wird als 1 angezeigt. Das unveränderte ursprüngliche Perzentil steht zusätzlich unter `fred_raw_percentile`. Die Anpassung betrifft nur die unterste Anzeigestufe, nicht die Rohscores, Rangbildung oder Filterpopulation.

## Gleiche Formel benötigt gleiche Eingangsdaten

Der Worker lädt komplette Kursreihen über Yahoo mit `auto_adjust=True`. Damit werden Splits und Dividenden genau wie bei Fred berücksichtigt. Das Abruffenster umfasst 548 Kalendertage; ausschließlich abgeschlossene US-Handelstage gehen in den Snapshot ein.

Diese Datenbasis liegt getrennt vom gemeinsamen OHLC-Cache unter dem Backend-Cachevolume. Somit können gemischte Split-/Dividendenbasen im Chartcache das RS-Rating nicht mehr verfälschen. Die existierende technische Aktie/SPY-Linie wird weiterhin unabhängig aus ihrem Kurscache erstellt. Zusätzliche manuelle Sonderausschüttungsanpassungen werden auf den bereits vollständig bereinigten Fred-Preisen nicht nochmals angewendet.

Der vorhandene lokale Profilcache enthält den ursprünglich importierten Sektor-/Branchenkatalog. Er wird nicht mehr von Fred heruntergeladen oder periodisch durch seine Datei ersetzt. Fehlende neue Symbole werden direkt über Yahoo ergänzt; fehlgeschlagene Abrufe werden beim nächsten Refresh erneut versucht. Der bestehende Katalog bleibt erhalten, damit diese Entkopplung die bisherige Filterpopulation nicht unkontrolliert ändert. Weder Freds Ratings noch sein GitHub-Profilabruf sind für den weiteren Betrieb erforderlich. Ein neues System ohne Cache baut den Katalog direkt über Yahoo auf; das benötigt einen entsprechend längeren Erstabruf.

Am 17.11.2026 wurde die aktive Quelle `computed` erneut bestätigt. Die Formel bleibt auf ausdrücklichen Wunsch unverändert; auch die Jobtexte benennen nun die eigenständige Berechnung. Weitere Rechercheergebnisse zur Annäherung an IBD stehen in [relative-strength-ibd-recherche-20261117.md](relative-strength-ibd-recherche-20261117.md).

Ein vollständig geladener, abgeschlossener Tagessnapshot kann sechs Stunden wiederverwendet werden. Teilstände werden nicht als gültige Cachedatei veröffentlicht. Der Transport verlangt mindestens 98% der angefragten Kursreihen; die Veröffentlichung mindestens 4.000 errechnete Ratings. Die Datenbank ersetzt die komplette interne Tagespopulation atomar und entfernt dabei auch inzwischen entfallene Mitglieder. Externe CSV-Ratings bleiben getrennt erhalten.

## Prüfung gegen Fred am 16.11.2026

| Messgröße | Ergebnis |
|---|---:|
| Nasdaq-Symbole vor Profilfilter | 6.924 |
| Kursreihen angefragt und vollständig geladen, einschließlich SPY | 6.228 |
| Intern errechnete Ratings | 5.987 |
| Ratings in Freds veröffentlichter Datei | 5.987 |
| Gemeinsame Symbole | 5.987 |
| Identische angezeigte Ratings, jeweils mit bisheriger 1–99-Normalisierung | **5.987 / 100%** |
| Durchschnittliche/maximale Ratingabweichung | **0 / 0** |
| Identische Rohscores auf zwei Nachkommastellen | 5.986 |

Bei GMEX unterscheidet sich der unabhängig abgerufene Rohscore um 0,15 (1,51 gegenüber 1,36); das Rating ist in beiden Fällen 1. Es wird deshalb keine bitweise Gleichheit aller Eingangsdaten oder Rohscores behauptet. Die Rechenfunktionen selbst sind identisch.

Beispiele des neuen produktiven Ratings: BURU 1, OPTT 2, SMX 1, APH 73, SUPN 69, BE 65, PLTR 66 und SNDK 87. Alle stimmen für den Prüfzeitpunkt mit Freds Anzeigewerten überein.

Vergleichsquelle: [Freds CSV, Commit af528c134fb91a71e7739530d538a4c5647dc61f](https://github.com/Fred6725/rs-log/blob/af528c134fb91a71e7739530d538a4c5647dc61f/output/rs_stocks.csv), veröffentlicht am 17.11.2026 um 09:39:26 UTC für den abgeschlossenen Handelstag 16.11.2026. Es wurden neue Yahoo-Kurse geladen und eigenständig berechnet; die CSV-Ratings wurden nicht als interne Berechnung ausgegeben.

## Integration und Validierung

Die Quelle bleibt `computed`. Rankings, Einzelaktien, Batch-Abfragen, Freshness und die Abhängigkeitsrevisionen der Aktienbewertungen berücksichtigen Version 3. Ältere Modellzeilen werden nicht als aktuelle Fred-Berechnung verwendet. Der laufende Scheduler und die vorhandenen Worker nutzen dieselbe Modellversion.

126 gezielte Tests bestanden im aktuellen Arbeitsverzeichnis, einschließlich Originalcode-Differenztests, IPO-Mindesthistorie, Perzentilen, getrennten technischen Linien sowie bestehenden Kurs-, Worker- und Bewertungsabläufen. Weitere fünf Tests bestanden in einer isolierten PostgreSQL-Testdatenbank, einschließlich atomarer Snapshot-Ersetzung, Quellenisolation und Cache-Invalidierung bei Modellwechseln.

Die 5.488 abhängigen Aktienbewertungen wurden anschließend fehlerfrei neu veröffentlicht; bei allen vorhandenen Ratingpaaren stimmen ihre RS-Werte mit dem neuen Snapshot überein. Der geänderte Bereich ist Ruff-fehlerfrei. Der vollständige Backend-Lintlauf meldet drei bereits vorhandene E402-Befunde in `tests/domain/market/test_nasdaq_trader_universe.py`, Zeilen 15–17. Bereitstellungsnachweise und Dateiprüfsummen stehen in [rs-fred-release-20261117.json](rs-fred-release-20261117.json).

Die Übernahme steht unter Apache-2.0. Lizenz und Herkunftshinweise liegen neben dem übernommenen Code in `backend/app/vendor/fred_rs/LICENSE` und `NOTICE`. Diese Lizenz und Herkunft erlauben keine Aussage, dass es sich um lizenzierte oder exakt reproduzierte IBD-Ratings handelt; übernommen wurde Freds veröffentlichte Implementierung.

Der vorherige interne Tagesbestand, die ursprünglichen Anwendungsdateien und die Compose-Konfiguration wurden im privaten Rollbackverzeichnis gesichert. Der alte Backend-Imagestand bleibt verfügbar. Vergleichsdaten und die aktuelle Freigabeprüfung stehen im Umzugsprojekt unter `output/rs-fred-copy-2026-11-17`.
