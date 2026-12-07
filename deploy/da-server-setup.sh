#!/usr/bin/env bash
set -Eeuo pipefail

PROJECT_DIR="${PROJECT_DIR:-/home/django/projects/videoflix}"
APP_USER="${APP_USER:-django}"
APP_GROUP="${APP_GROUP:-django}"
DOMAIN="${DOMAIN:-}"
FRONTEND_ORIGIN="${FRONTEND_ORIGIN:-}"
REPOSITORY_SSH="${REPOSITORY_SSH:-}"
CONTINUE=0
if [[ "${1:-}" == "--continue" ]]; then
    CONTINUE=1
fi

if [[ "${EUID}" -ne 0 ]]; then
    echo "Run this setup script as root." >&2
    exit 1
fi

if [[ ! -d "/home/${APP_USER}" ]]; then
    echo "User ${APP_USER} does not exist. Create it using the course instructions first." >&2
    exit 1
fi

if [[ -z "${REPOSITORY_SSH}" ]]; then
    read -r -p "Git SSH clone URL (git@github.com:USER/REPOSITORY.git): " REPOSITORY_SSH
fi

if [[ -z "${DOMAIN}" ]]; then
    read -r -p "Public Django API domain (e.g. api.example.com): " DOMAIN
fi

if [[ -z "${FRONTEND_ORIGIN}" ]]; then
    read -r -p "Frontend browser origin (e.g. https://example.com): " FRONTEND_ORIGIN
fi

if [[ -z "${DOMAIN}" || -z "${FRONTEND_ORIGIN}" || -z "${REPOSITORY_SSH}" ]]; then
    echo "Repository URL, public domain and frontend origin are required." >&2
    exit 2
fi

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y \
    git python3-venv python3-dev build-essential libpq-dev \
    postgresql redis-server supervisor nginx openssl ffmpeg
systemctl enable --now postgresql redis-server supervisor
pg_isready
redis-cli ping | grep -qx PONG

install -d -o "${APP_USER}" -g "${APP_GROUP}" "$(dirname "${PROJECT_DIR}")"
install -d -m 700 -o "${APP_USER}" -g "${APP_GROUP}" "/home/${APP_USER}/.ssh"
if [[ ! -f "/home/${APP_USER}/.ssh/id_ed25519" ]]; then
    runuser -u "${APP_USER}" -- ssh-keygen -q -t ed25519 -N '' -C "videoflix-deploy@$(hostname)" -f "/home/${APP_USER}/.ssh/id_ed25519"
fi
if [[ "${CONTINUE}" -eq 0 ]]; then
    echo "Copy this public deploy key into GitHub > repository Settings > Deploy keys > Add deploy key (read-only):"
    cat "/home/${APP_USER}/.ssh/id_ed25519.pub"
    echo "Then run this same script once more with --continue."
    exit 0
fi

if [[ ! -d "${PROJECT_DIR}/.git" ]]; then
    runuser -u "${APP_USER}" -- git clone "${REPOSITORY_SSH}" "${PROJECT_DIR}"
fi

cd "${PROJECT_DIR}"
runuser -u "${APP_USER}" -- python3 -m venv .venv
runuser -u "${APP_USER}" -- .venv/bin/pip install --upgrade pip
runuser -u "${APP_USER}" -- .venv/bin/pip install -r requirements.txt gunicorn

if [[ -f .env ]]; then
    echo "${PROJECT_DIR}/.env already exists. Back it up and remove it only if you intend to create a fresh production configuration." >&2
    exit 2
fi

read -r -p "SMTP host (e.g. smtp.gmail.com): " SMTP_HOST
read -r -p "SMTP port [587]: " SMTP_PORT
SMTP_PORT="${SMTP_PORT:-587}"
read -r -p "SMTP username: " SMTP_USER
read -r -s -p "SMTP password/app password: " SMTP_PASSWORD
echo
read -r -p "Verified sender email address: " SENDER_EMAIL
read -r -p "Use SSL instead of STARTTLS? [y/N]: " USE_SSL

