# Glossar für Dashboard-Hilfen

Vorschlag für klickbare Fragezeichen neben Fachbegriffen und Kennzahlen. Die Texte sind für kurze Hilfen in der Oberfläche formuliert. Sie erklären, was eine Anzeige misst; sie versprechen keine Kursentwicklung und sind keine alleinige Handlungsanweisung.

Prüfstand: 15.11.2026, anhand des lokalen Quellcodes. Für diese überarbeitete Fassung wurden die sichtbaren Begriffe und Kennzahlen aus Startseite, Watchlist, Markt- und Marktbreitenanalyse, Aktienübersicht und -detail, Fundamentaldaten, Branchen, Earnings- und Ereigniskalender, Depot, Positionsgrößen-Rechner, Depotperformance, Trade-Journal, Chartanalyse, Verkaufsmonitor, Arbeitsbereich, Alarmen und Einstellungen abgeglichen. Reine Navigations- und Eingabefelder sind nicht einzeln erklärt; technische Datenbegriffe sind aufgenommen, wenn sie die Einordnung einer Kennzahl beeinflussen.

## Priorität

- **Zuerst erklären:** Startseite, Marktampel, Aktienbewertung und Depotübersicht. Diese Werte begegnen Nutzern früh und beeinflussen die Einordnung.
- **Danach erklären:** Detailseiten für Marktbreite, Branchen, Fundamentaldaten, Volatilität und Depotperformance.
- Ein Begriff kann an mehreren Stellen dieselbe Erklärung verwenden. Abweichende Zeiträume, Datenquellen oder Berechnungen sollten im Tooltip ausdrücklich benannt sein.

## Abkürzungen und Fachbegriffe

| Begriff | Tooltip-Text |
|---|---|
| **RS – Relative Stärke** | Vergleicht die Kursentwicklung einer Aktie mit dem Markt oder einem Vergleichswert. Ein höherer Wert bedeutet relative Führungsstärke, nicht automatisch eine positive Rendite. |
| **RS-Rating** | Rangwert der relativen Stärke von 1 bis 99. 99 bedeutet stärker als ungefähr 99 % der verglichenen Aktien im betrachteten Universum. Es ist kein Kursziel und keine Schulnote. |
| **Group RS** | Relative Stärke einer Branche beziehungsweise Industry Group gegenüber anderen Gruppen. Der Wert hilft, führende und zurückfallende Gruppen zu erkennen. |
| **SMA – einfacher gleitender Durchschnitt** | Durchschnitt der Schlusskurse über die angegebene Zahl von Handelstagen. 50-SMA und 200-SMA zeigen mittlere beziehungsweise langfristige Trendbereiche. |
| **EMA – exponentieller gleitender Durchschnitt** | Gleitender Kursdurchschnitt, der jüngere Schlusskurse stärker gewichtet. Die 21-EMA reagiert daher schneller als ein gleich langer einfacher Durchschnitt. |
| **MA / MA-Ordnung** | MA heißt gleitender Durchschnitt. Die MA-Ordnung beschreibt die Lage der Durchschnitte zueinander, zum Beispiel 21-EMA über 50-SMA über 200-SMA. Sie ist ein Trendhinweis. |
| **ATR – Average True Range** | Schätzt die typische tägliche Kursschwankung einschließlich Kurslücken. ATR % setzt diese Schwankung ins Verhältnis zum Aktienkurs. Ein hoher Wert bedeutet größere Schwankungen, nicht automatisch höheres Verlustrisiko für jede Anlage. |
| **EPS – Gewinn je Aktie** | Unternehmensgewinn, geteilt durch die Zahl der Aktien. Die angezeigte Veränderung vergleicht den Gewinn je Aktie mit dem entsprechenden Vorjahreszeitraum. |
| **YoY – Year over Year** | Veränderung gegenüber dem gleichen Zeitraum des Vorjahres. „EPS YoY“ vergleicht den Gewinn je Aktie, „Umsatz YoY“ den Umsatz. |
| **ROE – Eigenkapitalrendite** | Jahresgewinn im Verhältnis zum bilanziellen Eigenkapital. Die Kennzahl zeigt, wie effizient ein Unternehmen sein Eigenkapital eingesetzt hat; Branchen und Verschuldung beeinflussen den Vergleich. |
| **Beta** | Misst die historische Empfindlichkeit der Aktienrendite gegenüber Bewegungen des Vergleichsmarkts. Beta 1,5 bedeutet im statistischen Modell etwa 1,5 % Aktienbewegung je 1 % Marktbewegung. Es misst weder die gesamte Schwankung noch den maximalen Verlust; der tatsächliche Tagesverlauf kann stark abweichen. |
| **VIX** | Aus Preisen von S&P-500-Optionen abgeleitete Erwartung der Marktschwankung für ungefähr die nächsten 30 Tage. Ein hoher Wert signalisiert mehr erwartete Unsicherheit, nicht die Richtung des Marktes. |
| **VXX** | Börsengehandeltes Produkt mit Bezug zu kurzfristigen VIX-Futures. Sein Kurs kann von der VIX-Bewegung abweichen und über längere Zeit an Wert verlieren. Es ist kein direkter VIX-Ersatz. |
| **FTD – Follow-Through Day / Startschuss** | Kräftiger Aufwärtstag nach einem begonnenen Rallyversuch, der als frühes Bestätigungssignal gilt. Die genaue Erkennung folgt der im Dashboard gewählten Regelvariante und ist keine vollständige Wiedergabe eines externen Signals. |
| **IBD** | Investor’s Business Daily, ein Anbieter von Börsenanalysen und Marktregeln. Die Dashboard-Variante „IBD“ orientiert sich an ausgewählten IBD-Konzepten, bildet den proprietären Market Pulse aber nicht vollständig nach. |
| **Distributionstag** | In dieser Marktanalyse ein Rückgangstag, der nach der aktiven Dashboard-Regel als Hinweis auf Verkaufsdruck gezählt wird. Definition und Zählfenster hängen von der gewählten Regelvariante ab. |
| **A/D – Advance/Decline** | Kürzel für steigende gegenüber fallenden Aktien. Je nach Anzeige meint A/D deren Anzahl, Verhältnis, Nettodifferenz oder eine daraus berechnete Zeitreihe. A/D-Linie und A/D-Momentum zeigen, ob viele Aktien eine Marktbewegung mittragen. |
| **Advancer / Decliner** | Aktie, die an diesem Handelstag gestiegen / gefallen ist. Die Zahl der Advancer und Decliner beschreibt die Marktbreite. |
| **NH/NL – New Highs / New Lows** | Neue Hochs und neue Tiefs im festgelegten Rückblick. Ein Übergewicht neuer Hochs deutet auf mehr Aktien mit positivem Trend, ein Übergewicht neuer Tiefs auf mehr Schwäche hin. |
| **SPY** | Börsengehandelter Fonds, der den S&P 500 abbildet. Im Dashboard dient er an einigen Stellen als Vergleichsmaßstab für die relative Aktien- oder Depotentwicklung. |
| **RSP** | Gleichgewichteter S&P-500-Fonds: Die Aktien haben ungefähr gleiches Gewicht. Sein Vergleich mit SPY hilft zu erkennen, ob auch durchschnittliche S&P-500-Aktien teilnehmen oder nur die größten Unternehmen den Index tragen. |
| **QQEW** | Gleichgewichtete Nasdaq-100-Variante. Sie hilft einzuschätzen, ob die Marktbewegung im Nasdaq-100 über wenige große Titel hinausgeht. |
| **EW – Equal Weight / gleichgewichtet** | Bei einer gleichgewichteten Berechnung erhalten die enthaltenen Aktien ungefähr dasselbe Gewicht, statt nach ihrer Börsengröße gewichtet zu werden. |
| **ETF – börsengehandelter Fonds** | Fonds, dessen Anteile an der Börse gehandelt werden. Ein ETF kann einen Index oder eine andere Anlagestrategie abbilden; Kosten und Abweichungen zum Index sind möglich. |
| **HT – Handelstage** | Zahl der Börsentage, nicht der Kalendertage. Bei einem Earnings-Termin zeigt „HT“ die verbleibenden Handelstage bis zum erwarteten Termin. |
| **BMO / AMC** | BMO bedeutet Veröffentlichung vor dem US-Handelsbeginn, AMC nach dem US-Handelsschluss. Der genaue Zeitpunkt kann je nach Unternehmen und Quelle noch unbestätigt sein. |
| **13F** | Quartalsbericht bestimmter großer US-Investmentmanager über ausgewählte Wertpapierbestände. Er wird verzögert veröffentlicht und zeigt keine vollständigen oder aktuellen Positionen. |
| **CUSIP** | US-amerikanische Kennnummer zur Identifikation eines Wertpapiers. Sie wird beim Abgleich institutioneller Meldungen mit Aktien verwendet. |
| **ISIN** | Internationale Wertpapierkennnummer zur eindeutigen Zuordnung eines Wertpapiers. Sie unterscheidet sich vom Börsenkürzel (Ticker). |
| **TWR – zeitgewichtete Rendite** | Rendite des Depots, bei der Ein- und Auszahlungen rechnerisch herausgerechnet werden. Sie eignet sich zum Vergleich der Anlageleistung unabhängig davon, wann Geld eingezahlt wurde. |
| **XIRR – persönliche, annualisierte Rendite** | Rendite, die Betrag und Zeitpunkt deiner Ein- und Auszahlungen berücksichtigt und auf ein Jahr hochrechnet. Bei kurzen Zeiträumen kann sie stark schwanken. |
| **Drawdown** | Rückgang des Depot- oder Kurswerts von einem vorherigen Hoch bis zu einem späteren Tief. Ein beobachteter Drawdown kann wegen fehlender Tagesbewertungen kleiner sein als der tatsächliche Rückgang. |
| **Cashflow** | Geldbewegung. Für die Depotperformance sind externe Cashflows Ein- und Auszahlungen von außerhalb des Depots; Käufe und Verkäufe innerhalb des Depots verändern dagegen die Zusammensetzung. |
| **Ticker** | Börsenkürzel eines Wertpapiers, zum Beispiel AAPL. Ein Ticker ist nur zusammen mit Börse oder Datenanbieter eindeutig; dieselbe Aktie kann mehrere Handelskürzel haben. |
| **Industry Group** | Branchengruppe, in der ähnliche Unternehmen zusammengefasst werden. Ihre Rangliste vergleicht die relative Stärke dieser Gruppen. |

## Kennzahlen der Startseite und Marktlage

