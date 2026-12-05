# Резервтік көшіру және қалпына келтіру регламенті

## 1. Не сақталады

| Құрамдас | Әдіс | Архивтегі файл |
|---|---|---|
| PostgreSQL (`course_works`, `similarity_matches`) | `pg_dump --clean --if-exists --no-owner` → gzip | `database.sql.gz` |
| Жүктелген файлдар (`coursecheck_uploads_data` томы) | бөлек уақытша контейнерде `tar czf` (том тек оқу режимінде, `--network none`) | `uploads.tar.gz` |
| Әр файлдың бақылау сомасы | `sha256sum` | `uploads.sha256` |
| Метадеректер | жазбалар/файлдар саны, PostgreSQL нұсқасы, уақыт | `metadata.json` |
| Ішкі бақылау сомалары | SHA-256 | `SHA256SUMS` |

Нәтиже: `backups/coursecheck_backup_YYYY-MM-DD_HH-MM-SS.tar.gz` және `…tar.gz.sha256` (рұқсаттар `600`).
Архивтер Git-ке қосылмайды (`.gitignore`). Ротация: соңғы `BACKUP_KEEP` (әдепкі 14) архив сақталады.

## 2. Тұтастықты тексеру (`./scripts/backup.sh --verify <архив>`)

1. Сыртқы `.sha256` файлы бойынша архивтің SHA-256 сомасы.
2. `gzip -t` — архив пен ішкі файлдардың бүтіндігі.
3. `SHA256SUMS` бойынша ішкі файлдардың сомалары.
4. SQL-дамптың соңында `PostgreSQL database dump complete` маркері бар-жоғы.
5. `uploads.tar.gz` ішіндегі файлдар саны = `uploads.sha256` жолдар саны.

## 3. Қалпына келтіру рәсімі

### 3.1 Қауіпсіз тест режимі (әдепкі) — негізгі ДҚ-ға әсер етпейді
```bash
./scripts/restore.sh latest              # немесе backups/<архив>.tar.gz
./scripts/restore.sh latest --cleanup    # тексерістен кейін тест ортасын жою
```
1. Архив тексеріледі (2-бөлім).
2. Бөлек Compose жобасы `coursecheck-restore` құрылады: өз томдары (`coursecheck-restore_*`), өз желілері, веб-порт `127.0.0.1:8095`.
3. `db` іске қосылып, `database.sql.gz` → `psql -v ON_ERROR_STOP=1`.
4. `web` іске қосылып, `uploads.tar.gz` томға шығарылады.
5. Тексерістер: жазбалар саны (`course_works`, `similarity_matches`) = `metadata.json`; барлық файлдар `sha256sum -c` бойынша `OK`; `/health` = 200; `GET /api/v1/stats` бойынша жұмыстар саны.

### 3.2 Негізгі ортаны қалпына келтіру (апат кезінде)
```bash
./scripts/restore.sh backups/<архив>.tar.gz --target main --yes
```
Алдымен **ағымдағы күйдің қауіпсіздік көшірмесі** автоматты жасалады, содан кейін `web` тоқтатылып, ДҚ мен файлдар ауыстырылады, бақылау сомалары тексеріледі және `web` қайта іске қосылады.

## 4. Тұрақты кесте

**cron (Linux/macOS)** — күн сайын 02:30, `crontab -e`:
```cron
30 2 * * * cd $HOME/devops-soj15-variant34 && ./scripts/backup.sh >> backups/backup.log 2>&1
# Апта сайын (жексенбі 03:00) соңғы архивті оқшауланған ортада тексеру:
0 3 * * 0 cd $HOME/devops-soj15-variant34 && ./scripts/restore.sh latest --cleanup >> backups/restore-test.log 2>&1
```

**launchd (macOS)** — `~/Library/LaunchAgents/kz.coursecheck.backup.plist`:
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>kz.coursecheck.backup</string>
  <key>ProgramArguments</key>
  <array><string>/bin/bash</string><string>-lc</string>
    <string>cd ~/devops-soj15-variant34 &amp;&amp; ./scripts/backup.sh >> backups/backup.log 2>&amp;1</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>2</integer><key>Minute</key><integer>30</integer></dict>
</dict></plist>
```
Қосу: `launchctl load ~/Library/LaunchAgents/kz.coursecheck.backup.plist`.
(Кесте жүйеге автоматты орнатылмайды — оны пайдаланушы өзі қосады.)

| Саясат | Мәні |
|---|---|
| Жиілігі | күн сайын 02:30 (RPO ≤ 24 сағ) |
| Сақтау мерзімі | соңғы 14 архив (≈ 2 апта) |
| Қалпына келтіру тесті | апта сайын, оқшауланған ортада |
| Офсайт көшірме (ұсыныс) | `backups/` папкасын шифрланған сыртқы дискіге / бұлтқа синхрондау |

## 5. Нақты тест нәтижесі (2026-12-06)

| Қадам | Нәтиже | Дәлел |
|---|---|---|
| Демо-деректер | 12 жұмыс, 12 файл (PDF/DOCX/TXT) | `docs/evidence/16-seed-demo.txt` |
| Резервтік көшірме | `coursecheck_backup_2026-12-06_03-38-17.tar.gz` (256 КБ), тұтастық тексерісі OK | `docs/evidence/19-backup.txt` |
| Бүлінген архивті анықтау | 4 байт өзгертілгенде SHA-256 сәйкессіздігі анықталды, exit=1 | `docs/evidence/19-backup-tamper-test.txt` |
| Оқшауланған ортаға қалпына келтіру | `course_works` 12/12, `similarity_matches` 27/27 | `docs/evidence/20-restore-test.txt` |
| Файлдардың бақылау сомалары | 12/12 `OK` | `docs/evidence/20-restore-test.txt` |
| Қалпына келтірілген қосымша | `/health` = ok, API бойынша 12 жұмыс, http://localhost:8095 | `docs/screenshots/20-restored-site.png` |
| Негізгі орта | өзгеріссіз (12 жұмыс) | `docs/evidence/19-backup-tamper-test.txt` |
