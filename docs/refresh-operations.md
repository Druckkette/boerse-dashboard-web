# Datenpflege: Betrieb und Grenzen

Stand: 15.09.2026.

## Implementierter Ablauf

- 16:00 und 22:30 Europe/Berlin bleiben die Haupttermine. Der Marktzyklus aktualisiert Kurse inkrementell, dann Breadth, RS und Bewertungen. Fundamentals und SEC-Archive sind keine Schritte dieses schnellen Zyklus mehr.
- Bestehende Reparaturtermine 18:45 und 01:15 sowie Depotmonitor und interaktiver Worker bleiben erhalten.
- Die Planung erfasst das gesamte gespeicherte Universum plus offene Positionen. Es gibt keine 250-Titel-Tagesgrenze fuer die neue Berichtspflege.
- Postgres `refresh_work_items` speichert Faelligkeit, Revision, Versuche, Fehler und Worker-Lease. Celery weckt die Verarbeitung jede Minute. Pro Paket maximal acht Eintraege und ein Zielbudget von 120 Sekunden zwischen Eintraegen. Ein einzelner Quellenabruf kann das Paketbudget ueberschreiten; ein SEC-Archiv ist noch kein kleinteilig fortsetzbarer Task.
- Fundamentals: Earnings der letzten 14 Tage, erkannte SEC-Berichte, fehlende Historien und Sicherheitscheck nach 14 Tagen. Beta getrennt alle sieben Tage. Die bestehende Kalenderpflege um 15:50 und 22:20 bleibt bestehen.
- SEC-Filing-Indizes werden alle zwoelf Stunden mit einem Rueckblick auf sieben Kalendertage geprueft. Das sind nachts veroeffentlichte Indizes, kein Echtzeitfeed. Laengere Ausfaelle werden durch den 14-Tage-Sicherheitscheck aufgefangen.
- Bei noch fehlenden Quelldaten: erneute Versuche nach 2, 8, 24, 48, 96 und maximal 168 Stunden. Neue Ereignisse ziehen den Auftrag wieder vor. Geltende Historie wird bei leeren Antworten nicht geloescht.
- FMP-Hintergrundabrufe respektieren gemeinsame Redis-Sperrzeiten fuer 429/401 und endpointbezogene 403. Geaenderte Schluessel verwenden einen neuen anonymen Fingerprint. Keine Schluessel in der Warteschlange. Dies ist noch kein globales Rate-Budget aller Anbieter/Worker.
- 13F-Archivpflege wird nachts zwischen 02:00 und 06:00 gestartet, danach fruehestens nach 24 Stunden. Unveraenderte Downloadinhalte behalten ihre Cache-Revision, auch bei HTTP 200. Neue Daten loesen Folgebewertungen aus. Der bisherige monatliche Sicherheitslauf bleibt erhalten.
- Nach geaenderten Statements/Beta werden nur betroffene Bewertungen neu geschrieben. Eine Aenderung der SPY-Preisrevision invalidiert auch abhaengige RS-Linien. Gesamt-RS wird weiterhin ueber das gesamte Vergleichsuniversum ermittelt.
- Smart-/Bestenlisten-Klicks verwenden einen bereits laufenden Markt-/Bewertungsjob. Bei anderer Schwerarbeit werden sie seriell eingereiht, nicht parallel ausgefuehrt. Diese Auftraege duerfen sechs Stunden warten. Hintergrundpflege nutzt weiterhin den Standardworker mit Concurrency 1.

## Sichtbarkeit

### Aktuelle Indexstände (22.10.2026)

`refresh_market_indices` läuft alle fünf Minuten auf der interaktiven Queue, unabhängig vom großen Universums-Refresh. Der Auftrag lädt ausschließlich S&P 500, Nasdaq Composite, Dow Jones, Russell 2000 und VIX inkrementell über Yahoo. Er läuft während der tatsächlichen US-Börsensitzung und bis zwei Stunden nach deren Schluss; der Börsenkalender berücksichtigt Feiertage, verkürzte Handelstage und Sommerzeit. Außerhalb dieses Fensters findet kein Anbieterabruf statt. Die Überlappung von sieben Kalendertagen nimmt Schlusskurs- und Volumenkorrekturen mit. Der zusätzliche nächtliche Index-Volumenabruf bleibt erhalten.

