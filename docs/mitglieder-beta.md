# Persönlicher Zugang zum gemeinsamen Dashboard

## Einen Zugang vergeben

Melde dich als Administrator an und öffne **Einstellungen → Administration → Nutzerkonten** unter `/admin/accounts`. Nur das fest zugeordnete Administratorkonto kann Einladungen erstellen.

1. Gib den Namen und die E-Mail-Adresse ein und wähle **Einladung erstellen**.
2. Kopiere den einmalig angezeigten Link und schicke ihn der Person direkt. Das Dashboard verschickt keine E-Mail. Einladungen verfallen nach 72 Stunden.
3. Der Empfänger öffnet den Link, gibt die hinterlegte Adresse ein und wählt sein Passwort. Später reicht die normale Dashboard-Adresse.

Mit **Neue Einladung** wird der vorherige Link sofort ungültig. Bei aktivierten Konten erstellt **Passwortlink erstellen** einen Einmallink für eine Stunde. Nach dem Passwortwechsel enden die bisherigen Sitzungen. **Sperren** beendet alle Sitzungen und widerruft offene Links. **Freigeben** erlaubt die erneute Anmeldung. Für die endgültige Löschung eines aktiven Kontos sind eine Sperre und die Eingabe der Adresse erforderlich. Vorhandene Sicherungskopien unterliegen der normalen Aufbewahrungsfrist.

## Darstellung und Funktionen

Unter **Einstellungen → Darstellung** wählt jede Person das Design für ihr Konto.

Unter **Übersicht → Anpassen** kannst du Trendampeln, Depotwert und Verlauf, Heute im Blick, größte Positionen sowie Signale und Aufgaben einblenden und verschieben. Ziehe einen Bereich am Griff oder benutze die Pfeile. Auf dem Smartphone öffnet das Reglersymbol die Anpassung. **Zurücksetzen** stellt die ursprüngliche Reihenfolge und Sichtbarkeit wieder her. Die Einstellung für ausgeblendete Depotbeträge bleibt erhalten.

Auf breiten Bildschirmen kannst du die Seitenleiste links unten einklappen. Das Symbol am unteren Rand klappt sie wieder aus. Unter **Alle Bereiche** findest du auch die weniger häufig genutzten Seiten. Auf dem Smartphone führt **Mehr** zur vollständigen Navigation.

Die **Trendampeln** zeigen Ticker, Marktphase, letzten Wechsel, Kurs und Tagesänderung im Vergleich. **Details** blendet unter anderem den Kursabruf und den bestätigten Ampelstand ein. Ein Klick auf eine Zeile öffnet die Marktphase und die Trendprüfung des Index. Unter **Einstellungen → Marktampel & Bewertung** kann jedes Konto seine Marktampel-Logik wählen.

In Studio öffnet ein Klick auf die Initialen die persönlichen Optionen. Farbschema, Tabellendichte, ausgeblendete Depotbeträge, Seitenleiste und Startseitenaufteilung gelten pro Konto und Browser. Die Suche nach Aktien und Funktionen lässt sich mit ⌘ K oder Strg K öffnen. Vor einem Designwechsel offene Änderungen speichern oder verwerfen.

Unter **Mein Konto** kannst du Namen und Passwort ändern und dich auf allen Geräten abmelden. Persönliche Integrationen findest du unter **Persönliche Zugänge**. Die Verwaltung der gemeinsamen Datenquellen und Aufträge ist dem Administrator vorbehalten.

## Betrieb

Für Freigaben, Wiederherstellung und Rollenprüfungen gilt die [Anleitung für den Mac mini](../infra/mini/README.md). Der alte Dienst auf Port 13001 leitet Seitenaufrufe weiter. Auf Port 13002 läuft das gemeinsame Dashboard. Der frühere Verwaltungsport bleibt geschlossen.

Der Test `infra/members/smoke.mjs` benötigt eine isolierte lokale Testumgebung mit eigenen Konten. Keine Testeinladungen im produktiven Dashboard erstellen.
