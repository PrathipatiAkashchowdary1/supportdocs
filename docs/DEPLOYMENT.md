# Deployment guide

How to run the HR Letter system on a server, keep it healthy, and upgrade it. Written for whoever administers the server. You need basic Linux
administration skills; you do not need to know the code.

> **How much of this has been tested?** The application, the migrations, the seed command, and the backup tool
> ([BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md)) are covered by automated tests, and the backup/restore procedure was exercised end to end.
> The system-level pieces here (the MySQL setup, the systemd units and the nginx site in [`deploy/`](../deploy)) are standard configurations
> written against how the application actually behaves, but they have **not been executed on a real server** as part of this project.
> Rehearse the whole guide on a staging server first, and treat anything that does not match your environment as a prompt to adapt it.

## 1. What you are deploying

```
Browser ──HTTPS──▶ nginx ──┬──▶ static files   (frontend/dist: the React app)
                           └──▶ /api/*  ──▶ uvicorn (FastAPI) ──┬──▶ MySQL        records AND every generated PDF
                                                                ├──▶ storage/     uploaded template DOCX files
                                                                └──▶ LibreOffice  converts DOCX → PDF (a subprocess)
```

Three things hold state, and **all three must be backed up**:

| What | Where | Why it matters |
|---|---|---|
| Records and **generated PDFs** | MySQL (`letters.pdf_data`) | The PDFs are *in the database*, not on disk. |
| **Template DOCX files** | `STORAGE_PATH/templates/` | They are not in git. Lose them and no document can be generated. |
| Secrets | the environment file | Not recoverable from anywhere else. Back up separately and securely. |

## 2. Requirements

| Component | Needs |
|---|---|
| Server | Linux (Ubuntu 22.04/24.04 or Debian 12 assumed below). 2 CPU / 2 GB RAM is comfortable for a small organization; PDF generation is the CPU-heavy part. |
| MySQL | **8.0.16 or newer** (earlier versions silently ignore the check constraints the schema relies on). Character set `utf8mb4`. |
| Python | 3.12 |
| Node.js | 20 or newer, only to build the frontend (not needed at runtime) |
| LibreOffice | `libreoffice-writer` (headless). It converts every document to PDF. |
| Fonts | The fonts used inside your templates (see below). |
| Reverse proxy | nginx (template provided), with a TLS certificate. |

**Fonts matter.** LibreOffice lays out each letter using the fonts installed on *the server*. If a template uses a font the server lacks, LibreOffice
substitutes another and the letter can wrap or paginate differently from what you saw in Word. Install the fonts your templates use (for Microsoft
fonts, `ttf-mscorefonts-installer` or your licensed copies, plus `fonts-liberation` as a metric-compatible fallback), then check every template
with the **preview** in the app before going live.

## 3. Server layout used in this guide

```
/opt/hr-letters/                 the application
  backend/                       Python code (+ .venv)
  frontend/dist/                 the built frontend
/etc/hr-letters/env              environment file with secrets  (mode 600)
/var/lib/hr-letters/storage/     STORAGE_PATH   (templates/ lives here)
/var/backups/hr-letters/         BACKUP_DIR
```

Run the application as a dedicated unprivileged user:

```bash
sudo adduser --system --group --home /opt/hr-letters hrletters
sudo install -d -o hrletters -g hrletters /var/lib/hr-letters/storage /var/backups/hr-letters
sudo install -d -m 750 -o root -g hrletters /etc/hr-letters
```

## 4. Install

### 4.1 System packages

```bash
sudo apt update
sudo apt install -y python3.12 python3.12-venv libreoffice-writer fonts-liberation mysql-server nginx certbot python3-certbot-nginx
```

### 4.2 The database

```sql
-- as the MySQL administrator
CREATE DATABASE hr_letters CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
CREATE USER 'hr_letters'@'127.0.0.1' IDENTIFIED BY 'a-long-random-password';
GRANT ALL PRIVILEGES ON hr_letters.* TO 'hr_letters'@'127.0.0.1';
```

* Keep MySQL listening on `127.0.0.1` only (`bind-address`) unless the database is on another host; never expose port 3306 to the internet.
* `max_allowed_packet` must exceed your largest PDF. The MySQL 8 default (64 MB) is fine.
* All timestamps are stored in UTC.