| Anzeige | Tooltip-Text |
|---|---|
| **Indexkurs / Tagesänderung** | Aktueller beziehungsweise letzter bestätigter Stand des Index und seine prozentuale Veränderung zum vorherigen Schlusskurs. Ein Intraday-Wert ist vorläufig; die Marktampel verwendet bestätigte Schlusskurse. |
| **Marktphase / Trendwende-Ampel** | Fasst die nach der ausgewählten Dashboard-Regel bestätigte Marktphase zusammen. Die Farbe beschreibt die Regelklassifikation, keine sichere Prognose. Die IBD-nahe Variante ist eine eigene Umsetzung und kein offizieller IBD Market Pulse. |
| **Powertrend** | Eigenständiger Trendstatus: Der Start verlangt zehn Tagestiefs über der 21-EMA, fünf Tage mit 21-EMA über 50-SMA, eine steigende 50-SMA und einen nicht negativen Tag. Der Status kann später unter Druck geraten; formal endet er bei 21-EMA unter 50-SMA. |
| **Marktbreite: Aktien über 50-SMA** | Anteil der am Stichtag für die 50-SMA bewertbaren Aktien, deren Schlusskurs über dem eigenen 50-Tage-Durchschnitt liegt. Der Nenner enthält nur Aktien mit genügend Historie; Datenabdeckung und Universum beeinflussen die Aussage. |
| **Aktien über 200-SMA** | Anteil der am Stichtag für die 200-SMA bewertbaren Aktien über ihrem 200-Tage-Durchschnitt. Der Nenner ist die Zahl der Aktien mit ausreichender Historie, nicht automatisch das gesamte angefragte Universum. |
| **Kontextscore (0–100)** | Ergänzende Einordnung aus mehreren gewichteten Kriterien. Unter 40 gilt als schwach, 40 bis unter 65 als gemischt, ab 65 als konstruktiv. Fehlende Daten können die Abdeckung verringern; der Score ändert die Marktampel nicht. |
| **Kriteriumsgewicht / Abdeckung** | Das Gewicht zeigt, wie stark ein Kriterium in den Unterscore eingeht. Die Abdeckung zeigt, welcher Anteil der vorgesehenen Beiträge tatsächlich bewertet werden konnte. Fehlende Werte sind kein negatives Signal. |
| **Ankertag** | Handelstag, an dem der aktuelle Rallyversuch im Dashboard verankert wurde. Von ihm aus werden Rallytage gezählt. |
| **Rallytag** | Handelstag seit dem Start eines Rallyversuchs. Die Zählung unterstützt die Regelprüfung; sie sagt allein nichts über die Qualität oder Dauer der Erholung aus. |
| **Bodenmarke** | Tiefstkurs, der für den laufenden Rallyversuch als wichtige Grenze gespeichert ist. Ein Schluss darunter kann den Versuch nach der aktiven Regel beenden. |
| **FTD-/Startschuss-Tief** | Tagestief des erkannten Startschuss-Tages. Die Marktanalyse verfolgt, ob dieses Niveau nach der aktiven Regel unterschritten beziehungsweise negiert wird. |
| **Distributionstage (z. B. 25T)** | Anzahl der nach der aktiven Marktregel gezählten Distributionstage im rollierenden Fenster. „25T“ bedeutet 25 Handelstage. Die Zahl ist regelabhängig und nicht mit der offiziellen Einstufung eines anderen Anbieters gleichzusetzen. |
| **Powertrend: Tagestief über 21-EMA** | Zahl aufeinanderfolgender bestätigter Sitzungen, in denen das Tagestief über der 21-EMA lag. Eine längere Folge zeigt, dass Rücksetzer bisher oberhalb dieses kurzfristigen Durchschnitts blieben. |
| **Powertrend: 21-EMA über 50-SMA** | Zahl aufeinanderfolgender Sitzungen, in denen der kurzfristigere Durchschnitt über dem mittelfristigen Durchschnitt lag. Das ist ein Trendmerkmal, keine Renditekennzahl. |
| **RSP / QQEW gegenüber SPY** | RSP bildet den S&P 500 gleichgewichtet ab, QQEW den Nasdaq-100 gleichgewichtet. Ein Vergleich mit SPY zeigt Unterschiede zur Entwicklung des S&P 500. Die separate EW-Breitenphase im Dashboard verwendet die Abstände von RSP und QQEW zum jeweils eigenen Hoch. |

## Aktienbewertung, Recherche und Branchen

| Anzeige | Tooltip-Text |
|---|---|
| **Gesamtscore (0–100)** | Gewichtete Zusammenfassung technischer, fundamentaler, Durchschnitts- und Chartkriterien. Höhere Werte bedeuten günstigere Kriterienausprägungen. Verfügbare Daten und effektive Gewichte beeinflussen den Wert; er entspricht keiner Erfolgswahrscheinlichkeit. |
| **Technical-Score** | Teilbewertung technischer Kriterien wie relativer Führungsstärke, Dynamik, RS-Rating, Hochs und Akkumulation. Details und Gewichtungen findest du in der Kriterienansicht. |
| **Fundamental-Score** | Teilbewertung verfügbarer Unternehmensdaten, darunter Gewinn- und Umsatzentwicklung sowie Eigenkapitalrendite. Fehlende Daten können die Aussage begrenzen. |
| **Moving-Average-Score** | Teilbewertung der Lage, Reihenfolge, Beständigkeit und Richtung gleitender Durchschnitte. |
| **Chart-Score / Chartverhalten** | Teilbewertung gespeicherter Kurs- und Volumensignale sowie des Wochenverlaufs. Einzelne Signale sind Kriterien der Dashboard-Bewertung, keine Vorhersage. |
| **Qualitätsscore** | Bezeichnung für den Gesamtscore der Aktienbewertung innerhalb der Tagesauswahl. Dieser Qualitätswert wird mit dem Dynamikscore zum Tagesauswahl-Score kombiniert. |
| **Tagesauswahl-Score** | Sortierwert für die tägliche Auswahl anhand der im Dashboard festgelegten Qualitäts-, Technik- und Marktmerkmale. Rang und Score beziehen sich auf die verfügbare Auswahl, nicht auf alle Aktien weltweit. |
| **Branchenrang / Group Rank** | Rang einer Industry Group innerhalb der gespeicherten Rangliste. Ein kleinerer Rang steht weiter oben. Der Wert hängt vom erfassten Universum und Datenstand ab. |
| **Rangänderung 5D / 20D** | Differenz zwischen früherem und aktuellem Branchenrang über fünf beziehungsweise 20 gespeicherte Stände. Ein positiver Wert bedeutet eine Verbesserung, etwa von Rang 12 auf Rang 7: +5. Die Rangnummer selbst wird bei einer Verbesserung kleiner. |
| **1M / 3M / 6M / 12M** | Kursveränderung über ungefähr einen, drei, sechs beziehungsweise zwölf Monate. Der konkrete Zeitraum folgt der gespeicherten Handelshistorie. |
| **Kurs über 21-EMA / 50-SMA / 200-SMA** | Zeigt, ob der letzte bewertete Schlusskurs über dem jeweiligen gleitenden Durchschnitt lag. Die Anzeige beschreibt nur die Lage zum Stichtag. |
| **EPS-Wachstum letzte 3 Quartale** | Veränderung des Gewinns je Aktie in den letzten drei gemeldeten Quartalen gegenüber dem jeweils gleichen Vorjahresquartal. |
| **EPS-Wachstum letzte 3 Jahre** | Veränderung des jährlichen Gewinns je Aktie gegenüber dem Vorjahr für die angezeigten Jahre. Abweichende Geschäftsjahre und Datenlücken beachten. |
| **Umsatzwachstum** | Veränderung des Unternehmensumsatzes gegenüber dem entsprechenden Vorjahresquartal oder Vorjahr. Es zeigt Wachstum, sagt allein aber nichts über Gewinn oder Bewertung aus. |
| **EPS-/Umsatzbeschleunigung** | Zeigt, ob die ausgewiesene Wachstumsrate in den jüngsten Perioden zunimmt. Die Kennzeichnung folgt den vorhandenen Perioden und verfügbaren Unternehmensdaten. |
| **Earnings in HT** | Erwartete Zahl der Handelstage bis zum nächsten gemeldeten oder geschätzten Quartalstermin. Anbieterangaben können sich ändern; „kein Termin“ ist keine Bestätigung, dass kein Bericht ansteht. |
| **Datenstand / eingeschränkt / veraltet** | Nennt, auf welchen Stichtag sich eine Bewertung bezieht und ob erwartete Daten fehlen oder älter sind. Bei eingeschränkter Datenbasis die Kennzahl vorsichtig interpretieren. |
| **CMF – Chaikin Money Flow** | Technischer Indikator, der Kurslage innerhalb der Tageshandelsspanne mit dem Handelsvolumen verbindet. Positive Werte deuten auf stärkeren Kauf-, negative auf stärkeren Verkaufsdruck im betrachteten Zeitraum hin. |
| **3M / 6M / 12M Return** | Kursrendite der Aktie über drei, sechs beziehungsweise zwölf Monate. „6M vs SPY“ zeigt die Differenz zur Kursrendite des S&P-500-Fonds SPY im gleichen Zeitraum. |
| **Excess Return / Überrendite** | Rendite einer Aktie oder Branche abzüglich der Rendite des gewählten Vergleichsmaßstabs im gleichen Zeitraum. Ein positiver Wert bedeutet, dass sie den Vergleich übertroffen hat. |
| **RS-Linie / RS High** | RS-Linie stellt die Kursentwicklung der Aktie relativ zu einem Vergleichswert dar. Ein neues RS-Hoch bedeutet, dass die Aktie relativ zum Vergleich besonders stark ist, auch wenn ihr eigener Kurs nicht zwingend ein neues Hoch erreicht. |
| **New High / Near High / Off High** | Einordnung, ob die RS-Linie ein neues 52-Wochen-Hoch erreicht, nahe daran liegt oder weiter darunter steht. Das bezieht sich auf relative Stärke, nicht auf den Aktienkurs allein. |
| **EPS 4Q Summe / Trailing EPS** | Gewinn je Aktie aus den letzten vier gemeldeten Quartalen zusammen. Dieser rückblickende Wert kann von einer Prognose für künftige Gewinne abweichen. |
| **Gewinnmarge / Profit Margin** | Anteil des Umsatzes, der nach den in der Datenquelle erfassten Aufwendungen als Gewinn verbleibt. Eine höhere Marge bedeutet nicht automatisch höhere Qualität; Branchen sind unterschiedlich. |
| **Geschäftsjahr / Fiscal Period** | Zeitraum, auf den sich die Unternehmensmeldung bezieht. Geschäftsjahre müssen nicht dem Kalenderjahr entsprechen; der Datenstichtag ist daher wichtig. |
| **Earnings-Risiko** | Hinweis, dass ein erwarteter Quartalsbericht in zeitlicher Nähe liegt. Kurse können nach der Veröffentlichung stark reagieren; der Kalendertermin kann sich ändern. |
| **13F-Halter / Holder Count** | Zahl der berichtspflichtigen Institutionen, die eine Aktie in ihren verzögerten 13F-Meldungen halten. Veränderungen spiegeln nur die erfassten Meldungen wider und sind kein vollständiges Bild aller Anleger. |
| **13F-Marktwert / Aktienzahl** | Summe der gemeldeten Marktwerte beziehungsweise Stückzahlen für die Aktie in der ausgewählten Berichtsperiode. Der Marktwert hängt auch vom Aktienkurs ab; sein Anstieg beweist daher keine Zukäufe. Vorläufige, unvollständige Perioden werden separat angezeigt. |

## Depot- und Risikokennzahlen

| Anzeige | Tooltip-Text |
|---|---|
| **Stop-Abdeckung** | Anteil der offenen Positionen mit hinterlegtem Stopkurs. Ein Stop kann Ausführungslücken und Verluste über dem geplanten Niveau nicht ausschließen. |
| **Positionen zu prüfen** | Zahl der offenen Positionen, bei denen das Dashboard eine Prüfung markiert hat. Der Hinweis ist keine automatische Verkaufsanweisung. |
| **Positionsgewicht** | Anteil einer einzelnen Position am aktuellen Gesamtwert des Depots. Ein höheres Gewicht bedeutet stärkeren Einfluss dieser Aktie auf das Depot. |
| **Gewinn/Verlust zum Vortagsschluss** | Summe der Kursveränderungen der heute offenen Stückzahlen gegenüber dem vorherigen Börsenschluss. Cash, zwischenzeitliche Käufe und Verkäufe sowie historische Wechselkursänderungen sind nicht enthalten. Es ist deshalb kein vollständiges Tagesergebnis des Depots. |
| **Zeitgewichtete Rendite (TWR)** | Depotentwicklung im Zeitraum ohne Verzerrung durch Ein- und Auszahlungen. Sie misst die Anlageleistung, nicht den persönlichen Geldbetrag, den du verdient hast. |
| **Persönliche Rendite (XIRR)** | Annualisierte Rendite unter Berücksichtigung deiner Ein- und Auszahlungen und ihrer Zeitpunkte. Bei kurzem Auswertungszeitraum kann die Hochrechnung stark ausschlagen. |
| **Ergebnis nach externen Cashflows** | Veränderung des Depotwerts im Zeitraum, bereinigt um externe Ein- und Auszahlungen. Erfasste Gebühren und Steuern werden berücksichtigt. |
| **Einzahlungen minus Auszahlungen** | Saldo deiner externen Geldbewegungen im ausgewählten Zeitraum. Ein positiver Betrag bedeutet, dass mehr eingezahlt als ausgezahlt wurde. |
| **Vergleichsmaßstab / Benchmark** | Index oder Fonds, mit dem die Depotentwicklung für denselben Zeitraum verglichen wird. Eine ausgewiesene Kursrendite kann Ausschüttungen auslassen. |
| **Größter Rückgang / Drawdown** | Größter prozentualer Rückgang von einem Depothoch zu einem späteren Tief im gewählten Zeitraum. Bei lückenhaften Bewertungen ist der tatsächlich mögliche Rückgang eventuell größer. |
| **Stärke nach Kauf** | Kursentwicklung seit dem erfassten Kauf über den angegebenen Zeitraum. Das Dashboard ordnet sie nach seinen Statusregeln ein; Gebühren und Steuern können abweichen. |

