# Videoflix Backend

Django-REST-Backend für das bereitgestellte Videoflix-Frontend. Das Frontend wird separat gestartet und gehört nicht in dieses Repository. Videos werden im Django-Admin hochgeladen und im Hintergrund für HLS verarbeitet.

## Voraussetzungen

- Docker und Docker Compose
- Ein separater Checkout des [Kurs-Frontends](https://github.com/Developer-Akademie-Backendkurs/project.Videoflix)
- Für reale E-Mails ein SMTP-Zugang; ohne ihn erscheinen E-Mails im Log des Workers

Zu Projektbeginn lagen keine Kurs-Dockerdateien vor. Falls solche Dateien bereitgestellt werden, dürfen sie nicht verändert werden; das Startsetup muss dann gegen diese Dateien geprüft werden.

## Start

1. `.env.example` als `.env` kopieren. `SECRET_KEY` und das Datenbankpasswort durch eigene Werte ersetzen. `FRONTEND_URL` muss dem Browser-Origin des Frontends entsprechen, beispielsweise `http://127.0.0.1:5500`.
2. Container bauen und starten:

   ```bash
   docker compose up --build -d
   ```

3. Administrator anlegen:

   ```bash
   docker compose exec web python manage.py createsuperuser
   ```

4. Im Admin unter `http://127.0.0.1:8000/admin/` ein Video mit Titel, Beschreibung und Kategorie hochladen. Der Worker erstellt das Thumbnail und HLS-Dateien in 480p, 720p und 1080p. Erst nach erfolgreicher Verarbeitung erscheint das Video im Katalog. Fehlgeschlagene Videos können über die Admin-Aktion erneut verarbeitet werden.
5. Das Frontend separat über einen HTTP-Server starten. Seine API-Adresse muss auf `http://127.0.0.1:8000/api/` zeigen. Die bereitgestellte Videoliste benötigt mindestens ein verarbeitetes Video für eine fehlerfreie Darstellung.

Web, PostgreSQL, Redis und RQ-Worker laufen in getrennten Containern. Die Datenbank und Mediendateien liegen auf Docker-Volumes. Beim Webstart werden Migrationen ausgeführt.

## E-Mail

Standardmäßig schreibt der Worker E-Mails in sein Log:

```bash
docker compose logs -f worker
```

Für echte Zustellung in `.env` `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` oder `EMAIL_USE_SSL` und `DEFAULT_FROM_EMAIL` entsprechend dem eigenen Anbieter setzen. Die Datei `.env` enthält Geheimnisse und wird nicht eingecheckt. Für SMTP-SSL statt STARTTLS ist die Konfiguration entsprechend zu ergänzen.

Aktivierungs- und Reset-Links führen zum Frontend und enthalten `uid` und `token`. Beide Tokenarten sind 24 Stunden gültig und nach erfolgreicher Verwendung ungültig.

## Tests und Qualitätsprüfungen

Für lokale Prüfungen Python-Umgebung erstellen und `pip install -r requirements-dev.txt` ausführen:

```bash
python manage.py test --settings=config.test_settings
python check_functions.py
ruff check accounts videos config manage.py check_functions.py
```

Die Testkonfiguration verwendet SQLite und einen lokalen Cache. Ein zusätzlicher Durchlauf wurde lokal mit PostgreSQL ausgeführt. Der Browser-Durchlauf verwendete das Kurs-Frontend und PostgreSQL; für diesen Test wurden Mailjobs direkt ausgeführt und ein lokaler Cache verwendet. FFmpeg wird für den entsprechenden Verarbeitungstest benötigt. Mit einem lokalen SMTP-Testserver wurde der Versand einer Multipart-Mail geprüft.

Die Funktionsprüfung zählt physische Zeilen ab der `def`-Zeile bis zum Funktionsende einschließlich Docstrings und Leerzeilen. Generierte Migrationen sind ausgenommen.

## Sicherheit und API-Vertrag

Login setzt HttpOnly-Cookies. Für HTTPS `COOKIE_SECURE=1` setzen; bei verschiedenen Sites müssen Cookie- und Browser-Einstellungen entsprechend angepasst werden. Zulässige Browser-Origin ist `FRONTEND_URL`. API-POSTs akzeptieren JSON und prüfen einen vorhandenen Origin. Der Refresh-Token wird beim Logout gesperrt; ein bereits kopierter Access-Token bleibt bis zum Ablauf gültig.

Die API-Beispiele geben Aktivierungs- und Access-Tokens im JSON an. Dieses Backend gibt sie nicht im Response-Body aus, damit der Aktivierungslink nicht die E-Mail-Prüfung umgeht und der Access-Token nicht für JavaScript zugänglich wird. Die mitgelieferten Frontend-Abläufe benötigen diese Body-Felder nicht.

## Docker-Integration

GitHub Actions startet den kompletten Stack aus PostgreSQL, Redis, Webdienst und RQ-Worker. Der Integrationstest prueft Registrierung, Aktivierungs- und Reset-Mail, Login, Refresh, Logout, Video-Upload ueber den Admin sowie HLS-Dateien aller drei Aufloesungen. Der Compose-Webdienst nutzt den Django-Entwicklungsserver und ist fuer die lokale Kursabgabe gedacht, nicht fuer ein oeffentliches Deployment.

Ein Test mit einem persoenlichen SMTP-Anbieter erfordert dessen Zugangsdaten. Die Zustellung an einen lokalen SMTP-Testserver wurde geprueft.