EMAIL_TLS=1
EMAIL_SSL=0
if [[ "${USE_SSL,,}" == "y" || "${USE_SSL,,}" == "yes" ]]; then
    EMAIL_TLS=0
    EMAIL_SSL=1
fi

DB_PASSWORD="$(openssl rand -base64 36 | tr -d '\n=/+')"
{
    printf 'DEBUG=0\n'
    printf 'SECRET_KEY=%q\n' "$(openssl rand -base64 48 | tr -d '\n')"
    printf 'ALLOWED_HOSTS=%q\n' "${DOMAIN}"
    printf 'POSTGRES_DB=videoflix\nPOSTGRES_USER=videoflix\n'
    printf 'POSTGRES_PASSWORD=%q\n' "${DB_PASSWORD}"
    printf 'POSTGRES_HOST=127.0.0.1\nPOSTGRES_PORT=5432\n'
    printf 'REDIS_URL=redis://127.0.0.1:6379/0\n'
    printf 'FRONTEND_URL=%q\n' "${FRONTEND_ORIGIN}"
    printf 'COOKIE_SECURE=1\n'
    printf 'EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend\n'
    printf 'EMAIL_HOST=%q\nEMAIL_PORT=%q\n' "${SMTP_HOST}" "${SMTP_PORT}"
    printf 'EMAIL_HOST_USER=%q\nEMAIL_HOST_PASSWORD=%q\n' "${SMTP_USER}" "${SMTP_PASSWORD}"
    printf 'EMAIL_USE_TLS=%q\nEMAIL_USE_SSL=%q\n' "${EMAIL_TLS}" "${EMAIL_SSL}"
    printf 'DEFAULT_FROM_EMAIL=%q\n' "${SENDER_EMAIL}"
} > .env
chown "${APP_USER}:${APP_GROUP}" .env
chmod 600 .env

cat > "${PROJECT_DIR}/load-env.sh" <<EOF
#!/bin/sh
set -a
. ${PROJECT_DIR}/.env
set +a
exec "\$@"
EOF
chown "${APP_USER}:${APP_GROUP}" "${PROJECT_DIR}/load-env.sh"
chmod 700 "${PROJECT_DIR}/load-env.sh"

if [[ -z "${SMTP_HOST}" || -z "${SMTP_USER}" || -z "${SMTP_PASSWORD}" || -z "${SENDER_EMAIL}" ]]; then
    echo "SMTP configuration is incomplete in ${PROJECT_DIR}/.env." >&2
    exit 2
fi

DB_PASSWORD="$(sed -n 's/^POSTGRES_PASSWORD=//p' .env | head -n 1)"
DB_NAME="$(sed -n 's/^POSTGRES_DB=//p' .env | head -n 1)"
DB_USER="$(sed -n 's/^POSTGRES_USER=//p' .env | head -n 1)"

runuser -u "${APP_USER}" -- "${PROJECT_DIR}/load-env.sh" "${PROJECT_DIR}/.venv/bin/python" - <<'PY'
import os
import smtplib
import ssl

host = os.environ['EMAIL_HOST']
port = int(os.environ['EMAIL_PORT'])
user = os.environ['EMAIL_HOST_USER']
password = os.environ['EMAIL_HOST_PASSWORD']
if os.environ.get('EMAIL_USE_SSL') == '1':
    smtp = smtplib.SMTP_SSL(host, port, timeout=20, context=ssl.create_default_context())
else:
    smtp = smtplib.SMTP(host, port, timeout=20)
try:
    smtp.ehlo()
    if os.environ.get('EMAIL_USE_TLS') == '1':
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
    smtp.login(user, password)
finally:
    smtp.quit()
print('SMTP connection and authentication succeeded.')
PY

runuser -u postgres -- psql -v ON_ERROR_STOP=1 --set=db_user="${DB_USER}" --set=db_password="${DB_PASSWORD}" <<'SQL'
SELECT format('CREATE ROLE %I LOGIN PASSWORD %L', :'db_user', :'db_password')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = :'db_user')\gexec
SQL