## Marktbreite und Tiefenanalyse

| Anzeige | Tooltip-Text |
|---|---|
| **Deemer Ratio** | Verhältnis der Summe steigender Aktien zur Summe fallender Aktien über zehn Handelstage. Im Dashboard dient Advancer/Decliner als Ersatzmaß für Volumenbreite. Ab 1,97 markiert die Regel einen möglichen „Breakaway“-Breitenschub; das ist ein historischer Signalwert, keine Garantie für weitere Kursgewinne. |
| **Breakaway-Breitenschub** | Sehr kräftiger, breit getragener Aufwärtsimpuls. In dieser Tiefenanalyse wird er angezeigt, wenn die Deemer Ratio mindestens 1,97 erreicht. |
| **McClellan Oscillator / McClellan** | Differenz zwischen dem 19- und 39-Tage-EMA der bereinigten Nettobreite: 1.000 × (steigende minus fallende Aktien) / (steigende plus fallende Aktien). Über null ist das kurzfristige Breitenmomentum stärker als das längerfristige. Die Zahl ist kein Prozentwert. |
| **A/D-Linie** | Laufende Summe aus steigenden minus fallenden Aktien. Steigt der Index auf ein neues Hoch, während die A/D-Linie nicht mitzieht, kann das auf eine schmalere Marktteilnahme hindeuten. |
| **Adv/Decl oder Advancer/Decliner** | Zahl der gestiegenen und gefallenen Aktien im erfassten Universum für den angezeigten Zeitraum. Das Verhältnis zeigt, ob an diesem Tag mehr Aktien stiegen oder fielen. |
| **A/D-Verhältnis** | Zahl der Advancer geteilt durch die Zahl der Decliner, je nach Anzeige für einen oder mehrere Handelstage. Über 1 bedeutet mehr steigende als fallende Aktien. |
| **NH/NL Ratio** | Zahl neuer Hochs geteilt durch neue Tiefs im betrachteten Universum. Über 1 gibt es mehr neue Hochs als neue Tiefs. Sind keine neuen Tiefs vorhanden, kann das Verhältnis fehlen oder als Zähler/Nenner erscheinen. |
| **Neue Hochs / Neue Tiefs (52W Proxy)** | Zahl der Aktien, die im erfassten Zeitraum ein neues Hoch beziehungsweise Tief erreichen. „Proxy“ weist darauf hin, dass die Erkennung aus den verfügbaren Kursdaten abgeleitet ist und nicht zwingend einem externen Anbieter entspricht. |
| **% > 20-SMA / 50-SMA / 200-SMA** | Anteil der bewertbaren Aktien, deren Schlusskurs über dem jeweiligen Durchschnitt liegt. Die 20-SMA zeigt kurzfristige, die 50-SMA mittelfristige und die 200-SMA langfristige Marktteilnahme. Die Detailanalyse nutzt je nach Zeitraum eigene Einordnungsschwellen. |
| **Universe / Universum** | Menge der Aktien, die in die jeweilige Marktbreitenberechnung einbezogen werden. Ergebnisse gelten für dieses erfasste Aktienuniversum, nicht automatisch für den gesamten Markt. |
| **Universe-Abdeckung / Coverage** | Anteil der angeforderten Aktien, für die verwendbare Daten vorliegen. Eine niedrige Abdeckung kann die Aussage der Marktbreitenwerte einschränken. |
| **50-SMA-Basis / 200-SMA-Basis** | Zahl der Aktien mit ausreichend langer Kurshistorie, um den jeweiligen Durchschnitt zuverlässig zu berechnen. Das ist die mögliche Berechnungsbasis, nicht der Anteil der Aktien über dem Durchschnitt. |
| **Gültige Titel** | Zahl der Aktien, die für eine bestimmte Kennzahl am Stichtag genügend Daten haben. Sie kann kleiner sein als das geladene Universum. |
| **Breitenschub in den letzten 20 Tagen** | Hinweis, dass mindestens einmal in den vergangenen 20 Handelstagen die Deemer Ratio über 1,97 lag. Der Hinweis bleibt historisch bestehen, auch wenn der aktuelle Tageswert niedriger ist. |
| **Index/A-D-Divergenz** | Der Index erreicht oder nähert sich einem vorherigen Hoch, während die A/D-Linie ihr vorheriges Hoch nicht bestätigt. Das kann auf geringere Marktteilnahme hindeuten. Vergleichsfenster und Bestätigungsdauer unterscheiden sich zwischen Tiefenanalyse und Kontextscore. |

## Frühwarnzeichen und Marktsignale

| Anzeige | Tooltip-Text |
|---|---|
| **Bärische Intraday-Umkehrungen (10T)** | Tage, an denen der Index über dem Vortagsschluss eröffnet und unter seiner Eröffnung schließt. Gezählt wird über zehn Handelstage; ab drei Tagen wird die Marktprüfung aktiv. Der Schluss muss dabei nicht unter dem Vortagsschluss liegen. |
| **Positive Intraday-Umkehrung** | Ein Tag, an dem der Index unter dem vorherigen Schlusskurs eröffnet und über seinem Eröffnungskurs schließt. Das kann auf zurückkehrende Nachfrage im Tagesverlauf hindeuten. |
| **Closing Range** | Position des Schlusskurses in der Tageskursspanne: (Schluss − Tief) / (Hoch − Tief). 0 % liegt am Tagestief, 100 % am Tageshoch. Bei identischem Hoch und Tief setzt die Berechnung 50 % an. |
| **Closing-Range-Häufung / schwache Closing Range** | Anzahl der Schlüsse unterhalb der 25-%-Marke der jeweiligen Tageskursspanne in den letzten fünf Handelstagen. Ab drei solchen Tagen wird die Marktprüfung aktiv. Das beschreibt die Lage zum Tageshoch und -tief, nicht die Veränderung zum Vortag. |
| **Stau-Tag / Stau-Tage (10T)** | In der Marktampel ein Tag mit 0 bis unter 0,5 % Kursplus, mindestens 95 % des Vortagsvolumens und Schluss in der unteren Hälfte der Tagesspanne. Ab drei solcher Tage in zehn Sitzungen warnt die Marktprüfung. Aktienbewertung und Verkaufsstrategien verwenden eigene Stau-Regeln. |
| **Erholungsquote >=50%** | Wenn ein relevanter Rückgang vom Hoch vorliegt, misst die Quote, welcher Anteil dieses Rückgangs vom Tief wieder aufgeholt wurde. Die Prüfung wird erst bei einem Rückgang von mehr als 5 % relevant; eine Rückeroberung von mindestens der Hälfte gilt in dieser Regel als ausreichende Erholung. |
| **Distributionstage (25T)** | Zählt aktive Rückgangstage mit erhöhtem Volumen im rollierenden 25-Handelstage-Fenster. In der angezeigten Marktprüfung gilt eine Häufung ab vier Tagen als Warnsignal. Zählregel und mögliche Abschwächung älterer Tage sind dashboard-spezifisch. |
| **Mehr Verlust- als Gewinntage** | Vergleicht die Zahl fallender und steigender Sitzungen im angegebenen Fenster, hier meist zehn Handelstage. Überwiegen Verlusttage, war die kurzfristige Kursentwicklung häufiger abwärts gerichtet. |
| **Volumen an Aufwärtstagen / nachlassendes Volumen** | Die Marktprüfung meldet einen über fünf Sitzungen gestiegenen Schlusskurs bei zugleich negativer mittlerer täglicher Volumenänderung. Trotz des Labels werden dabei nicht nur die einzelnen Aufwärtstage verglichen. |
| **Überdehnung über eine SMA oder EMA** | Zeigt, wie weit der Kurs über seinem gleitenden Durchschnitt liegt. Ein großer Abstand kann bedeuten, dass der Kurs zuletzt schneller gestiegen ist als sein mittlerer Trend. Die Warnschwelle ist eine Dashboard-Regel und kein verlässlicher Wendepunkt. |
| **Abstand zur 21-EMA in ATR** | Misst den Kursabstand zur 21-EMA in Einheiten der typischen Schwankungsbreite (ATR). So lässt sich der Abstand zwischen unterschiedlich stark schwankenden Indizes besser vergleichen. |
| **Kurs unter/über 21-EMA, 50-SMA oder 200-SMA** | Vergleicht den bestätigten Schlusskurs mit dem jeweiligen Durchschnitt. Unter einer Linie zeigt eine schwächere Lage zu diesem Durchschnitt; daraus folgt allein noch kein vollständiger Trendwechsel. |
| **Intermarket-Divergenz** | Die Markt-Warnprüfung vergleicht die Lage zum 20-Tage-Hoch: Mindestens ein Index liegt am Hoch, ein anderer mehr als 2 % darunter. Die separate Tagesanzeige nennt dagegen unterschiedliche Vorzeichen der Tagesrenditen Divergenz. |
| **Intermarket-Konvergenz / Gleichlauf** | Die Tagesanzeige bezeichnet gemeinsame Bewegungsrichtungen der Indizes als Gleichlauf. Die separate Prüfung „Intermarket-Konvergenz“ untersucht Unterschiede in den Abständen zu 20-Tage-Hochs; beide Anzeigen haben unterschiedliche Bezugsgrößen. |
| **Defensive Sektorrotation** | Zeigt, dass defensive Branchen wie Versorger oder Basiskonsumgüter die zyklischeren Gruppen übertreffen. Das kann auf vorsichtigere Positionierung am Markt hindeuten; die Gruppenauswahl und der Vergleichszeitraum stehen in der Detailansicht. |
| **Sektorrotation** | Beschreibt, welche Branchen relativ stärker oder schwächer werden. Ein Wechsel der führenden Branchen kann sich zeigen, auch wenn ein breiter Index kaum verändert ist. |
| **Swing-Struktur / höhere Hochs und Tiefs** | Fasst markante Zwischenhochs und Zwischentiefs zusammen. Höhere Hochs und höhere Tiefs sprechen für eine aufwärtsgerichtete Struktur; tiefere Hochs und Tiefs für eine abwärtsgerichtete. Wendepunkte werden erst nach bestätigter Kursbewegung eingeordnet. |
| **Akkumulationstag** | Aufwärtstag mit erhöhtem Handelsvolumen, der in der Dashboard-Regel als Hinweis auf stärkere Nachfrage gewertet wird. Die konkrete Erkennung richtet sich nach der angezeigten Regelvariante. |
| **Volatilitätsregime / Risk On / Risk Off** | Fasst die vom Dashboard erkannten Schwankungs- und Stressbedingungen zusammen. „Risk Off bestätigt“ bedeutet, dass die festgelegten VIX- und VXX-Kriterien zusammen erfüllt sind; es ist keine Vorhersage eines unmittelbar bevorstehenden Kurssturzes. |
| **Margin Debt** | Erfasst gemeldete Kredite, die Anleger für Wertpapierkäufe verwenden. Die Reihe erscheint verzögert und kann auf stärkere Hebelnutzung hinweisen; sie zeigt weder die aktuellen Positionen einzelner Anleger noch allein den nächsten Marktschritt. |
| **52W / 52-Wochen-Hoch-Abstand** | Abstand zum höchsten Kurs im angegebenen Rückblick, typischerweise 252 Handelstage. Einige Anzeigen zeigen einen negativen Abstand, andere einen positiven Rückgangsbetrag. Bei NH/NL-Altbeständen ist der volle 52-Wochen-Rückblick nicht gesichert. |

## Depotanalyse und Positionsrisiko

