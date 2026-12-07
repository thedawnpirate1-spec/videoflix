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

## Linux-Deployment auf dem DA-Server

Die Kursanleitung beschreibt Nginx und Gunicorn. Videoflix benötigt zusätzlich PostgreSQL, Redis und einen dauerhaft laufenden RQ-Worker. Gunicorn allein versendet keine Registrierungs- oder Passwort-Reset-Mails. Webprozess und Worker müssen dieselbe `.env`, Datenbank und Redis-Queue verwenden.

### Abhängigkeiten und Einrichtung

Auf Debian/Ubuntu als Administrator (Paketnamen können je nach Distribution abweichen):

```bash
apt-get update
apt-get install -y git python3-venv python3-dev build-essential libpq-dev postgresql redis-server supervisor ffmpeg
```

PostgreSQL und Redis müssen laufen und beim Systemstart aktiviert sein. Datenbank und Benutzer `videoflix` gemäß Servervorgaben erstellen und nur lokale Verbindungen zulassen. Projekt als eigener Benutzer (hier `django`) klonen und eine `.venv` im Projektverzeichnis anlegen:

```bash
cd /home/django/projects/videoflix
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt gunicorn
```

`requirements.txt` enthält bereits Django, PostgreSQL-Treiber, `django-rq` und Redis-Client. `gunicorn` wird separat installiert. `.env` im Projekt-Root mit restriktiven Rechten (`chmod 600 .env`, Eigentümer `django`) anlegen. Mindestens setzen:

```dotenv
DEBUG=0
SECRET_KEY=<langes-zufaelliges-geheimnis>
ALLOWED_HOSTS=<deine-domain>
POSTGRES_DB=videoflix
POSTGRES_USER=videoflix
POSTGRES_PASSWORD=<datenbank-passwort>
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
REDIS_URL=redis://127.0.0.1:6379/0
FRONTEND_URL=https://<deine-frontend-domain>
COOKIE_SECURE=1
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=<smtp-host>
EMAIL_PORT=587
EMAIL_HOST_USER=<smtp-benutzer>
EMAIL_HOST_PASSWORD=<smtp-passwort>
EMAIL_USE_TLS=1
EMAIL_USE_SSL=0
DEFAULT_FROM_EMAIL=<verifizierte-absenderadresse>
```

Für SMTP-SSL üblicherweise Port 465, `EMAIL_USE_SSL=1` und `EMAIL_USE_TLS=0` verwenden. TLS und SSL nicht gleichzeitig aktivieren. Der SMTP-Anbieter muss Absenderadresse bzw. -domain zulassen.

Prüfungen und statische Dateien:

```bash
cd /home/django/projects/videoflix
.venv/bin/python manage.py check --deploy
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py collectstatic --noinput
```

### Supervisor für Gunicorn und RQ

Supervisor braucht die Variablen aus `.env`. Eine einfache Lösung ist ein geschütztes Environment-Skript, das `.env` lädt. Datei `/home/django/projects/videoflix/load-env.sh` als Eigentümer `django`, Modus `700`. Die `.env` muss Shell-kompatible `KEY=value`-Zeilen enthalten (keine Leerzeichen um `=`):

```bash
#!/bin/sh
set -a
. /home/django/projects/videoflix/.env
set +a
exec "$@"
```

Supervisor-Konfiguration `/etc/supervisor/conf.d/videoflix.conf` (Pfade gegebenenfalls anpassen):

```ini
[program:videoflix_gunicorn]
user=django
directory=/home/django/projects/videoflix
command=/home/django/projects/videoflix/load-env.sh /home/django/projects/videoflix/.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3
autostart=true
autorestart=true
stopasgroup=true
killasgroup=true
stdout_logfile=/var/log/videoflix/gunicorn.log
stderr_logfile=/var/log/videoflix/gunicorn.err.log

[program:videoflix_rqworker]
user=django
directory=/home/django/projects/videoflix
command=/home/django/projects/videoflix/load-env.sh /home/django/projects/videoflix/.venv/bin/python manage.py rqworker default
autostart=true
autorestart=true
stopasgroup=true
killasgroup=true
stdout_logfile=/var/log/videoflix/rqworker.log
stderr_logfile=/var/log/videoflix/rqworker.err.log
```

Logverzeichnis erstellen und Supervisor neu laden:

```bash
mkdir -p /var/log/videoflix
chown django:django /var/log/videoflix
touch /var/log/videoflix/gunicorn.log /var/log/videoflix/gunicorn.err.log
touch /var/log/videoflix/rqworker.log /var/log/videoflix/rqworker.err.log
chown django:django /var/log/videoflix/*.log
supervisorctl reread
supervisorctl update
supervisorctl status
```

Beide Programme müssen `RUNNING` anzeigen. Nginx muss `/api/` und die übrigen Django-Routen an `http://127.0.0.1:8000` weiterleiten. `FRONTEND_URL` muss exakt dem Browser-Origin entsprechen; bei einer anderen Frontend-Domain gegebenenfalls zusätzlich `CSRF_TRUSTED_ORIGINS` konfigurieren, falls browserseitige CSRF-Prüfungen das erfordern.

### Mailversand prüfen

Nach einer Testregistrierung Worker-Log prüfen:

```bash
supervisorctl status videoflix_rqworker
tail -n 100 /var/log/videoflix/rqworker.log
tail -n 100 /var/log/videoflix/rqworker.err.log
```

`Successfully completed accounts.utils.send_account_mail` bedeutet, dass der SMTP-Server die Nachricht angenommen hat. Es garantiert nicht, dass der Empfänger sie im Posteingang sieht; dafür zusätzlich Spam, Bounces und das Versandprotokoll des SMTP-Anbieters prüfen. `.env` oder Passwörter niemals in Logs oder Chats teilen.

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

GitHub Actions startet den kompletten Stack aus PostgreSQL, Redis, Webdienst und RQ-Worker. Der Integrationstest prüft Registrierung, Aktivierungs- und Reset-Mail, Login, Refresh, Logout, Video-Upload über den Admin sowie HLS-Dateien aller drei Auflösungen. Der Compose-Webdienst nutzt den Django-Entwicklungsserver und ist für die lokale Kursabgabe gedacht, nicht für ein öffentliches Deployment.

Ein Test mit einem persönlichen SMTP-Anbieter erfordert dessen Zugangsdaten. Die Zustellung an einen lokalen SMTP-Testserver wurde geprüft.