### 4.3 The application

```bash
sudo -u hrletters git clone <your-repository-url> /opt/hr-letters          # or unpack a release into /opt/hr-letters
cd /opt/hr-letters/backend
sudo -u hrletters python3.12 -m venv .venv
sudo -u hrletters .venv/bin/pip install -r requirements.txt
```

### 4.4 Configuration

```bash
sudo cp /opt/hr-letters/deploy/env.production.example /etc/hr-letters/env
sudo chown root:hrletters /etc/hr-letters/env && sudo chmod 640 /etc/hr-letters/env
sudo nano /etc/hr-letters/env
```

Every variable is explained inside [`deploy/env.production.example`](../deploy/env.production.example). The two you must set are `DATABASE_URL` and
`JWT_SECRET_KEY`. For reference:

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | – (required) | `mysql+pymysql://user:password@host:3306/hr_letters?charset=utf8mb4`. URL-encode special characters in the password. |
| `JWT_SECRET_KEY` | – (required) | Signs sign-in tokens. 48+ random characters. Changing it signs everyone out. |
| `STORAGE_PATH` | `../storage` | **Use an absolute path.** The default is relative to the directory the process starts in. |
| `BACKUP_DIR` | none | Where backups are written; also what the System health page monitors. |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `60` | Length of a sign-in. |
| `CORS_ORIGINS` | `http://localhost:5173` | Only needed if the frontend and API are on different origins. |
| `MAX_UPLOAD_SIZE` | `5242880` | Template upload limit (bytes). |
| `LOGIN_RATE_LIMIT_PER_MINUTE` | `10` | Sign-in attempts per client address per minute. |
| `SOFFICE_TIMEOUT_SECONDS` | `120` | Give up on one PDF conversion after this long. |
| `PDF_MAX_CONCURRENT` | `1` | PDF conversions that may run at once **per worker process** (about 500 MB of memory each); the rest wait their turn. With `--workers 2`, up to twice this many run machine-wide. |
| `PDF_QUEUE_WAIT_SECONDS` | `180` | How long a conversion waits for a free slot before the user sees "converter is busy". |

When a command below needs the configuration outside systemd, load the file first:

```bash
set -a; . /etc/hr-letters/env; set +a
```

### 4.5 Create the schema and the first administrator

```bash
cd /opt/hr-letters/backend
sudo -u hrletters bash -c 'set -a; . /etc/hr-letters/env; set +a; .venv/bin/alembic upgrade head'
sudo -u hrletters bash -c 'set -a; . /etc/hr-letters/env; set +a; SEED_ADMIN_PASSWORD="choose-a-strong-one" .venv/bin/python -m app.seed --admin-only'
```

* `--admin-only` creates just the `admin` account. **Without it, the seed also imports the legacy sample companies and templates**, which you
  almost certainly do not want in production. (Use plain `python -m app.seed` only if you do want those.)
* If you omit `SEED_ADMIN_PASSWORD`, a random one is printed once.
* Sign in as `admin`, change the password, then create a **second administrator** (the System health page warns when only one exists).
* Never run the seed with `--demo` in production.

### 4.6 Build the frontend

```bash
cd /opt/hr-letters/frontend
npm ci
npm run build          # leave VITE_API_URL empty: the browser then calls /api on the same origin
```

The result is `frontend/dist`. Rebuild it on every release.

### 4.7 Start the API

```bash
sudo cp /opt/hr-letters/deploy/hr-letters.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now hr-letters
systemctl status hr-letters
curl -s http://127.0.0.1:8000/api/health        # {"status":"ok"}
```

### 4.8 nginx and HTTPS

```bash
sudo cp /opt/hr-letters/deploy/nginx-hr-letters.conf /etc/nginx/sites-available/hr-letters
sudo nano /etc/nginx/sites-available/hr-letters          # set your domain and certificate paths
sudo ln -s /etc/nginx/sites-available/hr-letters /etc/nginx/sites-enabled/
sudo certbot --nginx -d hr.example.com                   # obtains and renews the certificate
sudo nginx -t && sudo systemctl reload nginx
```