| Anzeige | Tooltip-Text |
|---|---|
| **Ergebnisbeitrag / Attribution** | Ordnet das Depotresultat den einzelnen Aktien, Wechselkursen, Kosten und Handelsentscheidungen zu. Der Beitrag erklärt die Vergangenheit im ausgewählten Zeitraum und ist keine Prognose. |
| **Simulation des heutigen Bestands** | Zeigt, wie sich die aktuell gehaltenen Positionen über den gewählten historischen Zeitraum entwickelt hätten. Das ist keine tatsächliche historische Depotperformance, weil frühere Käufe und Verkäufe nicht nachgebildet werden. |
| **Beitrag aus Ausführungen** | Berechnet Beiträge aus den erfassten Käufen und Verkäufen im ausgewählten Zeitraum. Lücken in Buchungen oder Kursdaten können die Abdeckung begrenzen. |
| **Kurseffekt** | Anteil des Ergebnisses, der aus Kursveränderungen der gehaltenen Wertpapiere stammt. |
| **FX / Wechselkurseffekt** | FX bedeutet Fremdwährung. Der Wechselkurseffekt zeigt, wie Währungsänderungen den Depotwert in der Basiswährung verändert haben. |
| **Handel & Wechselwirkung** | Zusammengefasster Ergebnisanteil aus Käufen, Verkäufen und Effekten, die sich nicht eindeutig nur Kurs, Währung oder Kosten zuordnen lassen. Die Aufteilung folgt dem angezeigten Berechnungsmodell. |
| **Abdeckung bewertbarer Instrumente** | Zahl der Depotwerte, für die im gewählten Zeitraum eine auswertbare Historie vorliegt, im Verhältnis zur Gesamtzahl. Fehlende Instrumente können die Summe unvollständig machen. |
| **Cashquote** | Anteil des verfügbaren Bargelds am Gesamtwert des Depots. Sie zeigt, wie viel Depotwert nicht in Wertpapieren investiert ist. |
| **Konzentration / größte fünf Positionen** | Anteil des Depotwerts, der auf die größten Positionen entfällt. Ein hoher Anteil bedeutet, dass wenige Aktien das Ergebnis stärker beeinflussen können. |
| **Sektor- / Branchengewicht** | Anteil des Depotwerts, der einem Sektor oder einer Branche zugeordnet ist. Branchenzuordnungen können je nach Datenquelle variieren. |
| **Korrelation** | Misst den linearen Gleichlauf der historischen Kursrenditen zweier Positionen. +1 bedeutet gleichgerichtete, -1 entgegengesetzte Renditebewegungen; 0 bedeutet keinen linearen Zusammenhang. Die Größe der Schwankungen kann trotzdem verschieden sein. |
| **Modelliertes Stopprisiko** | Geschätzter Depotverlust, falls die Position zum gesetzten Stopkurs bewertet wird. Kurslücken, Ausführungspreis, Gebühren und schnelle Märkte können das tatsächliche Ergebnis verändern. |
| **Earnings-Exposition** | Anteil des Depotwerts, dessen Aktien in einem festgelegten Zeitraum voraussichtlich Quartalszahlen melden. Termine können unsicher sein oder fehlen. |
| **Szenario / Sektorschock / Währungsschock** | Rechnet aus, wie sich das aktuelle Depot bei einer vom Nutzer vorgegebenen Kurs- oder Währungsänderung verändern könnte. Es ist eine vereinfachte Was-wäre-wenn-Rechnung, keine Prognose. |
| **Maximaler Verlust / Verlustbudget** | Betrag, den du für eine Position höchstens zu verlieren planst. Der Rechner leitet daraus anhand des Einstiegskurses und Stop-Abstands eine mögliche Stückzahl ab; tatsächliche Verluste können durch Kurslücken höher sein. |
| **Max. Verlust pro Aktie** | Differenz zwischen Einstiegspreis und Stoppreis je Aktie, in der gewählten Währung. Zusammen mit dem Verlustbudget begrenzt sie die rechnerische Stückzahl. |
| **Stoppabstand** | Abstand zwischen Einstiegskurs und Stopkurs, als Geldbetrag oder Prozent. Ein größerer Abstand senkt bei gleichem Verlustbudget die rechnerisch mögliche Stückzahl. |
| **Risikobeitrag** | Im Dashboard: Positionsanteil als Dezimalzahl × Beta-Balancer Score. Beispiel: 10 % Depotgewicht × Faktor 2 = 0,20. Das ist ein interner Risikowert und weder ein Verlustprozentsatz noch eine statistische Zerlegung des gesamten Depotrisikos. |
| **Beta-Balancer Score** | Interner Faktor: 60 % × Beta + 40 % × (ATR % der Aktie / ATR % des S&P 500). Ein höherer Faktor erlaubt bei gleichem Ziel-Risikobeitrag weniger Positionsgewicht. Der Faktor ist kein Score von 0 bis 100. |
| **Max. Positionsgewicht / Positionsgröße** | Rechnerische Obergrenze für den Depotanteil beziehungsweise Geldwert einer Position nach dem gewählten Risikomodell. Die tatsächliche Zuteilung bleibt eine eigene Entscheidung. |

## Trade-Journal und Handelsergebnisse

| Anzeige | Tooltip-Text |
|---|---|
| **Geschlossene Trades** | Zahl der vollständig erfassten Kauf-Verkauf-Zyklen in der ausgewählten Auswertung. Unvollständige Zyklen werden nicht als abgeschlossenes Ergebnis gezählt. |
| **Trefferquote** | Anteil der geschlossenen Trades mit positivem Nettoergebnis an allen auswertbaren geschlossenen Trades. Sie sagt nicht, wie groß Gewinne und Verluste jeweils waren. |
| **Profit Factor** | Summe positiver Nettoergebnisse geteilt durch den absoluten Betrag der Summe negativer Nettoergebnisse, jeweils in derselben Währung. Über 1 überwiegen die Gewinne. Ohne Verlusttrade zeigt das Dashboard keinen berechenbaren Wert statt einer garantierten Erfolgsbewertung. |
| **Durchschnittsgewinn / Durchschnittsverlust** | Durchschnittliches Ergebnis der Gewinner beziehungsweise Verlierer im ausgewählten Zeitraum und in der angezeigten Währung. Einzelne große Trades können den Durchschnitt stark beeinflussen. |
| **R / Durchschnitt in R** | R ist das ursprünglich geplante Verlustrisiko eines Trades bis zum Stop. +1R bedeutet Gewinn in Höhe dieses geplanten Risikos, -1R Verlust in gleicher Höhe. „Durchschnitt in R“ vergleicht Ergebnisse unabhängig von der eingesetzten Geldsumme; er wird nur berechnet, wenn das ursprüngliche Risiko bekannt ist. |
| **Nettoergebnis** | Ergebnis der vollständig erfassten Positionszyklen nach den im Journal berücksichtigten Kosten. Bei Auswertung nach Währung werden Beträge getrennt dargestellt. |
| **Realisierte Rendite** | Prozentuale Veränderung des tatsächlich geschlossenen Trades vom Einstand bis zum Verkauf. Sie unterscheidet sich von der aktuellen, noch nicht realisierten Veränderung offener Positionen. |
| **P&L – Profit and Loss** | Gewinn oder Verlust. Im Journal kann P&L einen Geldbetrag oder eine prozentuale Veränderung bezeichnen; Zeitraum und Bezugswert stehen beim jeweiligen Feld. |
| **Stop-Abweichung** | Vergleich des tatsächlichen Verkaufspreises mit dem zuvor dokumentierten Stopkurs. Eine Abweichung kann durch Entscheidung, Ausführung oder Kurslücke entstehen. |
| **Stopp-Abstand** | Prozentualer Abstand des eingetragenen Stopkurses zum Einstiegspreis. Er beschreibt das geplante Risiko pro Aktie, nicht den sicheren Maximalverlust. |
| **Haltedauer** | Zeit zwischen dem dokumentierten Kauf und Verkauf. Je nach Anzeige wird sie in Kalender- oder Handelstagen angegeben. |
| **Ø R / Anzahl** | Durchschnittliches Ergebnis in R und Zahl der Trades, für die ein ursprüngliches Risiko dokumentiert war. Eine kleine Anzahl macht den Durchschnitt wenig belastbar. |

## Chartmuster und Mustermetriken

| Anzeige | Tooltip-Text |
|---|---|
| **Cup with Handle** | Chartformation mit einer gerundeten Bodenbildung („Cup“) und einem kleineren Rücksetzer am rechten Rand („Handle“). Das Muster ist eine Formbeschreibung und kein Beleg für einen erfolgreichen Ausbruch. |
| **Cup without Handle** | Gerundete Bodenbildung ohne separat erkanntes kleines Rücksetzer-Feld am rechten Rand. Die Erkennung hängt von den gespeicherten Formparametern ab. |
| **Double Bottom** | Zwei markante Tiefpunkte mit einer Erholung dazwischen. Das Muster beschreibt einen möglichen Bodenbildungsversuch; die Erkennung bestätigt keinen späteren Kursanstieg. |
| **High Tight Flag** | Sehr starker vorheriger Anstieg („Flaggenmast“) gefolgt von einer vergleichsweise engen Konsolidierung („Flagge“). Eine seltene, volatile Formation; die automatische Erkennung ist keine Empfehlung. |
| **Box** | Seitwärts laufende Kurszone zwischen einer oberen und unteren Begrenzung. Ein Ausbruch liegt erst vor, wenn die jeweiligen Musterregeln erfüllt sind. |
| **Pivot** | Preisniveau, an dessen Überschreiten ein Muster nach der hinterlegten Regel als Ausbruch gelten kann. Ein Pivot ist kein garantiertes Unterstützungs- oder Kurszielniveau. |
| **Mustertiefe** | Prozentualer Abstand zwischen dem vom Algorithmus gewählten Ausgangshoch und dem tiefsten Tagestief der Formation. Bei Mustern mit vorausgehendem Anstieg kann die Hochreferenz vor dem angezeigten Beginn der Basis liegen. |
| **Muster-Dauer** | Kalendertage zwischen Beginn und Ende der erkannten Basis einschließlich beider Tage. Die Mindest- und Höchstdauern in den Musterregeln können dagegen in Wochen oder Handelstagen angegeben sein. |
| **Volumenverhältnis** | In der Chartmusteranalyse: mittleres Volumen eines späteren Musterabschnitts geteilt durch das mittlere Volumen des Vergleichsabschnitts. Die Abschnitte hängen vom Muster ab. 0,5 bedeutet halb so viel Volumen und deutet auf abnehmende Handelsaktivität in der Basis hin. |
| **Ausbruchsvolumen** | Volumen am erkannten Ausbruchstag geteilt durch das mittlere Tagesvolumen der 50 vorherigen Handelstage. 1,5× bedeutet 50 % mehr Volumen. Bei fehlenden Daten bleibt die Volumenbestätigung offen. |
| **Basis erkannt / Ausbruch mit Volumen / ohne Volumenbestätigung** | Status des Musters nach den hinterlegten Regeln. „Basis erkannt“ bedeutet noch keinen Ausbruch; ein Ausbruch ohne Volumenbestätigung erfüllt nicht das Volumenkriterium. |
| **Muster ungültig / abgelaufen** | „Ungültig“ bedeutet, dass ein Musterkriterium verletzt wurde. „Abgelaufen“ bedeutet, dass innerhalb des vorgesehenen Zeitfensters kein regelkonformer Ausbruch erfolgte. |

## Häufige Zeit- und Vergleichskürzel

| Kürzel | Tooltip-Text |
|---|---|
| **1D / 1W / 1M / 3M / 6M / 12M** | Zeitraum von einem Tag, einer Woche, einem, drei, sechs oder zwölf Monaten. Bei Börsenwerten orientiert sich die Berechnung an verfügbaren Handelstagen. |
| **5D / 10T / 20T / 25T** | In Kursrückblicken stehen D und T meist für Handelstage. Bei Branchenrangänderungen Δ5D/Δ20D werden fünf beziehungsweise 20 gespeicherte Stände verglichen; diese können bei Datenlücken weiter auseinanderliegen. |
| **Δ / Pp.** | Δ bedeutet Veränderung. „Pp.“ steht für Prozentpunkte: Der Abstand zwischen 10 % und 12 % beträgt 2 Prozentpunkte, nicht 2 %. |

