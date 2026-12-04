# Running the backend on an old office PC

A guide for this layout: the **frontend** stays on GoDaddy shared hosting, the **backend** (API and PDF conversion) runs on a spare PC in your
office, and **Cloudflare Tunnel** (free) makes the PC reachable over HTTPS without opening any port on your router.

```
 Browser ──► GoDaddy shared hosting         (React files only, e.g. https://hr.example.com)
    │
    └──────► https://api.example.com ──► Cloudflare ══tunnel══► old PC: FastAPI + LibreOffice + MySQL
```

> **Status.** This guide was written from the project's own deployment guide and from general knowledge of Ubuntu, MySQL and Cloudflare. It was not
> run on a real machine, and Cloudflare's screens change. Follow it on the PC, run the rehearsal script (step 9), and fix what it reports.

## 0. What this machine can and cannot do

Measured against the specifications you gave (Core 2 Duo E7400, 4 GB, 512 GB hard disk). These are estimates, not benchmarks.

| | Expectation |
|---|---|
| Pages, lists, exports | Fine for a small office (about 5 to 15 people). |
| One PDF conversion | Roughly 10 to 30 seconds. The app converts **one at a time** (`PDF_MAX_CONCURRENT=1`) so memory is never exhausted. |
| Disk | A hard disk is slow and, being old, is the most likely part to fail. **Fit an SSD** (a cheap 120 to 256 GB one) if you can. |
| Risk | One old disk, no spare parts, home or office power and internet. **Backups to a second place are not optional** (step 8). |

If this holds real HR records, plan to move to a small rented server later. Nothing in this guide locks you in: the same steps work there.

## 1. Before you start: three decisions

1. **Domain on Cloudflare.** A Cloudflare Tunnel needs the domain's DNS to be managed by Cloudflare (free plan). If your domain is registered at
   GoDaddy you keep it there, but you change its **nameservers** to Cloudflare's. Cloudflare then answers for the whole domain, so copy every existing
   DNS record first (the website, email `MX` and `TXT` records), or the website and email will break. Cloudflare's setup does an import for you; check it.
2. **Where the database lives.** Two choices:

   | | Database on the PC (recommended) | Database on GoDaddy |
   |---|---|---|
   | Works if | Always | GoDaddy allows *Remote MySQL* and your office IP never changes |
   | Problem | Uses about 1 GB of the 4 GB | Office IPs usually change, so the allow-list breaks. Your existing server reported MariaDB 10.11 with `latin1`; the app is built for **MySQL 8.0.16+ with `utf8mb4`** and has not been tested on MariaDB. |
   | Speed | Fast (same machine) | Slower (every query crosses the internet) |

   This guide uses the database on the PC. Export your current data first if you need it (step 10).
3. **Two host names.** For example the website `hr.example.com` (GoDaddy) and the API `api.example.com` (the tunnel).

## 2. Prepare the PC

1. Install **Ubuntu Server 24.04 LTS (64-bit)**. It needs 24.04 because the app wants Python 3.12. Choose the *minimal* install and tick *OpenSSH server*.
2. In the BIOS, set **Restore on AC power loss = Power on**, so the PC starts again after a power cut. Turn off sleep.
3. Update, add a swap file as a safety net on 4 GB, and install the monitoring tool for the disk:

```bash
sudo apt update && sudo apt -y full-upgrade
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
sudo apt install -y smartmontools unattended-upgrades ufw
sudo ufw default deny incoming && sudo ufw allow OpenSSH && sudo ufw enable      # nothing else needs to be open
sudo smartctl -H /dev/sda                                                          # disk health; PASSED is what you want
```

Keep the PC on a **UPS** if you can, and somewhere cool and dusty-free.

## 3. Install the application

Follow **[DEPLOYMENT.md](DEPLOYMENT.md) sections 3 and 4.1 to 4.7** for the packages, the MySQL database, the application, configuration, the schema
and the administrator account, and the API service. **Skip nginx and certbot (4.8)**: the tunnel provides HTTPS. Use these values in
`/etc/hr-letters/env`:

```ini
DATABASE_URL=mysql+pymysql://hr_letters:<password>@127.0.0.1:3306/hr_letters?charset=utf8mb4
JWT_SECRET_KEY=<48+ random characters>
STORAGE_PATH=/var/lib/hr-letters/storage
BACKUP_DIR=/var/backups/hr-letters
CORS_ORIGINS=https://hr.example.com
PDF_MAX_CONCURRENT=1
SOFFICE_TIMEOUT_SECONDS=240
```

* `CORS_ORIGINS` must be exactly the address of the website on GoDaddy (scheme and host, no trailing slash). If it is wrong, the browser blocks every call.
* `SOFFICE_TIMEOUT_SECONDS=240` gives the slow CPU more time per conversion.
* Keep MySQL listening on `127.0.0.1` only. In `/etc/mysql/mysql.conf.d/mysqld.cnf` consider `innodb_buffer_pool_size = 256M` so MySQL stays small.
* Install the fonts your templates use (DEPLOYMENT.md, section 2), then check each template with **preview** in the app.
  For Word's default fonts install the free look-alikes: `sudo apt install -y fonts-crosextra-carlito fonts-crosextra-caladea`
  (Calibri and Cambria; `fonts-liberation` already covers Arial, Times New Roman and Courier New). Without them LibreOffice substitutes the much
  wider DejaVu fonts, and letters change shape and page breaks. Tahoma and Verdana have no free equivalent: change the template font, or map
  Tahoma to Liberation Sans with a fontconfig alias.

Check that the API answers on the PC: `curl -s http://127.0.0.1:8000/api/health`.

## 4. Create the tunnel

In the Cloudflare dashboard: **Zero Trust → Networks → Tunnels → Create a tunnel → Cloudflared**, name it (for example `hr-api`). Cloudflare shows an
install command with a token. Run it on the PC; it installs `cloudflared` as a service that starts at boot.

Then add a **public hostname** to the tunnel:

| Field | Value |
|---|---|
| Subdomain / domain | `api` / `example.com` |
| Service type | `HTTP` |
| URL | `localhost:8000` |

Cloudflare creates the DNS record for `api.example.com` itself. Test from any computer: `https://api.example.com/api/health` should show `{"status":"ok"}`.

The API service must pass proxy headers so the app sees the real visitor address (this matters for the sign-in rate limit and the activity log).
`deploy/hr-letters.service` already starts uvicorn with `--proxy-headers --forwarded-allow-ips=127.0.0.1`; keep both flags (the tunnel connects from the
PC itself, so `127.0.0.1` is the proxy to trust).

**Use one worker on this PC.** The service file starts `--workers 2`, and the PDF limit is counted *per worker process*, so two workers would allow two
conversions at once and use more memory. In `/etc/systemd/system/hr-letters.service` change `--workers 2` to `--workers 1`, then
`sudo systemctl daemon-reload && sudo systemctl restart hr-letters`. (The sign-in rate limit is also per worker, so one worker makes it exact.)

## 5. Build and upload the frontend

On any computer with Node 20 or newer (it does not have to be the PC):

```bash
cd frontend
echo "VITE_API_URL=https://api.example.com" > .env.production
npm ci
npm run build
```

Upload the contents of `frontend/dist/` (not the folder itself) into the website folder in GoDaddy's File Manager, usually `public_html`.
React uses client-side routes, so add a `.htaccess` file next to `index.html` so that a refresh on `/admin/employees` does not give a 404:

```apache
RewriteEngine On
RewriteBase /
RewriteRule ^index\.html$ - [L]
RewriteCond %{REQUEST_FILENAME} !-f
RewriteCond %{REQUEST_FILENAME} !-d
RewriteRule . /index.html [L]
```

Rebuild and re-upload after every release, because the API address is baked into the build.