### 4.9 Schedule backups

```bash
sudo cp /opt/hr-letters/deploy/hr-letters-backup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now hr-letters-backup.timer
sudo systemctl start hr-letters-backup && journalctl -u hr-letters-backup -n 20      # run one now
```

Then read [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md): a backup that has never been restored is a hope, not a backup.

## 5. Check that it works

Run the rehearsal script (5.1) first, then do these by hand. Do all of them before announcing the system.

1. Open `https://your-domain/` and sign in as `admin`.
2. **Admin → System health** should show no *Problem*. Expected on a fresh install: a *Warning* for "Active admins" until you create a second admin.
   Check each line:
   * *Database schema*: "Up to date". If it says *Behind*, run `alembic upgrade head`.
   * *PDF converter*: LibreOffice found. Press **Run PDF test**; it should succeed in a few seconds (the very first run can take about 30 s while LibreOffice
     initialises).
   * *Backups*: green after the first backup ran.
3. **Admin → Templates**: upload a template, open its **Preview**, and compare it with the Word original (this is your font check).
4. Create a test employee and request, approve and generate a document end to end, and open the PDF.
5. Sign in with a wrong password a few times, then open **Activity logs** → *Needs attention*. The failed attempts must show **your own IP address**, not
   `127.0.0.1`. If they show `127.0.0.1`, the proxy headers are not reaching the app (see *Pitfalls*).
6. Open the site from a phone to check the HTTPS certificate and layout.

For uptime monitoring, poll `GET /api/health` (public, always `{"status":"ok"}` when the process is up). The deeper checks are on the System health page,
which requires an admin sign-in.

### 5.1 Let the rehearsal script check it for you

```bash
sudo -u hrletters bash -c 'set -a; . /etc/hr-letters/env; set +a; cd /opt/hr-letters/backend; .venv/bin/python -m app.ops.preflight --url https://hr.example.com --backup-test'
```

It prints `PASS`, `WARN`, `FAIL` or `SKIP` for each item, with the fix under every warning and failure, and exits with `1` if anything failed
(add `--strict` to fail on warnings too, `--json` for a machine-readable report). Run it as the service user, with the production environment loaded,
before you announce the system, after every server change, and after restoring a backup.

| Area | What it checks |
|---|---|
| System | Python 3.12+, not running as root |
| Configuration | Real (non-placeholder) secret of 48+ characters and database password, MySQL, absolute storage and backup paths, no leftover development origins |
| Storage | Storage and backup folders exist, are writable by this user, have free space; template files are present |
| Database | Connects, MySQL 8.0.16+ (MariaDB is flagged), `utf8mb4`, `max_allowed_packet`, schema at the newest migration, at least two administrators |
| Backups | `mysqldump` and `mysql` installed, the newest scheduled backup is recent and succeeded; with `--backup-test`, a throwaway backup is made, verified and deleted |
| PDF | A real DOCX to PDF conversion through LibreOffice, and whether every font your templates use is installed (needs `fontconfig`) |
| Services | systemd units are active, the timer is running, and the service unit has the proxy-header options (the most common launch problem) |
| Public address (`--url`) | The API answers through nginx, HTTPS and certificate expiry, HTTP redirects to HTTPS, security headers, API docs not public, deep links work |

It cannot see two things, and prints a reminder: that real client addresses reach the app (sign in wrongly once and check the activity log shows *your*
address), and that a backup really restores (the drill in the backup guide). `--backup-test` reads the whole database once, so use it off-peak on a large one.
The script only reads and probes; its two write tests (PDF, backup) use a temporary folder that is removed afterwards.

## 6. Pitfalls that cause real incidents

