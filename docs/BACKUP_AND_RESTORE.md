# Backup and restore guide

> **Tested vs. not tested.** The backup tool (`python -m app.ops.backup`) is covered by automated tests, and a full create → verify → damage →
> restore drill was run against SQLite. The **MySQL path** (`mysqldump` / `mysql`) is tested only with stand-in programs, because no MySQL
> server was available during development. **Run the restore drill in section 6 on your own server before you rely on it.**

## 1. What must be backed up

| Part | Where it lives | In the backup tool? |
|---|---|---|
| Records **and every generated PDF** | database (`letters.pdf_data`) | Yes: `database.sql.gz` (MySQL) or `database.sqlite.gz` |
| Template DOCX files | `STORAGE_PATH/templates/` | Yes: `storage.tar.gz` |
| Secrets (`/etc/hr-letters/env`, notably `JWT_SECRET_KEY` and the DB password) | server | **No.** Store them in your password manager / secrets vault. |
| Server configuration (nginx, systemd units) | server | **No.** They are in `deploy/` in the repository. |
| Application code | repository | **No.** Reinstall from git. |

The PDFs are inside the database, so there is no separate "PDF folder" to forget. Templates are the opposite: they are *not* in git, so the storage
archive is essential.

## 2. How a backup works

One run creates one folder in `BACKUP_DIR`:

```
hrl-20261123-023004/
  database.sql.gz        (or database.sqlite.gz)
  storage.tar.gz
  manifest.json          sizes, SHA-256 of each file, app version, schema revision, record counts
LATEST.json              outcome of the most recent attempt (read by the System health page)
```

* It is built in a `.partial` folder, **verified**, and only then renamed. A crash never leaves something that looks like a good backup.
* A second backup cannot start while one is running (lock file; a lock older than 6 hours is treated as stale).
* MySQL dumps use `--single-transaction`, so the application keeps running and the dump is consistent. The dump must end with the
  `-- Dump completed` marker or it is rejected.
* The database password is passed through the environment, never on a command line (where `ps` could show it).
* The `--keep N` option deletes the oldest backups beyond the newest N, **only after** the new one succeeded.

Commands (run with the environment loaded, as in the deployment guide):

```bash
python -m app.ops.backup create [--dir DIR] [--keep N] [--no-storage]
python -m app.ops.backup list   [--dir DIR]
python -m app.ops.backup verify /var/backups/hr-letters/hrl-20261123-023004
python -m app.ops.backup restore /var/backups/hr-letters/hrl-20261123-023004 --yes [--skip-db] [--skip-storage]
```

Exit codes: `0` success, `1` failure, `2` restore refused because `--yes` was missing.

## 3. Scheduling

The provided timer makes a backup daily at about 02:30 and keeps the newest 14 (`deploy/hr-letters-backup.*`, see the deployment guide, 4.9).

```bash
systemctl list-timers hr-letters-backup          # when is the next run?
journalctl -u hr-letters-backup -n 50            # what happened last time?
```

**Monitoring.** *Admin → System health → Backups* reads `LATEST.json`:

| Shown | Meaning |
|---|---|
| Healthy | Newest backup succeeded and is less than 26 hours old. |
| Warning | Newest backup is 26–72 hours old: a run was missed. |
| Problem | Newest backup is older than 72 hours, or the last attempt failed (the error is shown). |
| Not checked / unknown | `BACKUP_DIR` is not set, or no backup has been made yet. |

Add an external alert as well (for example, email on `systemctl` failure of `hr-letters-backup.service`): if the server is down, the health page is down too.

## 4. Offsite copies (do not skip this)

A backup on the same disk as the database does not survive losing the disk, the server, or a ransomware attack. Copy backups elsewhere:

* Uncomment and adapt the `ExecStartPost=` rclone line in `hr-letters-backup.service`, or sync with `rsync`/object storage on your own schedule.
* **Encrypt before it leaves your control.** The backup contains personal data (names, salaries, addresses). Use an encrypted bucket or encrypt the folder
  (`age`, `gpg`) and keep the key separately from the backups.