Die Startseite zeigt den zuletzt gespeicherten Kursstand, einschließlich Intraday-Zwischenstand und Abrufzeit in Berliner Zeit. Die Quelle kann verzögert sein; der Abrufzeitpunkt ist kein garantierter Tick-Zeitstempel. Ein mehr als 15 Minuten alter Zwischenstand wird als veraltet gekennzeichnet. Ein Vortagsvergleich wird nur mit dem bestätigten Schlusskurs der unmittelbar vorherigen Börsensitzung ausgewiesen. Fehlt dieser, wird keine Tagesrendite über mehrere Tage hinweg erfunden.

Die API liefert diese Angaben im zusätzlichen Objekt `market.indices[].quote`. Die bestehenden Felder `close`, `as_of` und `change_pct` behalten ihre Bedeutung als bestätigte Schlusskurse. Marktampeln und Powertrend werden weiterhin ausschließlich aus bestätigten Tageskerzen berechnet. Aktuelle Zwischenkurse heben daher eine tatsächlich fehlende Schlusskursbestätigung oder unvollständige Ampelgrundlage nicht auf. Es gibt keine Änderung an Scores oder ihren Gewichtungen und keinen synchronen Yahoo-Abruf beim Öffnen der Startseite.

Prüfung: Intraday-Stand neben bestätigter Ampelbasis, fehlender Vortag, veraltete Abrufe, Feiertage, verkürzter Handel und Sommerzeit sowie Darstellung in beiden Ansichten auf Handy und Desktop.

Unter Jobs und in der Bestenliste stehen jetzt die tatsaechlich faelligen Pruefungen und der naechste geplante Check getrennt von den Bestandszahlen je Datenbereich. Jede Bestandszahl zaehlt eine Pruefung pro Ticker und Datenbereich; sie ist keine Zahl offener Ticker. `current` bedeutet zuletzt erfolgreich geprueft und bis zum naechsten Termin nicht faellig. `waiting_source` bedeutet: der Abruf fand statt, aber die erforderliche Historie bzw. Berichtsperiode fehlt; ein weiterer Versuch ist terminiert. `queued` kann eine zukuenftige Erstpruefung sein. `error` ist ein fehlgeschlagener Abruf mit geplantem Wiederholungsversuch. Erst `due_count` zeigt an, wie viele Pruefungen jetzt faellig sind. Der Marktzyklus kann bereits fertig sein, waehrend Berichtsarbeit noch offen ist.

Bei fehlendem Anbieter-Beta berechnet der Report-Worker den Wert aus gespeicherten, splitbereinigten Aktien- und SPY-Tageskursen: bis zu 252 gemeinsame Tagesrenditen, mindestens 90, letzter gemeinsamer Kurs hoechstens 14 Tage alt. Reichen die Kurse nicht, bleibt der Yahoo-Abruf als Rueckfall erhalten. Fehlende Quartalsberichte und sehr kurze IPO-Kursreihen lassen sich damit nicht erfinden; sie bleiben mit rueckgestelltem Versuch sichtbar. Der NAS-Bestand vom 23.09.2026 hatte 0 faellige Pruefungen trotz 5.271 `assessment/current` und 65 `assessment/waiting_source`; 2.572 Statements und 939 Betas warteten auf Quelldaten. FMP antwortete bei einer Stichprobe mit HTTP 429; SEC und Yahoo sind bereits als weitere Statement-Quellen eingebunden. Diese Zahlen sind ein Zeitpunktbild, keine Ausfallgarantie.

API: `GET /api/v1/jobs/report-work`; kompakter Einzelfortschritt: `GET /api/v1/jobs/{id}?compact=true`. Die Warteschlange liefert bei Datenbankfehlern 503 statt eine falsche leere Erfolgsmeldung. Job-Schrittlaufzeiten werden fuer kuenftige NAS-Messungen gespeichert.

## Deployment

