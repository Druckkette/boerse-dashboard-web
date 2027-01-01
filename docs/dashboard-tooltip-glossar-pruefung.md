# Glossarprüfung vom 15.11.2026

Geprüft wurde der lokale Quellcode, nicht eine laufende Browseransicht. Das Glossar beschreibt die dort hinterlegten Berechnungen. Ein abweichender produktiver Softwarestand ist damit nicht ausgeschlossen.

## Ergebnis

36 vorhandene Erklärungen wurden fachlich präzisiert oder korrigiert. Ergänzt wurden weitere Kennzahlen, Chartsignale, Kontextmerkmale, Verkaufsstatus und Forschungsbegriffe. Unterschiedliche Berechnungen unter ähnlichen Labels werden ausdrücklich auseinandergehalten.

Wichtige Korrekturen: Beta als Marktempfindlichkeit statt Gesamtvolatilität; Qualität als Alias des Gesamtscores; Tagesergebnis auf offenen Stückzahlen statt vollständiger Depotwertänderung; getrennte Index-Hoch- und Tagesrichtungsvergleiche bei Intermarket; getrennte Muster- und Ausbruchsvolumina; Rangnummer versus positive Rangverbesserung; Risikobeitrag als interner Faktor statt Verlustquote; korrekte Nenner der MA-Breitenwerte.

## Fachliche Prüfgrundlage

| Bereich | Verwendete Quellen im Repository | Abgleich |
|---|---|---|
| Startseite und Watchlist | frontend/src/features/home | Marktstatus, Tagesergebnis, Stop-Abdeckung, Score, RS, Termine und Datenstatus |
| Markt und Kontext | backend/app/domain/market/context_scores.py; backend/app/domain/market/ampel.py; backend/app/services/market.py | Index-, Marktbreiten-, Powertrend-, EW- und Volatilitätsscores, Schwellen, Einheiten und Bezugsfenster |
| Volatilität | backend/app/domain/market/volatility.py | VIX-Überdehnung, VXX-Bestätigung und gemeinsame Regime |
| Aktien und Kriterien | backend/app/domain/stocks/assessment.py; frontend/src/features/stocks/assessment-criteria.ts | Kriterien, Kerzensignale, K4/K9/K13/K35/K38, Chart- versus Kontextbeiträge |
| Relative Stärke und Branchen | backend/app/domain/stocks/relative_strength.py; frontend/src/features/industry-groups | Rating, Linie, Perzentil, Rangänderung und RS-Veränderung |
| Tagesauswahl | backend/app/services/daily_opportunities.py | Qualität gleich Gesamtscore; Dynamik und Gesamtauswahl |
| Fundamentaldaten und 13F | frontend/src/features/stocks/stock-fundamentals-panel.tsx; frontend/src/features/stocks/institutional-13f-panel.tsx; backend/app/services/sec13f.py | Berichtszeiträume, Wachstum, vorläufige Meldungen, große Halter |
| Depot und Positionsgröße | backend/app/services/portfolio.py; frontend/src/features/portfolio/position-size-calculator.tsx | ATR, Beta-Balancer, Risikobeitrag, Tagesvergleich und Stopprisiko |
| Depotanalyse und Performance | backend/app/services/portfolio_analysis.py; frontend/src/features/desk/performance.tsx | Attribution, Währung, Korrelation, Szenarien, TWR und XIRR |
| Verkaufsregeln | backend/app/domain/sell/rules.py; frontend/src/features/sell; frontend/src/app/sell-monitor | Gesundheitswert, Tranchen, Bestätigung, Nothalt und Rückeroberung |
| Journal und Forschung | backend/app/services/trade_journal.py; frontend/src/app/research/page.tsx | Trefferquote, Profit Factor, R, Median, Kohorten, Kosten je Richtung |
| Chartmuster | backend/app/domain/chart_patterns.py; frontend/src/features/chart-analysis | Formen, Pivot, Tiefe, Kalendertage, Volumenabschnitte und historische Gültigkeit |
| Arbeitsbereich, Alarme, Kalender, Import, Einstellungen und Betrieb | frontend/src/features/desk; frontend/src/features/settings; frontend/src/features/setup; frontend/src/app/jobs | Einstiegsplan, Chance/Risiko, Cash, Alarmstatus, ISIN/CUSIP, Jobs und Datenherkunft |

## Seiteninventar

- `/`
- `/alerts`
- `/calendar`
- `/chart-analysis`
- `/chart-analysis/[ticker]`
- `/industry-groups`
- `/industry-groups/[groupCode]`
- `/jobs`
- `/market`
- `/portfolio`
- `/portfolio/accounts`
- `/portfolio/buy-strength`
- `/portfolio/buy-strength/[ticker]`
- `/portfolio/imports`
- `/portfolio/performance`
- `/research`
- `/sectors`
- `/sell-check`
- `/sell-monitor`
- `/sell-monitor/[ticker]`
- `/settings`
- `/setup`
- `/stocks`
- `/stocks/[ticker]`
- `/trade-journal`
- `/workspace`

## Abschlusskontrollen

- 26 lokale Seitenrouten inventarisiert; wiederverwendete Panels einschließlich Detailansichten berücksichtigt.
- Alle 45 im Aktienbewertungscode wörtlich definierten ChartSignal-Bezeichnungen sind direkt im Glossar oder über die Alias-Tabelle auffindbar. Dies ist eine Namensabdeckung, kein automatischer Beweis fachlicher Richtigkeit.
- Tabellenstruktur und doppelte identische Eintragsüberschriften geprüft.
- Keine Anwendungstests erforderlich: ausschließlich Glossar und Prüfnotiz bearbeitet.

Die Übersicht erklärt fachliche Kennzahlen und datenrelevante Begriffe. Einzelne Anbieternamen, sämtliche konfigurierbaren Zahlenwerte und reine Navigations-/Formularbeschriftungen sind kein eigener Glossareintrag. Dynamisch erzeugte Werte oder künftig neue Regelversionen benötigen einen erneuten Abgleich. Die Tooltips und die gemeinsame Glossarseite wurden anschließend implementiert und am 15.11.2026 bereitgestellt; siehe dashboard-glossary-implementation.md.