## System- und Datenbegriffe

| Begriff | Tooltip-Text |
|---|---|
| **Datenabdeckung / Coverage** | Anteil der erwarteten Werte, die mit verwertbaren Daten vorliegen. Eine hohe Abdeckung verbessert die Grundlage, garantiert aber keine Fehlerfreiheit. |
| **Stale / veraltet** | Der gespeicherte Datenstand ist älter als erwartet. Ein veralteter Wert kann weiterhin angezeigt werden, ist aber nicht als aktueller Marktstand zu verstehen. |
| **Snapshot** | Gespeicherte Momentaufnahme der Daten und Bewertung zu einem bestimmten Zeitpunkt. Ein historischer Snapshot kann von der heutigen Bewertung abweichen. |
| **Cache** | Zwischengespeicherte Daten, die schneller angezeigt werden können. Der angezeigte Zeitstempel zeigt, wie aktuell dieser Stand ist. |

## Weitere Kennzahlen aus Aktienvergleich und Depot

| Anzeige | Tooltip-Text |
|---|---|
| **Perzentil** | Gibt an, wie viel Prozent der verglichenen Aktien einen niedrigeren RS-Wert haben. Ein Perzentil von 90 bedeutet ungefähr stärker als 90 % der Aktien in diesem Vergleichsuniversum. |
| **Dynamikscore** | Teilwert der Tagesauswahl, der kurzfristige Kurs- und Trendsignale zusammenfasst. Er ist nur im Verhältnis zu den übrigen Score-Bausteinen und zur aktuellen Auswahl zu lesen. |
| **Score / Punkte von 100** | Gewichtete Zusammenfassung ausgewählter Kriterien. Die Zahl misst, wie gut die Aktie die hinterlegten Regeln erfüllt; sie ist keine Wahrscheinlichkeit und kein Kursziel. |
| **EPS-/Umsatz-Divergenz (Pp.)** | Abstand zwischen dem EPS-Wachstum und dem Umsatzwachstum in Prozentpunkten. Eine große Abweichung bedeutet, dass Gewinn je Aktie und Umsatz unterschiedlich schnell wachsen; sie erklärt nicht allein den Grund dafür. |
| **After Market / After Hours** | Handel nach dem regulären US-Handelsschluss. Die Prozentanzeige vergleicht den nachbörslichen Kurs mit dem regulären Schlusskurs. Geringere Liquidität kann stärkere Ausschläge und größere Handelsspannen verursachen. |
| **Risikobeitrag-Limit** | Grenze des vom Rechner erlaubten Positionsgewichts, abgeleitet aus dem Ziel-Risikobeitrag und dem Beta-Balancer Score. Fehlen notwendige Kennzahlen, kann das Limit nicht sinnvoll berechnet werden. |
| **Risikobudget pro Position** | Geplanter maximaler Geldverlust für eine einzelne Position, berechnet aus Depotwert und gewähltem Risikoprozentsatz. Er setzt voraus, dass der Stop ungefähr zum geplanten Kurs ausgeführt wird. |
| **Beobachteter Drawdown** | Größter Rückgang, der in den tatsächlich vorhandenen Bewertungen sichtbar ist. Bei fehlenden Bewertungstagen kann zwischen Hoch und Tief ein größerer Rückgang verborgen sein. |

## Verkaufsregeln und Positionsüberwachung

| Begriff | Tooltip-Text |
|---|---|
| **Tranche** | Teil einer Position, der in mehreren Schritten gekauft oder verkauft wird. Prozentangaben beziehen sich auf die Ausgangsposition oder den jeweils genannten Restbestand. |
| **Nothalt** | Regel für einen besonders starken Verlust oder einen schwerwiegenden Bruch der festgelegten Risikogrenze. Sie kann einen vollständigen Ausstieg auslösen; maßgeblich ist die konfigurierte Regel. |
| **Offensives / defensives Verkaufen** | Offensive Regeln sichern häufig Gewinne bei Stärke oder Überdehnung; defensive Regeln reagieren auf Schwäche und Trendbrüche. Welche Signale aktiv sind, hängt von der gespeicherten Strategie ab. |
| **Reclaim / Rückeroberung** | Kurs kehrt nach einem Bruch wieder über ein zuvor unterschrittenes Niveau zurück, etwa über einen gleitenden Durchschnitt. Die Regel kann eine Erholung bestätigen, löst aber nicht automatisch einen Kauf aus. |
| **Peak-Rückgang / Drawdown vom Hoch** | Prozentualer Rückgang vom zuvor erreichten Hoch bis zum aktuellen Kurs. Ein Peak-Drawdown misst den Rückfall nach einer Stärkephase und ist nicht dasselbe wie der Verlust seit dem Kauf. |
| **RS-Linien-Verkaufsstufen (Quick / Quicksand / Grateful Dead)** | Benannte Stufen einer konfigurierten Verkaufsregel anhand der relativen Stärke zur 21-, 34- und 50-EMA. Die Namen bezeichnen Regelstufen, keine allgemein gültigen Börsenbegriffe; die hinterlegten Prozentanteile bestimmen den geplanten Teilverkauf. |
| **Positionsmonitor-Schwelle in ATR** | Abstand einer Kursbewegung zur typischen Schwankungsbreite der Aktie. Eine Schwelle von beispielsweise 1,5 ATR bedeutet, dass die Bewegung 1,5-mal so groß ist wie die gemessene typische Schwankung. |
| **Kaufpreis-Rückfall / Stop-Abweichung** | Ein Kaufpreis-Rückfall bedeutet, dass der Kurs nach einer Erholung wieder unter den Einstieg fällt. Die Stop-Abweichung ist eine andere Größe: Sie vergleicht den tatsächlichen Verkaufspreis mit dem beim Kauf dokumentierten Stopkurs. |

## Aktienbewertung und Kriterienbegriffe

| Begriff | Tooltip-Text |
|---|---|
| **Technical / Fundamental / Moving Average / Chart** | Namen der Teilbewertungen: technische Kurs- und Volumensignale, Unternehmensdaten, gleitende Durchschnitte beziehungsweise Chartverhalten. Jede Teilbewertung besteht aus mehreren gewichteten Kriterien. |
| **Eligibility** | Prüft, ob eine Aktie die formalen Voraussetzungen für ein bestimmtes Setup erfüllt. „Geeignet“ heißt nicht, dass ein Einstiegssignal vorliegt. |
| **Natural Reaction** | In der Aktienbewertung: Rückgang von 8 bis 12 % vom jüngsten 20-Tage-Hoch bei Schluss über der 50-SMA und Tagesvolumen unter dem 50-Tage-Mittel. Das Setup beschreibt die beobachtete Korrektur und erhält keine eigenen Chartpunkte. |
| **Akkumulation / Distribution (Aktienrating)** | Beschreibt, ob Kurs- und Volumenverhalten eher auf Kaufdruck (Akkumulation) oder Verkaufsdruck (Distribution) hindeutet. Die Einstufung folgt den gespeicherten Bewertungsregeln. |
| **Datenqualität / Datenabdeckung** | Zeigt, ob für die Bewertung aktuelle, vollständige und ausreichend lange Kurs- oder Fundamentaldaten vorliegen. Ein Score mit Datenlücken kann nur eingeschränkt vergleichbar sein. |

## Handels- und Zeitangaben

| Begriff | Tooltip-Text |
|---|---|
| **Sitzung** | Eine Börsensitzung ist ein Handelstag an der jeweiligen Börse. Angaben wie „21 Sitzungen“ zählen Börsentage und nicht Kalendertage. |
| **Basiswährung** | Währung, in der der Gesamtwert und das Ergebnis des Depots dargestellt werden. Wertpapiere in anderen Währungen werden dafür umgerechnet. |
| **Prozentuale Rendite vs. Prozentpunkte** | Prozent beschreibt eine relative Veränderung. Prozentpunkte beschreiben den Abstand zwischen zwei Prozentwerten, etwa zwischen 8 % und 10 %. |
| **Kursrendite** | Veränderung des Börsenkurses ohne wiederangelegte Ausschüttungen wie Dividenden. Eine Gesamtrendite mit Ausschüttungen kann davon abweichen. |
| **Split** | Kapitalmaßnahme, bei der sich die Zahl der Aktien und der rechnerische Preis je Aktie im gleichen Verhältnis ändern. Der Depotwert ändert sich dadurch allein nicht. Historische Kurse müssen entsprechend angepasst sein. |
| **CSV** | Textdatei mit tabellarischen Daten, häufig für Depotbuchungen oder Exporte. Trennzeichen und Spaltenzuordnung müssen zum Importformat passen. |

## Einstiegspläne und Chance-Risiko-Rechnung

| Anzeige | Tooltip-Text |
|---|---|
| **Geplante Stückzahl** | Rechnerische Zahl der Aktien nach dem Risiko- und Cashlimit des Einstiegsplans. Der Stückzahlrechner im Depot zeigt zusätzlich getrennte Ergebnisse für Verlustbudget und Beta-Balancer; diese Anzeigen haben unterschiedliche Bezugsgrößen. |
| **Geplantes Verlustrisiko** | Geldbetrag und prozentualer Depotanteil, der zwischen Einstieg und geplantem Stop liegt. Tatsächlicher Verlust kann durch Kurslücken oder Ausführung zu einem anderen Preis abweichen. |
| **Depotrisiko nach Einstieg** | Geschätztes Stopprisiko des gesamten Depots, wenn die neue Position mit dem geplanten Stop hinzukommt. Es setzt voraus, dass Stops tatsächlich ausgeführt werden können. |
| **Benötigtes Cash** | Geldbetrag, der zum Kauf der geplanten Stückzahl zum angenommenen Einstiegskurs nötig wäre. Wechselkurs und verfügbare Liquidität können die mögliche Stückzahl begrenzen. |
| **Chance / Risiko** | Geplanter Kursgewinn bis zum Ziel geteilt durch den Kursverlust bis zum Stop. Bei Einstieg 100, Ziel 120 und Stop 90 beträgt das Verhältnis 2. Es berücksichtigt keine Eintrittswahrscheinlichkeit; Kosten und abweichende Ausführung können das Ergebnis verändern. |
| **Kursziel** | Vom Nutzer eingetragener Preis für die Szenariorechnung. Es ist eine Planannahme, keine Prognose. |
| **Kursalarm / RS-Alarm** | Benachrichtigung, wenn der Kurs oder das RS-Rating eine eingestellte Schwelle über- oder unterschreitet. Ein Alarm zeigt das Erreichen der Bedingung, nicht automatisch eine Handelsentscheidung. |

## Ergänzende Markt- und Volumenbegriffe

