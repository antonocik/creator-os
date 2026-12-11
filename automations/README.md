# Otomasi

Pipeline ini deterministik, jadi otomasi cukup memanggil `creator-os run`.
Pilih salah satu dari tiga jalur di bawah.

## 1. cron

```cron
0 8 * * * cd /opt/creator-os && automations/daily-content.sh >> memory/cron.log 2>&1
```

`daily-content.sh` memuat `.env`, memutar topik dari `config/topics.txt`
(salin dari `config/topics.example.txt`), menjalankan pipeline sampai tahap
`publish`, lalu mencetak ringkasan run.

## 2. systemd timer

`/etc/systemd/system/creator-os.service`:

```ini
[Unit]
Description=Creator OS daily content run
After=network-online.target

[Service]
Type=oneshot
User=creator
WorkingDirectory=/opt/creator-os
ExecStart=/opt/creator-os/automations/daily-content.sh
```

`/etc/systemd/system/creator-os.timer`:

```ini
[Unit]
Description=Run Creator OS every day

[Timer]
OnCalendar=*-*-* 08:00:00
Persistent=true

[Install]
WantedBy=timers.target
```

```bash
sudo systemctl enable --now creator-os.timer
```

## 3. GitHub Actions

`.github/workflows/daily-content.yml` sudah disiapkan: jadwal harian, FFmpeg,
skills, cache `memory/`, dan upload artefak run.

Secret yang dibutuhkan:

| Nama | Isi |
|---|---|
| `OPENAI_API_KEY` | key LLM (OpenAI atau endpoint kompatibel) |
| `POSTIZ_BASE_URL` | `https://api.postiz.com/public/v1` atau instance sendiri |
| `POSTIZ_API_KEY` | API key Postiz |
| `POSTIZ_*_INTEGRATION_ID` | id kanal per platform |

`config/creator.yaml` tidak di-commit (berisi id kanal). Simpan sebagai secret
atau buat saat job berjalan dari template.

## Sebelum menaikkan otomasi ke publikasi

1. Jalankan `publishing.type: draft` minimal tujuh hari.
2. Periksa `runs/<id>/humanized.json` dan `schedule.json`.
3. Baru ubah ke `schedule`, lalu `now` hanya untuk konten yang memang mendesak.
4. Pantau `memory/learnings.jsonl`; kalau engagement turun dua run berturut,
   kembalikan ke `draft` dan perbaiki brief.