## 6. Lock down who can reach it

* No inbound ports are open (`ufw` allows only SSH on the local network). Do **not** forward ports on the router.
* Add a Cloudflare rule to rate-limit `api.example.com/api/auth/*` (**Security → WAF → Rate limiting**), on top of the app's own limit.
* Optional but good: in **Zero Trust → Access** protect `api.example.com` only if every visitor has a Cloudflare identity. It would also block
  normal sign-ins from your staff, so leave it off unless you know you need it.
* SSH: use a key, set `PasswordAuthentication no` in `/etc/ssh/sshd_config`, and keep SSH on the office network only.

## 7. What happens when the PC is off or the line is down

The website on GoDaddy still loads, but every action fails with a network error until the PC and the connection are back. Tell staff what to expect, and
check the **System health** page in the app after any outage. Consider a free uptime check (for example UptimeRobot) on `https://api.example.com/api/health`
so you hear about an outage before your users do.

## 8. Backups

Follow DEPLOYMENT.md 4.9 for the daily backup timer, then **copy backups off this machine**, because the same disk holds the live data:

```bash
sudo apt install -y rclone         # then `rclone config` to add a cloud drive, or mount an external USB disk at /mnt/backup
sudo tee /etc/cron.d/hr-backup-copy <<'EOF'
30 3 * * * root rclone copy /var/backups/hr-letters remote:hr-letters-backups --max-age 3d
EOF
```

Prove it works once: restore the newest backup onto another computer using [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md). A backup that was never restored is a hope.

## 9. Rehearse before real use

```bash
cd /opt/hr-letters/backend
sudo -u hrletters bash -c 'set -a; . /etc/hr-letters/env; set +a; .venv/bin/python -m app.ops.preflight --url https://api.example.com'
```

Fix every FAIL, read every WARN. Then, in a browser on another network (for example a phone on mobile data):

1. Open `https://hr.example.com`, sign in, and create a request.
2. Generate a PDF and time it. Anything over about 60 seconds means the CPU is too slow for your template; simplify the template or move to a faster machine.
3. Start two PDFs at the same moment from two browsers. The second should wait and then succeed, not fail.
4. Pull the network cable for a minute, then plug it back in. The tunnel should reconnect by itself.
5. Reboot the PC. Everything should come back without you touching it.

## 10. Moving your existing data

If the system already holds real data (for example in the GoDaddy database), export it before switching, with the backup tool or `mysqldump` from that
server, and import it into the PC's MySQL. Because that server reports MariaDB with `latin1`, check names with accents or non-English letters after the
import. If you have no real data yet, start empty with `alembic upgrade head` and `python -m app.seed --admin-only`.

## 11. Troubleshooting

| Symptom | Likely cause |
|---|---|
| Browser says "network error" or CORS error | `CORS_ORIGINS` does not match the website address exactly, or the website was built without `VITE_API_URL`. |
| `502`/`1033` page from Cloudflare | `cloudflared` or the API service is not running: `systemctl status cloudflared hr-letters`. |
| "The PDF converter is busy" | Several people generated PDFs together. Wait a minute, or raise `PDF_QUEUE_WAIT_SECONDS`; with more memory raise `PDF_MAX_CONCURRENT`. |
| PDFs time out | CPU too slow: raise `SOFFICE_TIMEOUT_SECONDS`, simplify the template, or use a faster machine. |
| Out-of-memory kills in `journalctl` | Database or concurrency too large for 4 GB: keep `PDF_MAX_CONCURRENT=1` and `innodb_buffer_pool_size` small. |
| Refreshing a page on the website gives 404 | The `.htaccess` file from step 5 is missing. |
| Everyone sees the PC's own address in the activity log | `--proxy-headers` or `--forwarded-allow-ips` is missing on the API service. |
| Two PDFs run at once and memory is tight | The service still has `--workers 2`; the PDF limit applies per worker. Use `--workers 1`. |