| Begriff | Tooltip-Text |
|---|---|
| **Up/Down Volume – Marktbreite** | Gesamtes Tagesvolumen der gestiegenen Aktien geteilt durch das der gefallenen Aktien im Universum. Über 1 entfällt mehr Volumen auf gestiegene Aktien. Das ist keine direkte Messung der Zahl von Käufern und Verkäufern. |
| **Up/Down Vol. Ratio – Einzelaktie** | Vergleicht bei einer Aktie das Handelsvolumen an Gewinn- und Verlusttagen über das angegebene Fenster. Anders als bei der Marktbreite werden Tage derselben Aktie verglichen. |
| **Dollar-Volumen / Liquidität** | In der Aktienbewertung: aktueller Kurs × durchschnittliche tägliche Stückzahl der letzten 20 Handelstage. Angezeigt in Millionen US-Dollar; ein Näherungswert für Handelsaktivität, keine Garantie für einen bestimmten Ausführungspreis. |
| **Volumen 50T / Volumenfaktor** | Tagesvolumen relativ zum 50-Tage-Durchschnitt. 1,2× bedeutet 20 % mehr gehandelte Aktien als im Vergleichsmittel. |
| **Russell vs. S&P / Relativ 20T** | Kursrendite des Russell 2000 über 20 Handelstage abzüglich der S&P-500-Rendite im gleichen Zeitraum. Positive Werte bedeuten stärkere Entwicklung der kleineren US-Unternehmen; die Differenz wird in Prozentpunkten gelesen. |
| **Rückenwind / Wachsam / Schutz (Equal Weight)** | Interne Breitenphase aus dem größeren Rückgang von RSP und QQEW gegenüber dem jeweils eigenen 252-Tage-Hoch: bis 4 % Rückenwind, über 4 bis 8 % wachsam, über 8 % Schutz. Ein Wechsel benötigt drei gemeinsame vollständige Sitzungen. |
| **FTD negiert / Intraday-Warnung** | Ein Schluss unter dem gespeicherten Startschuss-Tief negiert die FTD-Bestätigung. Eine Unterschreitung nur während des Tages ist eine separate Warnung. Das Ende des gesamten Rallyversuchs richtet sich zusätzlich nach seinen eigenen Regeln. |
| **Powertrend unter Druck / Erholung** | Zwischenzustand eines noch formal aktiven Powertrends nach Schwächesignalen. Die Rückkehr verlangt erneut alle vier Startbedingungen; der formale Powertrend endet erst bei 21-EMA unter 50-SMA. |
| **VIX Überdehnung** | VIX mehr als 20 % über seinem eigenen 10-Tage-SMA. Die Regel kennzeichnet einen starken Ausschlag gegenüber dem jüngsten Durchschnitt und sagt keine sofortige Beruhigung voraus. |
| **VXX Trend / Stressbestätigung / Entspannung** | Stressbestätigung bedeutet VXX über seiner steigenden 21-EMA. Entspannung bedeutet VXX unter seiner fallenden 21-EMA; die Richtung der EMA wird über fünf Sitzungen verglichen. |
| **Fragile Rally** | S&P-500-Vergleichswert steigt über fünf Sitzungen, während mindestens eines der hinterlegten VIX-/VXX-Warnmerkmale bestehen bleibt. Eine Kurserholung trifft damit auf erhöhte Schwankungssignale. |
| **Kurzer Volatilitätsschock** | Kombination aus VIX-Stress und fehlender VXX-Stressbestätigung. „Kurz“ ist der Name der Regelklasse und keine Vorhersage ihrer Dauer. |
| **Risk On / ruhig** | Kombination aus ruhigem VIX, VXX-Entspannung und positivem Fünf-Tage-Verlauf des S&P-Vergleichswerts. Die Einstufung beschreibt den gespeicherten Marktstand. |
| **Schlussqualität / Schlussposition** | Lage des Schlusskurses zwischen Tages- oder Wochenhoch und -tief. „Obere 40 %“ bedeutet oberhalb von 60 % der jeweiligen Spanne. Die Aktienanzeige kann den Mittelwert mehrerer Tage verwenden. |
| **Trendteilnahme / Breitenmomentum / Volumenbreite** | Trendteilnahme misst die Anteile von Aktien über ihren Durchschnitten, Breitenmomentum die Veränderung der A/D-Stärke und Volumenbreite die Verteilung des Handelsvolumens. Diese Bausteine beschreiben verschiedene Seiten der Marktteilnahme. |
| **Index / Marktbreite / Powertrend / Equal Weight / Volatilität – Kontextscores** | Fünf getrennte Informationsscores von 0 bis 100. Ein hoher Wert bedeutet günstigere Bedingungen im jeweiligen Themenbereich. Index und Powertrend beziehen sich auf den ausgewählten Index; andere Bausteine können US-weite Daten nutzen. |

## Weitere Chartsignale und Kriterien

| Begriff | Tooltip-Text |
|---|---|
| **Candlestick / Kerze / OHLCV** | Eine Kurskerze zeigt Eröffnung (Open), Tageshoch (High), Tagestief (Low) und Schluss (Close). Der Kerzenkörper reicht von Eröffnung bis Schluss, die Dochte bis Hoch und Tief. Volume ist die gehandelte Stückzahl. |
| **Bullisch / bärisch** | Bezeichnet eine auf steigende beziehungsweise fallende Kurse hindeutende Konstellation. Die Bezeichnung beschreibt die Interpretation eines Signals. |
| **Inside Day** | Tageshoch höchstens auf Vortageshoch und Tagestief mindestens auf Vortagestief. Die Tagesspanne liegt damit innerhalb der vorherigen Spanne und zeigt eine Konsolidierung. |
| **Positiver / bearisher Outside Day** | Tageshoch über dem Vortageshoch und Tagestief unter dem Vortagestief. Positiver oder negativer Schluss sowie zusätzliche Kerzenregeln bestimmen die Einordnung des Dashboards. |
| **Bullish / Bearish Engulfing** | Der aktuelle Kerzenkörper umschließt den Körper der vorherigen Kerze. Der Wechsel von einer fallenden zu einer steigenden Kerze heißt bullisch; umgekehrt bärisch. Die Dashboard-Erkennung prüft zusätzlich die Schlussposition. |
| **Upside Reversals** | In der Aktienbewertung: Eröffnung unter dem Vortagsschluss, Schluss über der Eröffnung und in der oberen Hälfte der Tagesspanne. Gezählt wird über das angezeigte Fenster. |
| **Bestätigte Downside Reversals** | Zunächst ein schwacher Umkehrtag mit höherem Hoch, fallendem Schluss und Schluss im unteren Drittel. Am Folgetag steigt das Tageshoch darüber und der Schluss liegt in den oberen 20 % seiner Spanne. Diese nachträgliche Erholung erklärt die positive Einordnung. |
| **Positive / negative Kurslücke (Gap)** | Eröffnung über dem vorherigen Tageshoch beziehungsweise unter dem vorherigen Tagestief. In der Aktienbewertung werden für die Signalwertung zusätzlich Schlussposition oder Volumen geprüft. |
| **Shake-out** | Kurs unterschreitet das Tief der vorherigen 20 Handelstage, schließt wieder darüber und in der oberen Tageshälfte. Das Dashboard wertet diese Rückeroberung als positives Signal. |
| **2,5-Tage-Korrektur** | Bezeichnung für genau zwei fallende Kerzen, gefolgt von einem Schluss in der oberen Hälfte des dritten Tages. Gemeint sind drei Tagessitzungen, keine wörtlich zweieinhalb Handelstage. |
| **Unterstützungswoche** | Wochenmuster mit Berührung oder Rückeroberung eines wichtigen Durchschnitts, Schluss in der oberen Wochenhälfte und bestätigendem Volumen. Die Detailregel unterscheidet unter anderem 50-Wochen- und 50-Tage-Linien. |
| **Verlustwochen / Verkaufsdruck in Verlustwochen (K35)** | Vergleicht den Wochenverlust mit der Schlussposition innerhalb der Wochenkursspanne. Ein Schluss nahe dem Wochenhoch wird günstiger bewertet als ein großer Verlust mit Schluss nahe dem Tief. |
| **Höhere Wochenhochs und -tiefs (K38)** | Jüngstes Wochenhoch und -tief liegen über denen der Vorwoche. Wochenrendite und Schlussposition bestimmen zusätzlich die Bewertung des Kriteriums. |
| **Beschleunigte Verluste** | Drei aufeinanderfolgende negative Tagesrenditen mit jeweils größerem Verlust; der letzte Rückgang beträgt mindestens 2 %. |
| **Leben über/unter den Durchschnitten / Persistenz** | Mehrere aufeinanderfolgende Schlusskurse oberhalb beziehungsweise unterhalb einer Durchschnittslinie. Beschreibt die Beständigkeit der Kurslage, nicht den bloßen Abstand zur Linie. |
| **Slope / Richtung der Durchschnitte** | Veränderung eines gleitenden Durchschnitts gegenüber seinem früheren Wert im angegebenen Fenster. Eine steigende Linie zeigt einen aufwärtsgerichteten Durchschnittstrend. |
| **RS-Führungsqualität (K4)** | Bewertet die RS-Linie anhand ihrer Lage zu Durchschnitten, ihrer Beständigkeit und ihrer Nähe zum eigenen Hoch. Die vollständigen Gewichte stehen bei „Bestandteile und Berechnung“. |
| **RS-Verbesserung und Beschleunigung (K13)** | Vergleicht die RS-Ratings über drei, sechs und zwölf Monate und deren Unterschiede. Ein hoher Wert kennzeichnet stärkere kurzfristige Führung im Verhältnis zu längeren Zeiträumen. |
| **Gewinn- und Umsatzwachstum im Einklang (K9)** | Vergleicht EPS- und Umsatzwachstum derselben Berichtsquartale. Wiederholt wachsender Gewinn bei sinkendem Umsatz begrenzt den Score und erzeugt einen Recherchehinweis. |
| **All-Time-High / ATH** | Höchster Kurs in der verfügbaren Historie. Fehlt ältere Historie, ist ein so bezeichneter Wert möglicherweise nur das Hoch des gespeicherten Zeitraums. |
| **Basisgewicht / effektives Gewicht / Beitrag** | Basisgewicht ist der vorgesehene Anteil eines Kriteriums, effektives Gewicht sein tatsächlich verwendeter Anteil nach Datenverfügbarkeit. Der Beitrag ist die daraus resultierende Punktzahl im übergeordneten Score. |
| **Formfehler / Bodenanteil / Zeitverhältnis / Randtoleranz** | Parameter der Cup-Erkennung: Formfehler begrenzt die Abweichung von der gesuchten Form, Bodenanteil verlangt einen ausreichend breiten Boden, Zeitverhältnis begrenzt ungleich lange Seiten und Randtoleranz den Abstand des rechten Rands vom Referenzhoch. |
| **Undercut / Unterschuss** | Beim Double Bottom reicht das zweite Tief unter das erste. Die Einstellung begrenzt, wie groß dieser Unterschuss im erkannten Muster sein darf. |
| **Volumen trocknet aus / Dry-up** | Das durchschnittliche Volumen im späteren Musterabschnitt liegt unter dem Vergleichsabschnitt. Der eingestellte maximale Volumenanteil bestimmt, welche Abnahme als ausreichend gilt. |
| **Historischer Kursabschnitt / begrenzte Kontinuität** | Das Muster stammt aus einem zusammenhängenden Teil der Historie. Bei Datenlücken oder problematischen Kursen wird die spätere Entwicklung nicht lückenlos weitergeprüft; der Status gilt nur für diesen Abschnitt. |

## Weitere Depot-, Branchen- und Verkaufsanzeigen

