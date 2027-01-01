# Internes RS-Rating nach der veröffentlichten O’Neil-Logik

**Historisches Dokument zu Version 2. Seit 17.11.2026 ersetzt durch [Freds übernommene Originalberechnung, Version 3](relative-strength-fred.md). Die nachfolgenden Regeln sind nicht mehr produktiv.**

Stand: 16. November 2026. Modell `ibd_quarter_price_v2`, Kurs-/Modellversion 2.

Das interne Rating ordnet die gewichtete Aktienkursentwicklung innerhalb des aktuellen US-Common-Stock-Universums auf einer Skala von 1 bis 99 ein. Es ist eine eigene, dokumentierte Annäherung an die öffentlich beschriebene IBD-/O’Neil-Methodik. Es sind keine lizenzierten IBD-Ratings; eine identische Ausgabe ist ohne offizielle Vergleichssnapshots und vollständige proprietäre Regeln nicht nachgewiesen.

## Berechnung

Verwendet werden vier aufeinanderfolgende, nicht überlappende Quartale mit je 63 gemeinsamen Handelssitzungen. Für 252 Renditeintervalle sind 253 Schlusskurse erforderlich. Mit `P(k)` als Kurs vor k Handelssitzungen gilt:

```
Q1 = P(0)   / P(63)  - 1
Q2 = P(63)  / P(126) - 1
Q3 = P(126) / P(189) - 1
Q4 = P(189) / P(252) - 1
Score = 0,4 * Q1 + 0,2 * Q2 + 0,2 * Q3 + 0,2 * Q4
```

Der jüngste Zeitraum erhält das doppelte Gewicht. Die vier Renditen und Gewichte werden als Metadaten am Rating gespeichert. Die Bewertung folgt der wörtlichen öffentlichen Quartalsbeschreibung; die genaue IBD-Implementierung und ihre Sonderfälle sind nicht öffentlich vollständig spezifiziert.

Die Rohscores werden über das gesamte zulässige Vergleichsuniversum mit Durchschnittsrängen bei Gleichständen in Perzentile überführt. Das ganzzahlige Rating wird aus dem Ranganteil mal 99 gerundet und auf 1–99 begrenzt. Extrem starke Aktien werden nicht anhand einer willkürlichen Rohscoreobergrenze entfernt. Eine fehlende oder unvollständige Jahreshistorie wird nicht mit kürzeren Fenstern gleichgesetzt: Solche Aktien erhalten vorläufig kein internes Rating.

SPY liefert die gemeinsamen Sitzungstermine und dient weiterhin der technischen RS-Linie. Seine Kursentwicklung beeinflusst den Rating-Rohscore nicht mehr. Die technischen Linien, EMAs und SMAs werden weiterhin aus Aktie/SPY berechnet. Die zusätzlichen 3-/6-/12-Monats-Ratings ranken die jeweilige kumulierte Aktienkursrendite und sind von den vier Quartalsbeiträgen des Gesamtratings zu unterscheiden.

## Kursbasis und Stichtag