Migration `0015_refresh_work_items` vor Neustart der Worker ausfuehren. Backend, Worker, Interactive-Worker, Monitor und Scheduler verwenden dasselbe Backend-Image. Redis verwendet `noeviction` statt `allkeys-lru`, damit Broker-Schluessel nicht durch Speicherdruck geloescht werden. Speicherlimits bleiben bestehen. Nach Migration einmal Smart Refresh oder `plan_report_work()` ausfuehren, um den vorhandenen Bestand einzuplanen. Der Dispatcher setzt danach automatisch fort.

Die Umstellung migriert keine Secrets und loescht keine Kurse. Rueckkehr zum vorherigen Image ist moeglich; die zusaetzliche Tabelle kann bestehen bleiben. Kein `down -v` verwenden.

### Yahoo-Tageskurse auf dem Mac Mini (06.11.2026)

`YAHOO_DAILY_BATCH_THREADS=2` aktiviert im Standardworker zwei Yahoo-Threads innerhalb eines Tageskurs-Batches. Bei fehlendem oder anderem Wert bleibt der Abruf seriell. Einzelabrufe verwenden weiterhin den bisherigen Abrufpfad. PostgreSQL liefert die letzten gespeicherten Kurstage gesammelt je inkrementellem Batch.

Mehrsymbolantworten ohne Symbolspalten werden verworfen. Ungültige Tagesdaten für ein einzelnes Symbol werden isoliert. Ein aktueller vorhandener Kursbestand bleibt bei leeren Antworten erhalten und wird als `cache_only` ausgewiesen. Bei einem an die Anwendung weitergereichten Yahoo-Rate-Limit brechen regulärer Kursjob und Smart Refresh den restlichen Abruf ab. Fehlende Symbole können bei einem späteren Lauf erneut versucht werden. Wenn yfinance einen Providerfehler intern abfängt und nur fehlende Daten liefert, lässt sich daraus kein Rate-Limit sicher ableiten.

Im Worker-Log stehen die Provider-Batchzeiten. Im Smart-Refresh-Ergebnis sind die aggregierte Schreibzeit und die Anzahl reiner Cache-Treffer sichtbar. Für einen Vergleich unter regulärer Last zusätzlich die Zahl fehlender Symbole und Providerfehler prüfen. Zum Zurückschalten die Variable am Standardworker auf `1` setzen und diesen Worker neu erstellen.

### Aktualisierung und Nachprüfung auf dem Mac Mini (06.11.2026)

| Ebene | Rhythmus in Europe/Berlin |
| --- | --- |
| Startseite und Marktansicht im Hauptdashboard | Im geöffneten Tab jede Minute aus dem Dashboard-Cache. Die Startseite hat zusätzlich einen serverseitigen Cache von 30 Sekunden. |
| Aktienchart im Hauptdashboard | Im geöffneten Tab jede Minute gespeicherte Kurse lesen. Bei unvollständiger oder veralteter Historie steht ein Hinweis am Chart. |
| Wichtige Marktindizes | Alle fünf Minuten während der tatsächlichen US-Sitzung und bis zwei Stunden nach Schluss. |
| Marktzyklus | Werktags 16:00 und 22:30, mit bedarfsgesteuerten Reparaturläufen um 18:45 und 01:15 in der folgenden Nacht. |
| Yahoo-Kerzenprüfung | 00:35 Dienstag bis Samstag. Höchstens 100 Symbole mit widersprüchlichen Kerzen der letzten sieben Tage nachladen. Leere Kandidatenlisten verursachen keinen Yahoo-Abruf. |
| Split-Kursbasis | 00:45 Dienstag bis Samstag. Bis zu 100 aktive Titel mit ungeklärtem Sprung um mindestens den Faktor drei vollständig neu laden. Bei unvollständigen Antworten bleibt die vorhandene Historie erhalten. |
| Ergänzende Indexprüfung | 01:05 Dienstag bis Samstag, mit sieben Tagen Überlappung für Yahoo-Korrekturen. |
| Positionsmonitor und Berichtspflege | Positionsmonitor im vorgesehenen Fenster minütlich. Der Report-Dispatcher prüft jede Minute fällige Arbeit. |