| Begriff | Tooltip-Text |
|---|---|
| **Depotwert / Positionswert / Einstand** | Positionswert ist Stückzahl × Kurs; der Depotwert berücksichtigt zusätzlich Cash und die Währungsumrechnung. Einstand bezeichnet den erfassten Kaufwert als Bezugsgröße für das Ergebnis seit Kauf. |
| **Unrealisiert** | Rechnerischer Gewinn oder Verlust der noch offenen Positionen gegenüber ihrem Einstand. Er verändert sich mit Kursen und gegebenenfalls Wechselkursen. |
| **Portfolio ATR** | Mit den Depotgewichten zusammengefasste ATR-Prozentwerte der Positionen. Dieser interne Näherungswert berücksichtigt keine Wechselwirkungen zwischen den Aktien und ist keine statistisch berechnete Gesamtschwankung des Depots. |
| **Portfolio Beta Balancer** | Summe der Risikobeiträge aller Positionen. Cash hat keinen eigenen Aktienbeitrag. Die Zahl ist weder ein Verlustprozentsatz noch das reine Beta des Depots. |
| **Branchenrotation / RS-Veränderung** | Das Diagramm zeigt den Branchen-RS auf der waagerechten Achse und dessen Veränderung über fünf oder 20 gespeicherte Stände auf der senkrechten Achse. Die Punktgröße steht für die Gruppengröße. RS-Veränderung und Rangänderung sind verschiedene Größen. |
| **Mitglieder / Issuer / Emittent / kleine Gruppe** | Mitglieder sind zugeordnete Aktien, Emittent ist das dahinterstehende Unternehmen. Eine zu kleine Zahl unabhängiger Emittenten oder zu wenig Historie kann ein offizielles Gruppenranking verhindern. |
| **Große Institutionen (13F)** | Zahl der gemeldeten Halter, deren Positionswert in dieser Aktie die konfigurierte Mindestgröße erreicht. Der Standard beträgt 10 Millionen US-Dollar; die Bezeichnung meint nicht das gesamte verwaltete Vermögen. |
| **Berichtsperiode / Einreichungsdatum / SEC geprüft** | Berichtsperiode bezeichnet den Stichtag der Bestände, Einreichungsdatum die Veröffentlichung der Meldung. „SEC geprüft“ nennt den letzten Datenabruf. Ein neuer Abruf macht alte Bestände nicht zu aktuellen Positionen. |
| **Gesundheit / Health Score** | Eigener Positionsscore des Verkaufsmonitors aus Ergebnis seit Kauf, Trend-, RS-, Volumen- und weiteren Merkmalen. Er unterscheidet sich vom allgemeinen Aktien-Gesamtscore; höher bedeutet günstigere Merkmale im Verkaufsmodell. |
| **Strategie-Ziel / Verkaufstranche** | Strategie-Ziel bezeichnet den durch die Regel gewünschten Verkaufsanteil. Bereits erfasste Teilverkäufe werden berücksichtigt, bevor eine weitere ausführbare Tranche angezeigt wird. Die Bezugsposition steht bei der Strategie. |
| **In Bestätigung / scharf / zurückgestellt** | In Bestätigung bedeutet, dass ein Signal noch die erforderliche Dauer erreichen muss. Scharf bedeutet regeltechnisch bestätigt. Zurückgestellt verschiebt die Meldung; Datenqualität und Bewertungsstand bleiben zusätzlich für die Anzeige maßgeblich. |
| **Kauftagstief / MA-Bruch** | Kauftagstief ist der tiefste Kurs am erfassten Einstiegstag. MA-Bruch bezeichnet eine regelabhängige Unterschreitung einer Durchschnittslinie; Schlusskurs, Bestätigungstage und Rückeroberung bestimmen die konkrete Reaktion. |
| **Scharfer Einbruch / größter Anstieg / Worst Loss** | Verkaufsmerkmale für außergewöhnlich große Kursbewegungen im angegebenen Vergleichsfenster. Einheit, Mindesthistorie, Schwelle und mögliche Rückeroberungsfrist werden in den Einstellungen festgelegt. |

## Forschung, Datenherkunft und Betrieb

| Begriff | Tooltip-Text |
|---|---|
| **Basispunkte / bps / Kosten je Richtung** | Ein Basispunkt entspricht 0,01 %. Zehn Basispunkte sind 0,10 % des Handelswerts. „Je Richtung“ bedeutet, dass die simulierten Kosten beim Kauf und erneut beim Verkauf anfallen. |
| **Kohorte / Beobachtungen / Empfehlungstage** | Kohorte bezeichnet einen untersuchten Einstiegsfall, Beobachtungen die ausgewerteten Fälle und Empfehlungstage die Tage mit gespeicherter Auswahl. Wiederholte Empfehlungen derselben Aktie sind nicht automatisch unabhängige Fälle. |
| **Ø netto / Median / Gewinnquote** | Ø netto ist die mittlere Rendite nach Modellkosten. Median ist der mittlere Wert der sortierten Ergebnisse. Gewinnquote ist der Anteil positiver Ergebnisse; große Einzelverluste sind darin nicht nach ihrer Höhe erkennbar. |
| **Halten netto / SPY netto / Mehrertrag** | Vergleich des Regelergebnisses mit durchgehendem Halten der Aktie oder SPY nach den jeweiligen Modellkosten. Mehrertrag ist die Renditedifferenz in Prozentpunkten. |
| **Ø maximaler Rückgang** | Mittelwert der größten zwischenzeitlichen Rückgänge der untersuchten Fälle. Das ist weder der schlimmste Einzelfall noch der maximale Rückgang eines gemeinsam geführten Depots. |
| **Backtest / Stichprobe / Stichtag** | Historische Modellrechnung auf einer festgelegten Auswahl bis zu einem benannten Datum. Ergebnis und Vergleich gelten für diese Auswahl, Kostenannahmen und Datenbasis. |
| **Archiviert / rekonstruiert / teilweise vorhanden** | Archiviert bezeichnet damals gespeicherte Daten. Rekonstruiert bezeichnet später aus vorhandener Historie berechnete Werte. Teilweise vorhanden bedeutet, dass nur ein Teil der nötigen Informationen belegbar ist. |
| **Intraday / unbestätigter Tagesstand / bestätigt** | Intraday ist ein Zwischenstand des laufenden Tages. Ein angezeigter Schlusskurs kann noch vorläufig sein; erst ein als bestätigt gekennzeichneter Handelstag dient der abgeschlossenen Regelbewertung. |
| **Nicht bewertbar / neutral / nicht anwendbar** | Nicht bewertbar bedeutet fehlende Grundlage. Neutral ist eine regeltechnisch mittlere Einordnung. Nicht anwendbar bedeutet, dass das Kriterium im aktuellen Zustand nicht geprüft wird. Diese Zustände sind nicht gleichbedeutend. |
| **Smart Refresh / Job / Worker / Warteschlange** | Smart Refresh koordiniert Datenaktualisierungen. Ein Job ist ein einzelner Arbeitsauftrag, ein Worker führt ihn aus. In der Warteschlange wartet er auf Ausführung; ein abgeschlossener Job kann auch ohne neue Daten enden. |
| **Fortschritt / Heartbeat** | Fortschritt zeigt den gemeldeten Bearbeitungsstand, nicht die verbleibende Zeit. Heartbeat ist das letzte Lebenszeichen eines laufenden Auftrags; ein alter Zeitstempel kann auf eine Unterbrechung hinweisen. |
| **Cooldown / Ruhezeit / erneut scharfstellen** | Cooldown verhindert wiederholte Meldungen derselben Bedingung für einen Zeitraum. Ruhezeit begrenzt Meldungen nach Uhrzeit. Erneutes Scharfstellen erlaubt eine neue Meldung nach den geltenden Alarmregeln. |
| **Mapping / Override / Quelle** | Mapping ordnet etwa eine ISIN oder CUSIP einem Ticker zu. Override ist eine manuell festgelegte Zuordnung oder Einstellung. Quelle nennt den Anbieter beziehungsweise Bestand der verwendeten Daten. |
| **API / CSV / PDF** | API ist eine Datenschnittstelle, CSV eine tabellarische Textdatei, PDF ein Dokumentformat. Sie bezeichnen Übertragungs- und Ausgabewege, keine Qualitätsstufen von Börsendaten. |
| **SHA-256 / Prüfsumme / Algorithmusversion** | Eine Prüfsumme identifiziert einen konkreten Datei- oder Datenstand. Die Algorithmusversion bezeichnet die Berechnungsregeln. Gleiche Begriffe können bei verschiedenen Versionen unterschiedlich berechnet werden. |

## Zusätzliche Bezeichnungen aus den Detailansichten

| Begriff | Tooltip-Text |
|---|---|
| **Enge Konsolidierung** | Höchster und tiefster Kurs der letzten fünf Handelstage liegen weniger als 3 % des aktuellen Schlusskurses auseinander. Beschreibt eine enge Handelsspanne. |
| **Test der 21-EMA / Test der 50-SMA** | Das Tagestief liegt weniger als 0,5 % von der genannten Durchschnittslinie entfernt. Ein Test bedeutet Nähe zur Linie, keine bestätigte Unterstützung. |
| **5 positive Wochen in Folge** | Jeder der fünf jüngsten Wochenschlusskurse liegt über dem vorherigen Wochenschluss. Die Höhe der Wochengewinne wird dadurch nicht angegeben. |
| **Preisrückgänge bei niedrigem Vol.** | Mindestens drei Tagesverluste von jeweils mindestens 0,9 % in 15 Sitzungen bei weniger als 80 % des 50-Tage-Durchschnittsvolumens. Das Dashboard interpretiert sie als Rücksetzer mit relativ geringer Handelsaktivität. |
| **Preisrückgänge bei hohem Vol. / Preissteigerungen bei hohem Vol.** | Mindestens fünf entsprechende Tage in 15 Sitzungen mit mindestens 0,9 % Kursbewegung und Volumen über dem Vortag oder dem 50-Tage-Mittel. Die Richtung der Kursbewegung entscheidet über die Signalwertung. |
| **Mehr Gewinn- als Verlusttage mit hohem Vol. / Mehr Verlust- als Gewinntage mit hohem Vol.** | Vergleicht über 20 Sitzungen die Anzahl steigender und fallender Tage mit Volumen über dem 50-Tage-Durchschnitt. Gezählt werden Tage, nicht die Summe ihrer Kursgewinne oder Verluste. |
| **RS-Rating im Elite-Bereich / Schwaches RS-Rating** | Elite bezeichnet in der Aktienbewertung ein Rating ab 90, schwach ein Rating unter 70. Das sind Dashboard-Grenzen für die relative Rangposition. |
| **RS-Linie steigt / RS-Linie fällt** | Vergleicht den jüngsten Wert der relativen Stärke mit dem Wert vor fünf Wochen. Das ist keine Aussage, dass die Linie an jedem einzelnen Tag gestiegen oder gefallen wäre. |
| **RS-Linie über/unter 21-EMA oder 50-SMA** | Vergleicht die RS-Linie mit ihren eigenen Durchschnitten. Die Linie und die Durchschnitte des Aktienkurses sind getrennte Zeitreihen. |
| **RS-Repräsentant / Issuer-Repräsentant** | Ausgewählte Aktie, deren Kursentwicklung einen Emittenten im Branchen-RS vertritt. Andere Aktiengattungen desselben Unternehmens werden dadurch nicht als unabhängige Unternehmen mehrfach gewichtet. |
| **Fund. / Stock RS / MA** | Fund. steht für Fundamental-Score, Stock RS für das RS-Rating der Aktie, MA in den Bewertungsvergleichen für die Teilbewertung der gleitenden Durchschnitte. |
| **Earnings / Quartalszahlen** | Veröffentlichung von Unternehmenszahlen zu Gewinn, Umsatz und weiteren Geschäftsergebnissen. Der angezeigte Termin kann geschätzt oder vom Anbieter noch nicht bestätigt sein. |
| **Watchlist / Screening / Setup** | Watchlist ist eine Beobachtungsliste. Screening filtert Aktien nach Kriterien. Setup bezeichnet eine konkrete, regelabhängige Kurs- oder Einstiegskonstellation. |
| **Rot / Startschuss / frühe Bestätigung / Aufwärtstrend** | Aufeinander bezogene Zustände der Marktampel: Korrektur, frühes Erholungssignal, zusätzliche Bestätigung und strenger bestätigter Trend. Die aktiven Regeln und konkreten Übergangsbedingungen stehen in der Marktansicht. |
| **Rally unter Druck / Trend unter Druck** | Rückschlag nach einem Startschuss oder einer frühen Bestätigung beziehungsweise im bereits bestätigten Aufwärtstrend. Der Zustand allein ist nicht gleichbedeutend mit dem Ende des Rallyversuchs. |
| **S&P 500 / Nasdaq Composite / Russell 2000** | Unterschiedliche US-Aktienindizes: große US-Unternehmen, an der Nasdaq gelistete Aktien beziehungsweise kleinere US-Unternehmen. Der Nasdaq Composite ist nicht mit dem Nasdaq-100 gleichzusetzen. |
| **Schlusskurs / Tageshoch / Tagestief / Eröffnung** | Letzter regulärer Kurs beziehungsweise höchster, niedrigster und erster Kurs der jeweiligen Börsensitzung. Die Tagesänderung bezieht sich üblicherweise auf den vorherigen Schluss, nicht auf die Eröffnung. |
| **Treffer / Scan / Parameter** | Treffer ist eine Aktie oder Formation, die die eingestellten Filter erfüllt. Ein Scan prüft das Universum nach diesen Parametern. Die Trefferzahl ist keine Erfolgsquote. |
| **Dividende / Kapitalmaßnahme** | Eine Dividende ist eine Ausschüttung des Unternehmens. Kapitalmaßnahmen wie Splits verändern Stückzahl oder Kursbasis. Solche Ereignisse können die Vergleichbarkeit historischer Kurse beeinflussen. |