runuser -u postgres -- psql -v ON_ERROR_STOP=1 --set=db_name="${DB_NAME}" --set=db_user="${DB_USER}" <<'SQL'
SELECT format('CREATE DATABASE %I OWNER %I', :'db_name', :'db_user')
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = :'db_name')\gexec
SQL

install -d -o "${APP_USER}" -g "${APP_GROUP}" /var/log/videoflix
touch /var/log/videoflix/gunicorn.log /var/log/videoflix/gunicorn.err.log
touch /var/log/videoflix/rqworker.log /var/log/videoflix/rqworker.err.log
chown "${APP_USER}:${APP_GROUP}" /var/log/videoflix/*.log

cat > /etc/supervisor/conf.d/videoflix.conf <<EOF
[program:videoflix_gunicorn]
user=${APP_USER}
directory=${PROJECT_DIR}
command=${PROJECT_DIR}/load-env.sh ${PROJECT_DIR}/.venv/bin/gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3
autostart=true
autorestart=true
stopasgroup=true
killasgroup=true
stdout_logfile=/var/log/videoflix/gunicorn.log
stderr_logfile=/var/log/videoflix/gunicorn.err.log

[program:videoflix_rqworker]
user=${APP_USER}
directory=${PROJECT_DIR}
command=${PROJECT_DIR}/load-env.sh ${PROJECT_DIR}/.venv/bin/python manage.py rqworker default
autostart=true
autorestart=true
stopasgroup=true
killasgroup=true
stdout_logfile=/var/log/videoflix/rqworker.log
stderr_logfile=/var/log/videoflix/rqworker.err.log
EOF

chown "${APP_USER}:${APP_GROUP}" .env
runuser -u "${APP_USER}" -- "${PROJECT_DIR}/load-env.sh" "${PROJECT_DIR}/.venv/bin/python" manage.py check --deploy
runuser -u "${APP_USER}" -- "${PROJECT_DIR}/load-env.sh" "${PROJECT_DIR}/.venv/bin/python" manage.py migrate --noinput
runuser -u "${APP_USER}" -- "${PROJECT_DIR}/load-env.sh" "${PROJECT_DIR}/.venv/bin/python" manage.py collectstatic --noinput

if [[ ! -f "/etc/letsencrypt/live/${DOMAIN}/fullchain.pem" || ! -f "/etc/letsencrypt/live/${DOMAIN}/privkey.pem" ]]; then
    echo "TLS certificate for ${DOMAIN} is missing under /etc/letsencrypt/live/${DOMAIN}. Obtain the certificate before enabling Nginx." >&2
    exit 2
fi

cat > /etc/nginx/sites-available/videoflix <<EOF
server {
    listen 80;
    server_name ${DOMAIN};
    location /.well-known/acme-challenge/ { root /var/www/html; allow all; }
    location / { return 301 https://${DOMAIN}\$request_uri; }
}

server {
    listen 443 ssl http2;
    server_name ${DOMAIN};
    ssl_certificate /etc/letsencrypt/live/${DOMAIN}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/${DOMAIN}/privkey.pem;

    client_max_body_size 5G;
    location /static/ {
        alias ${PROJECT_DIR}/staticfiles/;
        expires 30d;
        add_header Cache-Control "public, immutable";
    }
    location /media/ {
        alias ${PROJECT_DIR}/media/;
    }
    location / {
        include proxy_params;
        proxy_set_header Host \$http_host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_pass http://127.0.0.1:8000;
    }
}
EOF
ln -sfn /etc/nginx/sites-available/videoflix /etc/nginx/sites-enabled/videoflix
nginx -t
systemctl reload nginx

supervisorctl reread
supervisorctl update
supervisorctl restart videoflix_gunicorn
supervisorctl restart videoflix_rqworker
supervisorctl status

echo "Setup finished. Test registration and inspect /var/log/videoflix/rqworker.log."