* Keep restricted permissions on `BACKUP_DIR` (the unit's user only).
* Suggested retention: daily for 14 days on the server; weekly and monthly copies offsite for as long as your policy requires.

**What you can lose.** With one daily backup, a disaster loses up to 24 hours of changes (your *recovery point*). Run the timer more often if that is too
much. The restore itself takes minutes for a small organization; plan on an hour including reinstalling the server if it is gone (your *recovery time*).

## 5. Restoring

A restore **replaces** the current database and template files with the backup's. Be certain that is what you want.

1. **Stop the application** so nothing writes during the restore: `sudo systemctl stop hr-letters`.
2. **Check the backup**: `python -m app.ops.backup verify <backup>`. (Restore also verifies first and refuses a damaged backup.)
3. **Restore**:
   ```bash
   sudo -u hrletters bash -c 'set -a; . /etc/hr-letters/env; set +a; cd /opt/hr-letters/backend; .venv/bin/python -m app.ops.backup restore /var/backups/hr-letters/hrl-YYYYmmdd-HHMMSS --yes'
   ```
   * The database engine must match (a MySQL backup restores into MySQL only); otherwise it is refused.
   * The existing storage folder is **not deleted**: it is moved aside with a `.pre-restore-<time>` suffix next to it, and (SQLite) the old
     database file is kept the same way. Delete these once you are satisfied.
   * For MySQL the dump drops and recreates the tables it contains. The database user needs the privileges from the deployment guide.
4. **Bring the schema to the running code's version**, in case the backup is older than the code:
   `alembic upgrade head`.
5. **Start**: `sudo systemctl start hr-letters`, then check *System health*.
6. Everyone's sessions: if `JWT_SECRET_KEY` is unchanged, people stay signed in; restored accounts keep their old password hashes. If you suspect the
   incident involved stolen credentials, change the secret (signs everyone out) and reset the affected passwords.

**Restoring onto a new server**: follow the deployment guide sections 2–4.4 (packages, MySQL database and user, code, environment file with the **same**
`JWT_SECRET_KEY` if you want sessions to survive), skip the seed, copy the backup folder over, then do steps 2–5 above.

### Partial recoveries

| Need | Do |
|---|---|
| Templates only (a file was deleted or overwritten) | `restore <backup> --yes --skip-db` |
| Database only | `restore <backup> --yes --skip-storage` |
| One employee / one letter back | Restore the backup onto a **separate scratch database** (point `DATABASE_URL` at it), export what you need, and re-enter or re-upload it. There is no per-record restore, and restoring over the live database would also roll back everything done since. |

## 6. Restore drill (do this once now, then every quarter)

Do it on a scratch machine or a scratch database, never first on production.

1. Make a backup: `systemctl start hr-letters-backup`, confirm *System health → Backups* is healthy.
2. On the scratch environment: install the app, set a scratch `DATABASE_URL`/`STORAGE_PATH`, copy the backup over, run `verify`, then `restore --yes`.
3. Run `alembic upgrade head`, start the app, and sign in with a real account.
4. Open a previously generated PDF, and **generate a new one from an uploaded template** (this proves both halves came back).
5. Write down how long it took and anything you had to look up. Fix this guide where it was wrong.

## 7. What is deliberately not backed up

* The application's logs (use the system journal) and the temporary conversion files.
* `JWT_SECRET_KEY` and the database password (see section 1).
* Anything outside `STORAGE_PATH` and the database. If you stored other files in the storage folder, they are included; files elsewhere are not.

## 8. Troubleshooting

| Message / symptom | Likely cause |
|---|---|
| `mysqldump: command not found` | Install the MySQL client package, or set `MYSQLDUMP_BIN` (and `MYSQL_BIN`) to the full path in the environment file. |
| `Access denied` / `PROCESS privilege` | The DB user needs `SELECT, LOCK TABLES, SHOW VIEW, TRIGGER` on the database (all privileges on it, as in the deployment guide, cover this). `--no-tablespaces` is already used so `PROCESS` is not needed. |
| `the dump is incomplete (no completion marker)` | `mysqldump` was cut off (out of disk, killed, timeout). Free space and re-run; the failed attempt is not kept. |
| `Another backup is running (lock file present)` | A run is in progress, or a crashed run left `.backup.lock`. It is ignored after 6 hours; delete it by hand if you are sure nothing is running. |
| Backups warn *Problem* but the timer runs | Read the error on the health page and `journalctl -u hr-letters-backup`. Typical: disk full, wrong permissions on `BACKUP_DIR`, password changed. |
| `verify` reports a checksum mismatch | The copy is damaged (bad transfer or disk). Use another backup; check your offsite copy process. |
| Restore refused: engine mismatch | The backup is SQLite and the target is MySQL (or the reverse). There is no conversion; restore into the same engine. |
| Out of space | Each backup holds a full copy (PDFs dominate). Lower `--keep`, or move old backups offsite. |