## Treiber und Warnungen der Aktienbewertung

| Begriff | Tooltip-Text |
|---|---|
| **Treiber** | Erfüllte Kriterien und positive Chartsignale, die die günstige Einordnung einer Aktie begründen. Die Karte zeigt eine Auswahl dieser Hinweise; sie ist keine vollständige Aufschlüsselung aller Score-Beiträge. |
| **Warnungen** | Nicht erfüllte Risiko- oder RS-Kriterien, negative Chartsignale sowie Hinweise auf fehlende Daten oder nahe Berichtstermine. Eine Warnung kann auf ein Kursrisiko oder auf eine eingeschränkte Datengrundlage hinweisen. |
| **Preis >= $15** | Die Kriterienprüfung verlangt einen Schlusskurs von mindestens 15 US-Dollar. Das ist ein festgelegter Mindestkurs der Auswahl und keine Aussage, ob die Aktie günstig bewertet ist. Fehlt der Kurs, lässt sich das Kriterium nicht bestätigen. |
| **RS-Bewertung >=80** | Das RS-Rating erreicht mindestens 80 auf der Skala von 1 bis 99. Die Aktie gehört damit ungefähr zum stärksten Fünftel des erfassten Universums. Das Rating beschreibt relative Kursstärke, nicht die Sicherheit eines Einstiegs. |
| **RS-Bewertung >=90** | Das RS-Rating erreicht mindestens 90 und liegt damit ungefähr im stärksten Zehntel des Vergleichsuniversums. Fehlt das Rating, ist das Kriterium nicht bewertbar. |
| **RS-Linie steigt über 13 Wochen** | Die RS-Linie liegt über ihrem Wert vor 65 Handelstagen, also ungefähr 13 Wochen. Die Aktie hat sich relativ zum Vergleichswert verbessert; sie muss nicht in jeder Woche oder absolut im Kurs gestiegen sein. |
| **RS-Linie steigt über 5 Wochen** | Die RS-Linie liegt über ihrem Wert vor 25 Handelstagen. Das zeigt eine Verbesserung relativ zum Vergleichswert über etwa fünf Wochen und keine durchgehend steigende Tagesfolge. |
| **RS-Linie nahe 52W-Hoch** | Die relative Stärke liegt nahe ihrem eigenen Hoch im betrachteten Rückblick. Gemeint ist die RS-Linie gegenüber dem Vergleichswert, nicht zwingend ein Hoch des Aktienkurses. |
| **Entfernung zum All-Time-High** | Prozentualer Abstand des Schlusskurses zum höchsten Tageshoch der verfügbaren Vorgeschichte. Die Kriterienprüfung gilt als erfüllt, wenn der Schluss dieses vorherige Hoch erreicht oder übersteigt. Eine begrenzte Historie kann das vermeintliche Allzeithoch einschränken. |
| **Entfernung zum 52-Wochen-Hoch** | Abstand des Schlusskurses zum höchsten Tageshoch der bis zu 252 vorherigen Handelstage. Das Kriterium ist beim Erreichen oder Überschreiten dieses Hochs erfüllt; bei kurzer Historie ist die volle 52-Wochen-Aussage eingeschränkt. |
| **Kurs über 200-SMA** | Der bewertete Schlusskurs liegt über dem Durchschnitt der letzten 200 Handelstage. Das beschreibt seine Lage zum langfristigen Durchschnitt und ist eines von mehreren Trendkriterien. |
| **Kurs über 50-SMA** | Der bewertete Schlusskurs liegt über seinem 50-Tage-Durchschnitt. Das beschreibt die mittelfristige Kurslage; ein einzelner Schluss darüber bestätigt noch keinen dauerhaft stabilen Trend. |
| **Kurs über 21-EMA** | Der bewertete Schlusskurs liegt über dem exponentiellen 21-Tage-Durchschnitt. Jüngere Kurse erhalten in dieser Linie mehr Gewicht. |
| **Kurs über 10-SMA** | Der bewertete Schlusskurs liegt über dem einfachen Durchschnitt der letzten zehn Handelstage. Das beschreibt die kurzfristige Kurslage. |
| **CMF Rating A oder B** | Die aus dem 20-Tage-Chaikin-Money-Flow abgeleitete Buchstabenwertung liegt bei A oder B: A ab +0,20, B ab +0,05 bis unter +0,20. Das Modell deutet dies als stärkeren Kaufdruck. Die Buchstaben sind keine unabhängige Analystenbewertung. |
| **Up/Down Vol. Ratio >=1.0** | Summe des Volumens an steigenden Tagen geteilt durch die Summe an fallenden Tagen über 50 Handelstage derselben Aktie. Ab 1,0 wurde mindestens so viel Volumen an Gewinn- wie an Verlusttagen gehandelt. Ohne Verlustvolumen bleibt der Quotient nicht bewertbar. |
| **EPS-Wachstum letzte 3 Quartale jeweils >=20% YoY** | In jedem der drei geprüften Quartale muss der Gewinn je Aktie gegenüber demselben Vorjahresquartal mindestens 20 % wachsen. Ein starker Durchschnitt allein reicht nicht; fehlende oder nicht vergleichbare Quartale begrenzen die Prüfung. |
| **EPS-Wachstum letzte 3 Jahre jeweils >=20% YoY** | Jedes der drei geprüften Geschäftsjahre muss mindestens 20 % Gewinnwachstum je Aktie gegenüber seinem Vorjahr aufweisen. Das Kriterium bewertet die einzelnen Jahre, nicht ihre durchschnittliche Wachstumsrate. |
| **Summe EPS letzte 4 Quartale > 0** | Der zusammengefasste Gewinn je Aktie der letzten vier gemeldeten Quartale ist positiv. Das bedeutet nicht, dass jedes einzelne Quartal profitabel war. |
| **Umsatz-Wachstum letzte 3 Quartale jeweils >=20% YoY** | Jedes der drei geprüften Quartale muss mindestens 20 % Umsatzwachstum gegenüber dem gleichen Vorjahresquartal erreichen. Die Prüfung betrachtet alle drei Einzelperioden. |
| **Umsatz-Wachstum letzte 3 Jahre jeweils >=20% YoY** | Der Umsatz muss in jedem der drei geprüften Geschäftsjahre mindestens 20 % gegenüber dem Vorjahr steigen. Ein einzelnes starkes Jahr gleicht ein schwächeres Jahr in dieser Regel nicht aus. |
| **ROE >=17% über letzte 3 Jahre** | Die Eigenkapitalrendite soll in jedem der drei geprüften Geschäftsjahre mindestens 17 % betragen. Ein aktueller Einzelwert ist kein Beleg für die vollständige Dreijahresreihe. |
| **Gewinnmarge positiv** | Das Unternehmen weist in der verwendeten Datenquelle einen positiven Gewinnanteil am Umsatz aus. Die Prüfung verlangt Profitabilität, aber keine bestimmte hohe Marge. |
| **Institutionelle Unterstützung** | Prüft die gespeicherten 13F-Trends großer institutioneller Halter. Weniger als fünf große Halter oder ein Rückgang ihrer Zahl wird negativ eingeordnet; fehlende Meldungen bleiben unbestätigt. Die Berichte sind verzögert und bilden keine aktuellen Käufe ab. |
| **Abstand zum gleitenden Durchschnitt – Risikowarnung** | Der Betrag des Kursabstands zum jeweiligen Durchschnitt erreicht oder überschreitet die im Kriterium genannte Grenze. Sowohl weit darüber als auch weit darunter kann die Prüfung scheitern; das Vorzeichen zeigt die Richtung. |
| **Fehlende Fundamentaldaten** | Für die Unternehmensbewertung fehlen verwertbare gespeicherte Daten. Eine deshalb neutrale oder eingeschränkte Teilbewertung belegt keine durchschnittliche Unternehmensqualität. Maßgeblich bleiben angezeigter Datenstatus und Berechnungsversion. |
| **Fehlende oder zu kurze Kurshistorie** | Die gespeicherten Tageskurse reichen für die Bewertung nicht aus. Das ist eine Datenlücke und kein nachgewiesenes negatives Kurssignal. |
| **Nahe Quartalszahlen / Earnings-Abstand** | Ein bevorstehender Bericht kann starke Kursbewegungen oder Kurslücken verursachen. Die Warnung verwendet die angegebenen Handels- oder Kalendertage. Sie prognostiziert weder das Berichtsergebnis noch die Kursrichtung. |
| **Gewinnpolster** | Bereits aufgelaufener, noch nicht realisierter Kursgewinn gegenüber dem Einstieg. Ein Polster kann einen Rückgang rechnerisch abfedern; es verhindert weder Kurslücken noch einen Verlust. |
| **Score-Vergleichsbasis fehlt** | Es fehlt ein geeigneter früherer Bewertungsstand, um eine Score- oder Signalveränderung zu berechnen. Daraus lässt sich weder eine Verbesserung noch eine Verschlechterung ableiten. |
| **Signal verloren** | Ein zuvor erfülltes Kriterium oder aktives Signal ist im vergleichbaren jüngeren Bewertungsstand nicht mehr erfüllt beziehungsweise aktiv. Die Bedeutung hängt vom jeweiligen Signal ab. |

## Abweichende Signalnamen in der Oberfläche

Diese Bezeichnungen verwenden die oben stehenden Erklärungen. Die Zuordnung vermeidet unterschiedliche Texte für dasselbe Merkmal.

| Oberflächenbezeichnung | Erklärung unter |
|---|---|
| Bullish Engulfing | Bullish / Bearish Engulfing |
| Durchschnitte in falscher Ordnung | MA / MA-Ordnung |
| Durchschnitte in richtiger Ordnung | MA / MA-Ordnung |
| Großer Abstand zu Durchschnitten | Überdehnung über eine SMA oder EMA |
| Leben unter den Durchschnitten | Leben über/unter den Durchschnitten / Persistenz |
| Leben über den Durchschnitten | Leben über/unter den Durchschnitten / Persistenz |
| Nach oben zeigende Durchschnittslinien | Slope / Richtung der Durchschnitte |
| Nach unten zeigende Durchschnittslinien | Slope / Richtung der Durchschnitte |
| Natürliche Reaktion | Natural Reaction |
| Negative Kurslücken bei hohem Vol. | Positive / negative Kurslücke (Gap) |
| Positive Kurslücken | Positive / negative Kurslücke (Gap) |
| Positiver Outside Day | Positiver / bearisher Outside Day |
| RS-Linie auf neuem 52W-Hoch | RS-Linie / RS High |
| RS-Linie deutlich unter Hoch | New High / Near High / Off High |
| RS-Linie knapp unter Hoch | New High / Near High / Off High |
| RS-Linie unter 21-EMA | RS-Linie über/unter 21-EMA oder 50-SMA |
| RS-Linie unter 50-SMA | RS-Linie über/unter 21-EMA oder 50-SMA |
| RS-Linie über 21-EMA | RS-Linie über/unter 21-EMA oder 50-SMA |
| RS-Linie über 50-SMA | RS-Linie über/unter 21-EMA oder 50-SMA |
| RS-Linie über ihren Durchschnitten | RS-Linie über/unter 21-EMA oder 50-SMA |
| Schlussposition obere 40% | Schlussqualität / Schlussposition |
| Tiefe Schlussposition | Schlussqualität / Schlussposition |

## Vorschlag für die Bedienung

Fragezeichen sollten per Klick und Tastatur erreichbar sein und eine kurze, verständliche Erklärung öffnen. Bei fachlichen Kennzahlen lohnt ein zweiter Satz zu Zeitraum, Datenstand oder Regelvariante. Auf Mobilgeräten darf die Erklärung nicht nur beim Darüberfahren mit der Maus erscheinen. Ein dauerhaft sichtbarer „Was bedeutet das?“-Bereich kann zusätzlich eine vollständige Begriffsliste anbieten.
