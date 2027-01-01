# Gemeinsames Dashboard auf dem Mac mini

[Dashboard](https://fumificate.myds.me:3001/) · [Mein Bereich](https://fumificate.myds.me:3001/settings) · [Verwaltung](https://fumificate.myds.me:3001/admin)

Alle Personen verwenden dieselbe Anmeldung. Das Profil enthält die vom Server berechnete Eigenschaft `is_admin`. Die alleinige Zuordnung steht auf dem Mac in `~/.local/share/dashboard-mini-production/members/owner.env` als `DASHBOARD_OWNER_ID`. Sie verweist auf die feste Kennung des bestehenden Eigentümerkontos in `bob.accounts`. Anzeigename, E-Mail, ein Anfrageheader oder das erste Konto nach einer Wiederherstellung vergeben keine Rechte. Die Datei nur lokal mit Modus 600 sichern. Eine Änderung der Kennung würde auch den Zugang zum bisherigen Privatdepot ändern.

## Einstellungen

Unter [Einstellungen](https://fumificate.myds.me:3001/settings) durchsucht die Suche die für das angemeldete Konto sichtbaren Bereiche. Auf kleinen Bildschirmen öffnet der Name des aktuellen Bereichs das Menü. Persönliche Zugänge und Benachrichtigungen werden getrennt von den zentralen Zugängen gespeichert.

Das Administratorkonto findet im selben Menü zusätzlich die Administration. [Datenquellen & API](https://fumificate.myds.me:3001/admin/sources) enthält die gemeinsamen Anbieterzugänge. [Datenbank & Betrieb](https://fumificate.myds.me:3001/admin/operations) enthält die Konfiguration der Dienste. Systemstatus, Datenjobs und die Karte „RS-Quelle für alle Konten“ liegen unter [System & Daten](https://fumificate.myds.me:3001/admin). Nur das Administratorkonto wählt dort die RS-Quelle. Persönliche Einstellungen und Auftragsparameter können sie nicht überschreiben. Wenn in der CSV ein Rating fehlt, gilt für diese Aktie das geprüfte interne Rating des letzten abgeschlossenen US-Handelstags. Ist auch dieses nicht verfügbar, bleibt der Wert offen. Technische RS-Linien werden separat aus Kursdaten berechnet. Einrichtung, zentrale Aufträge und Nutzerkonten haben eigene Menüpunkte. Alle diese Seiten bleiben unter dem serverseitig geschützten Pfad `/admin`.

## Zuständigkeiten

- Die Anwendung auf Port 13002 liefert die gemeinsame Oberfläche. Ihr historischer Dienstname `frontend-beta` und das Compose-Profil `beta` bleiben für den bestehenden Reverse Proxy erhalten. Auf 13001 beantwortet ein kleiner Weiterleitungsdienst nur Seitenaufrufe. Frühere API-Zugriffe erhalten HTTP 410. Port 14303 wird nicht veröffentlicht.
- `member-api` prüft die Sitzung bei jeder Anfrage. Persönliche Anfragen des Eigentümers greifen intern auf das ursprüngliche Privatdepot zu. Dort bleiben Konten, Buchungen, Notizen, Stopps, Einstellungen und laufende Automatisierungen erhalten. Die frühere separate Kopie im Kontenschema bleibt gespeichert. Die automatische Mitgliederprüfung überspringt dieses Konto. Andere Personen arbeiten in ihrem eigenen Schema und mit ihrer eigenen Datenbankrolle.
- Die Verwaltung unter `/admin` nutzt einen eigenen Abfragecache und den geschützten API-Bereich `/api/v1/admin`. Hier liegen die gemeinsamen Datenquellen, Einrichtung, Datenpflege und Auftragsübersicht. Persönliche Regeln und Benachrichtigungen werden in den Kontoeinstellungen gepflegt.
- Nur `member-admin` hat die Rolle zur Verwaltung von Einladungen und Konten. Er prüft die Sitzung unabhängig erneut. Das Administratorkonto ist vor Bearbeitung und Löschung durch diese Oberfläche geschützt. Name und Passwort ändert der Eigentümer selbst unter „Mein Konto“.
- Die zentrale API, Hintergrunddienste und Kontoverwaltung haben keinen veröffentlichten Port. Ein Neustart über die Oberfläche ist nur mit aktivierter Host-Steuerung möglich. Dem Dashboard keinen privilegierten Docker-Zugriff hinzufügen.

## Gemeinsame Freigabe

Aus dem Verzeichnis `~/CodexWorkspace/boerse-dashboard-web` ausführen.

```sh
python3 infra/mini/release.py
python3 infra/mini/release.py --apply
python3 infra/mini/release.py --status
```

Der erste Aufruf prüft die Konfiguration, baut geänderte Quellen und testet die Rollen in einer isolierten Datenbank. Die Freigabe wartet auf freie Auftragswarteschlangen, sichert die laufende Compose-Konfiguration, aktualisiert alle Dienste und prüft Anmeldepflicht, Weiterleitung und Worker. Der alte Weiterleitungsdienst bekommt vor der gemeinsamen Umschaltung drei Sekunden zum Beenden. Die Worker behalten ihre bisherige Wartezeit. Bei einem Fehler während der Umschaltung wird die vorherige Konfiguration wieder gestartet. Die Statusprüfung vergleicht den Quellstand und die laufenden Images.

Die lokalen Basisimages und die Testpakete im Verzeichnis `pair-test-deps` müssen vorhanden sein. Nach Änderungen an Abhängigkeiten die Basisimages und deren Prüfwerte gemeinsam aktualisieren. Das Web-Basisimage wird aus dem Projektverzeichnis mit `docker build -f infra/mini/Dockerfile.web-deps -t boerse-ux-deps:a8f420aaddee09e4 .` gebaut. Der Tag entspricht den ersten 16 Zeichen der SHA-256-Prüfsumme von `frontend/package-lock.json`. Bei Änderungen den Tag in `release.py` und `Dockerfile.web` mitführen.

Vor Schemaänderungen sowohl bestehende Nutzerrollen als auch Neuinstallationen testen. Der Test `infra/members/smoke.mjs` ist für ein isoliertes Testsystem auf localhost mit eigenen Testkonten ausgelegt. Er darf keine produktiven Einladungen erzeugen.

## Wiederherstellung

Die Dienstdateien einschließlich der geschützten Eigentümerzuordnung separat sichern. Beim Wiederherstellen der Datenbank über `infra/members/restore_roles.py` die gleichen Konto-IDs behalten und die Zuordnung vor dem ersten Start prüfen. Die Freigabe bricht bei fehlender oder gesperrter Eigentümerkennung ab. Alte Einzel-Deployments und frühere Verwaltungsoberflächen außer Betrieb lassen.

## Installation und Web-Push

[App & Push](https://fumificate.myds.me:3001/settings#app) gehört zu den persönlichen Einstellungen. Der Service Worker unter `/sw.js` zeigt bei Netzverlust eine statische Hinweisseite. Er speichert keine Kontoantworten. Die alte Adresse behält ausschließlich ihre Weiterleitungsfunktion.

Das lokale API-Basisimage mit den gesperrten Abhängigkeiten wird bei der Ersteinrichtung aus dem Projektverzeichnis mit `docker build -f infra/mini/Dockerfile.push-base -t dashboard-shared:base-d4af396910e37e75 .` erzeugt. Die normale Freigabe läuft weiterhin über `python3 infra/mini/release.py --apply`.

`python3 infra/mini/init_webpush.py` erstellt einmalig die geschützte Datei `members/webpush.env` im Produktionsverzeichnis. Eine vorhandene Datei bleibt unberührt. Für eine Wiederherstellung den ursprünglichen Schlüssel aus der separaten Sicherung übernehmen. Nur member-api und monitor erhalten den privaten VAPID-Schlüssel. Ein Schlüsselwechsel erfordert eine neue Aktivierung auf den Geräten. Die Gerätezuordnungen in `bob.push_devices` sind vertraulich und werden beim Wiederaufbau der Rollen gelöscht. Die Rollenprüfung verwendet eigene Schlüssel und einen simulierten Push-Dienst.