Browser-Abfragen lesen den gespeicherten Stand. Das Marktuniversum wird weiterhin in geplanten und inkrementellen Jobs beim Anbieter aktualisiert. Widersprüchliche Yahoo-Tageskerzen zählen bei der Aktualitätsprüfung für das Universum und den Trend-Benchmark nicht als bestätigte Kursdaten. Der nächtliche Kursjob schreibt nur erneut gelieferte gültige Kurse. Offene Fälle bleiben für einen späteren Lauf sichtbar. Zeitpläne liegen in `backend/app/workers/scheduler.py`, das private Browserintervall in `frontend/src/features/market/query-timing.ts`.

Ein neu gemeldeter Split löst beim Kursabruf einen vollständigen Neuabruf des vorhandenen Bestands aus. Die eigene RS bewertet Aktien mit demselben Kursstichtag wie SPY und stellt Reihen mit ungeklärten Sprüngen zurück. Fehlt ein Titel in der zuletzt importierten Fred-Datei, verwenden Aktienansicht und Bewertung das aktuelle geprüfte eigene Rating. Die RS-Rangliste verwendet weiterhin die eingestellte Quelle für alle angezeigten Titel.


### Veröffentlichung der Marktbreite

Der geplante Marktzyklus und der Button „Marktbreite aktualisieren“ berechnen die Marktbreite direkt nach dem Kursabgleich. Der Button prüft gezielt fehlende oder zu alte Kurse. Bleiben nach dem Yahoo-Tageskursabruf Lücken, versucht Smart Refresh, sie aus den 30-Minuten-Kerzen und dann aus den 60-Minuten-Kerzen der regulären Sitzung zu ergänzen. Nach Handelsschluss muss die gesamte Sitzung lückenlos vorliegen. Vor Handelsschluss bleiben die Kurse vorläufig. Die zur Freigabe benötigten Kursabrufe dürfen während der Sitzung höchstens eine Stunde alt sein. Der Zwischenstand verliert seinen Aktualitätsstatus, sobald diese Abdeckung abläuft oder die Sitzung endet.

Ein neuer Stand benötigt aktuelle Kurse für mindestens 95 Prozent des Aktienuniversums sowie alle erforderlichen Kernsymbole. Der Auftrag meldet die Abdeckung und die fehlenden Kernsymbole, wenn die Veröffentlichung ausbleibt. Die nächtliche Kursreparatur lädt nur fehlende Kurse nach. Die Pflege des Depotarchivs läuft abends separat um 22:40 Uhr und am folgenden Morgen um 06:15 Uhr.

Das Abdeckungsziel liegt bei 99 Prozent. Der Nachlauf um 01:15 Uhr und der Marktbreitenlauf um 07:15 Uhr holen unterhalb dieses Ziels weiterhin fehlende Schlusskurse nach. Bei Lücken fragt der Worker den abgeschlossenen Handelstag auch explizit ab und prüft als letzten Yahoo-Ersatz lückenlose 90-Minuten-Kerzen der regulären Sitzung. Vor jedem neuen Handelstag wird das Universum mit beiden Nasdaq-Trader-Verzeichnissen abgeglichen. Eine Entfernung gilt ab dem Datum des Verzeichnisses. Ein Kursanbieterfehler allein ändert die Mitgliedschaft nicht.

## Noch nicht als fertig betrachten

- Einzelne neue 13F-Einreichungen inklusive Amendments inkrementell statt ueber Bulkarchive verarbeiten.
- Universumsunabhaengige persistente CUSIP-Aggregate und echte Checkpoints innerhalb grosser SEC-Archive.
- Globale Provider-Rate-Budgets inklusive reservierter Monitor-Kapazitaet; derzeit nur FMP-Berichtspflege mit geteilter Sperrzeit.
- Intraday-SEC-Submissions-Pruefung und erweiterter, dauerhaft fortsetzbarer Indexabgleich nach langen Ausfaellen.
- Feinere feldbezogene Quellenwahl und durchgaengige Generationen mit Compare-and-Swap bei gleichzeitigen interaktiven Aktualisierungen.
- Ein kompletter gemessener neuer NAS-Marktzyklus ist erforderlich, bevor eine konkrete Beschleunigung zugesichert werden kann. Die erstmalige Reparatur des Fundamental-Rueckstands dauert weiterhin laenger als spaetere Ereignispflege.