- Die Ratingserie verwendet konsistent splitbereinigte Schlusskurse. Gewöhnliche Dividenden werden nicht pauschal reinvestiert.
- Explizit geprüfte Sonderausschüttungen können in Instrumentmetadaten unter `rs_special_distributions` hinterlegt werden, beispielsweise `{"2026-11-03": 8.13}`. Für frühere Kurse wird im Rating die Rückwärtsanpassung `(Vortagesschluss - Auszahlung) / Vortagesschluss` angewendet. Die gespeicherten OHLC-Kurse und die technische RS-Linie werden dadurch nicht verändert.
- Am 16.11.2026 wurde SUPN auf die korrekte Vorgängerhistorie INDV umgestellt und die bestätigte Sonderdividende berücksichtigt. Die Provenienz steht am Instrument. Quelle: [Nasdaq ECA2026-742](https://www.nasdaqtrader.com/TraderNews.aspx?id=ECA2026-742).
- APH, CLBK, RUSHB, SFBS und MNST wurden mit der vorhandenen transaktionalen Reparatur über ihre vollständige gespeicherte Historie neu geladen. Ihre alten und neuen Kurse teilen jetzt dieselbe Split-/Umtauschbasis.
- Die Suche nach verdächtigen Kursbasen berücksichtigt nun Tagesfaktoren ab 1,4 beziehungsweise deren Kehrwert. Ein bestätigter echter Kurssprung wird nach vollständigem Provider-Neuabruf als verifiziert gespeichert. Ein ungeklärter Sprung direkt an einem Split darf keine erfolgreiche Reparatur vortäuschen. Der vorhandene nächtliche, begrenzte Reparaturjob verarbeitet die Kandidaten weiter.
- Veröffentlicht werden ausschließlich abgeschlossene US-Handelssitzungen. Intraday-Kurse werden vor der Ratingberechnung herausgefiltert. Alle 253 erwarteten Benchmarktermine müssen beim einzelnen Titel vorliegen; eine Datenlücke darf ein Quartal nicht unbemerkt verlängern.

Die RS-Freshness prüft den letzten abgeschlossenen Handelstag. Ihre Abdeckung bezieht sich bei der internen Quelle auf Aktien mit den erforderlichen 253 Sitzungskursen; die allgemeinen Kursdatenlücken werden weiterhin separat vom Kurs-Freshness-Dienst ausgewiesen. Ein absichtlich noch nicht gerankter Börsenneuling ist kein ausgefallener RS-Refresh. Die Metadaten nennen die Abdeckungsbasis ausdrücklich.

## Versionswechsel und Betrieb

Modellversion 1 gewichtete überlappende Renditen der Aktie/SPY-Linie. Version 2 gewichtet aufeinanderfolgende Aktienkursquartale. `price_basis_version=2` kennzeichnet die neue Berechnung. Rankings, Einzelaktien, Batch-Abfragen und Freshness ignorieren ältere Modellversionen, auch wenn deren Datum neuer ist als der letzte abgeschlossene Stichtag der neuen Version.

Die regulären Smart Refreshes ab 16:00 und 22:30 Europe/Berlin berechnen weiterhin universumsweite Snapshots; zusätzliche Reparaturläufe bleiben erhalten. Während des Handels bleibt der letzte abgeschlossene Stichtag sichtbar. Ein einzelner Aktienseiten-Refresh überschreibt keinen Universumsrang. Die produktive Quelle wurde nach erfolgreicher Neuberechnung auf `computed` umgestellt. Freds externe Daten bleiben als getrennte Quelle gespeichert und können über die bestehende Einstellung wieder gewählt werden.

Bei der Bereitstellung wurden 4.956 Ratings für den abgeschlossenen 13.11.2026 veröffentlicht. Von 4.990 Aktien mit ausreichender Sitzungshistorie wurden 99,3% gerankt; die verbleibenden 34 erfüllten die zusätzlichen Qualitätsbedingungen nicht. Ein eigener Testlauf stellte die korrekte Versionsauswahl trotz älterer Modellzeilen vom 16.11. sicher.

## Validierung und Quellen

109 gezielte Tests bestanden (88 zu RS, Kursen und Workern, 18 zum Screening sowie 3 in einer isolierten PostgreSQL-Testdatenbank): Quartalsgewichtung, Unabhängigkeit vom Benchmarkverlauf, exakte Tageszählung, Sitzungslücken, Sonderausschüttungen, Extremgewinner, Intraday-Ausschluss, Snapshot-Versionen/Freshness sowie bestehende Kurs-, Worker- und Aktienbewertungsabläufe. Produktiv wurden Ranking- und Einzelaktien-APIs, Freshness und das anschließende Aktien-Screening geprüft. Die 5.488 gespeicherten Aktienbewertungen wurden neu veröffentlicht; bei allen acht untersuchten Aktien stimmt das enthaltene RS-Rating mit dem neuen Snapshot überein. Die Abhängigkeitsrevisionen der Bewertungszwischenspeicher berücksichtigen dieselbe aktuelle RS-Modellversion, auch wenn neuere Altmodellzeilen gespeichert sind. Backend, Worker und Scheduler verwenden dasselbe neue Image.

Der vorherige betroffene Kurs-/Ratingbestand sowie die ursprüngliche Quellenauswahl wurden vor der Änderung exportiert und geprüft. Die vorherige Compose-Konfiguration und die alten Anwendungsdateien liegen zusammen mit dem privaten Datenbackup im Rollbackverzeichnis der Produktionsumgebung. Die frühere Backend-Imageversion bleibt verfügbar.

- [O’Neil: offizielle Beschreibung der Ratings](https://www.williamoneil.com/about-us/legal/oneil-proprietary-rating-and-rankings)
- [O’Neil: RS-Rating und RS-Linie als unterschiedliche Datagraph-Kennzahlen](https://india.williamoneil.com/App_Themes/Default/assets/HowToRead.pdf)
- Die vorangegangene Untersuchung der acht Ausreißer und die reproduzierbaren Kontrollrechnungen befinden sich im Umzugsprojekt unter `output/rs-vergleich-2026-11-16`.