| Symptom | Cause and fix |
|---|---|
| **Everyone is "rate limited" at sign-in, or the activity log shows `127.0.0.1` for everyone.** | The app takes the client address from `X-Forwarded-For`, which only works if the proxy sends it **and** uvicorn trusts it. Use the provided nginx file and start uvicorn with `--proxy-headers --forwarded-allow-ips=127.0.0.1` (the provided unit does). Without this, the 10-per-minute limit applies to *all users together*. |
| nginx returns **504** when generating several documents. | A batch generates up to 25 documents in one request. The provided nginx file allows 600 s; do not lower it. |
| Template upload fails with **413**. | `client_max_body_size` in nginx is smaller than your upload. The provided file allows 6 MB (limit is `MAX_UPLOAD_SIZE`, 5 MB). |
| PDFs look different from the Word file. | Missing fonts on the server. Install them (section 2). |
| PDF conversion fails or hangs. | LibreOffice not installed, or it cannot write its temp directory. Check **System health → PDF converter** (it shows the last error) and `journalctl -u hr-letters`. |
| Browser shows **CORS errors**. | The frontend and API are on different origins. Either serve both through the nginx file (one origin), or set `CORS_ORIGINS` to the exact browser origin (`https://hr.example.com`, including scheme and port). |
| Everybody is signed out after a restart. | `JWT_SECRET_KEY` changed or is missing, so old tokens are rejected. Keep it in the environment file, not generated at start. |
| System health: **Database schema: Behind.** | New code, old database. Run `alembic upgrade head` (section 8). |
| The API documentation is public. | `/api/docs` is served by the framework. The nginx file blocks it; keep that. |
| Login works but the page is blank after an upgrade. | The browser cached an old `index.html`. The nginx file serves it uncached; confirm you rebuilt the frontend. |

## 7. Operating notes

* **Several workers.** The unit starts 2 uvicorn workers. Two things are per-process: the sign-in rate limiter (so the effective limit is roughly
  `LOGIN_RATE_LIMIT_PER_MINUTE` × workers) and the 15-second settings cache (so a Settings change reaches every worker within 15 seconds). Neither
  affects correctness. If you need a strict shared limit, put the limit in nginx (`limit_req`) instead.
* **PDF generation is the heavy part**: each conversion starts LibreOffice (about 3–7 seconds when warm). More workers help concurrency but not speed.
* **Logs**: `journalctl -u hr-letters -f`. The business audit trail is in the app (**Activity logs**), which cannot be edited or deleted.
* **Disk growth**: generated PDFs are stored in the database, so the *database* grows with usage (about 100 KB per document is typical). Watch free space
  on the System health page (it warns below 15% or 2 GB).
* **Time**: the server clock should be accurate (NTP). Dates in the app follow each viewer's own time zone; the database stores UTC.

## 8. Upgrading

Always take a backup first, and keep it until the new version has run for a few days.

```bash
sudo systemctl start hr-letters-backup            # 1. backup (check it succeeded: journalctl -u hr-letters-backup)
cd /opt/hr-letters
sudo -u hrletters git pull                        # 2. new code
sudo -u hrletters backend/.venv/bin/pip install -r backend/requirements.txt
sudo -u hrletters bash -c 'set -a; . /etc/hr-letters/env; set +a; cd backend && .venv/bin/alembic upgrade head'   # 3. migrations
(cd frontend && sudo -u hrletters npm ci && sudo -u hrletters npm run build)                                    # 4. frontend
sudo systemctl restart hr-letters                 # 5. restart
```

Then open **System health**: *Database schema* must say "Up to date" and nothing new should be red.

**Rolling back.** Migrations are not all reversible, so rolling back means restoring the pre-upgrade backup (see
[BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md#restoring)) and checking out the previous code. This is why the backup comes first.

## 9. Security checklist

- [ ] HTTPS only, with a valid certificate; HTTP redirects to HTTPS.
- [ ] `JWT_SECRET_KEY` is 48+ random characters and exists only in the environment file (mode 600/640, not in git).
- [ ] MySQL listens on localhost (or a private network) only; its password is unique to this system.
- [ ] The application runs as `hrletters`, not root; the storage and backup folders are owned by it and not world-readable.
- [ ] `/api/docs` and `/api/openapi.json` are not public (blocked in the nginx file).
- [ ] The seed was run with `--admin-only`, `SEED_ADMIN_PASSWORD` was removed from the environment file afterwards, and the admin password was changed.
- [ ] At least two active administrators.
- [ ] Backups run daily, are copied off the server, and a restore has been tested.
- [ ] The server's operating system receives security updates.
- [ ] The firewall allows only 80/443 (and SSH from where you need it).
