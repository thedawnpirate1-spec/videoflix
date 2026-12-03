# Videoflix Backend

Django-REST-Backend für das bereitgestellte Videoflix-Frontend. Das Frontend gehört nicht in dieses Repository.

## Lokaler Docker-Start

Voraussetzungen: Docker mit Compose und ein separat gestartetes Kurs-Frontend. Diese Containerkonfiguration wurde erstellt, weil zu Projektbeginn keine Kurs-Dockerdateien vorlagen. Falls Kursdateien bereitgestellt werden, diese unverändert verwenden und die Integration erneut prüfen.

1. `.env.example` nach `.env` kopieren. `SECRET_KEY`, Datenbankpasswort und `FRONTEND_URL` setzen. Die Frontend-Adresse muss genau dem Browser-Origin entsprechen, zum Beispiel `http://127.0.0.1:5500`.
2. Mit `docker compose up --build` starten. Web, PostgreSQL, Redis und der RQ-Worker starten; die Migrationen laufen beim Webstart.
3. Mit `docker compose exec web python manage.py createsuperuser` einen Admin anlegen. Unter `http://127.0.0.1:8000/admin/` ein Video mit Titel, Beschreibung und Kategorie hochladen. Der Worker erstellt Thumbnail und HLS-Dateien. Der Admin zeigt den Verarbeitungszustand und bietet erneute Verarbeitung.
4. Frontend separat starten und mindestens ein vollständig verarbeitetes Video zum Testen bereitstellen. Das vorgegebene Frontend behandelt eine leere Liste nicht als leeren Zustand.

Die Beispielkonfiguration gibt E-Mails in den Worker-Logs aus (`docker compose logs -f worker`). Für echte Zustellung `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` und SMTP-Werte in `.env` setzen. Die Links führen zum Frontend und enthalten `uid` und `token`.

## Tests

Lokal: virtuelle Python-Umgebung erstellen, `pip install -r requirements.txt` und `python manage.py test --settings=config.test_settings` ausführen. Die Tests verwenden SQLite und einen lokalen Cache; sie ersetzen keine Prüfung mit PostgreSQL, Redis und Docker. Für den FFmpeg-Test muss `ffmpeg` installiert sein.

## Sicherheit und API

Login setzt HttpOnly-Cookies. Für HTTPS `COOKIE_SECURE=1` setzen; bei verschiedenen Sites müssen Cookie- und Browser-Einstellungen entsprechend angepasst werden. Zulässige Browser-Origin ist `FRONTEND_URL`. API-POSTs akzeptieren JSON und prüfen einen vorhandenen Origin. Der Refresh-Token wird beim Logout gesperrt; ein bereits kopierter Access-Token bleibt bis zum Ablauf gültig.

Die API-Beispiele geben Aktivierungs- und Access-Tokens im JSON an. Dieses Backend gibt sie nicht im Response-Body aus, damit der Aktivierungslink nicht die E-Mail-Prüfung umgeht und der Access-Token nicht für JavaScript zugänglich wird. Die mitgelieferten Frontend-Abläufe benötigen diese Body-Felder nicht.

Nicht verifiziert: Docker-Start, echte SMTP-Zustellung und der Browser-Durchlauf mit dem Originalfrontend. Das Django-Entwicklungsserver-Kommando im Compose-Setup ist für lokale Kursentwicklung gedacht, nicht als öffentliches Deployment.
