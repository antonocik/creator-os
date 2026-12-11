# Creator OS

Satu agent yang menyambungkan lima proyek jadi pipeline konten yang jalan sendiri:
riset tren → strategi & copy → humanisasi → video → jadwal publikasi → belajar dari analytics.

```mermaid
flowchart LR
    A[last30days<br/>riset 30 hari] --> B[marketingskills<br/>brief + copy]
    B --> C[humanizer<br/>hapus jejak AI]
    C --> D[hyperframes<br/>render MP4]
    D --> E[postiz<br/>jadwal & publikasi]
    E --> F[(analytics)]
    F -->|learnings.jsonl| B
```

Setiap tahap menulis satu artefak JSON di `runs/<run-id>/`. Tidak ada tahap yang
menyembunyikan kegagalan: kalau tool tidak ada, pipeline berhenti atau jatuh ke
fixture dan menulis peringatan.

Situs hasil pipeline: https://antonocik.github.io/creator-os/

## Komponen

| Repo | Peran di pipeline | Cara dipanggil |
|---|---|---|
| [mvanhorn/last30days-skill](https://github.com/mvanhorn/last30days-skill) | Riset Reddit, X, YouTube, TikTok, HN, Polymarket, dll. | `python skills/last30days/scripts/last30days.py "<topik>" --emit json` |
| [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) | Dokumen strategi, copywriting, aturan platform | Dibaca sebagai prompt oleh LLM |
| [blader/humanizer](https://github.com/blader/humanizer) | Menghapus pola tulisan AI tanpa menghilangkan klaim | Prompt + `audit()` deterministik |
| [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) | HTML/CSS/JS → MP4 dengan caption | `npx hyperframes render <project> --json` |
| [gitroomhq/postiz-app](https://github.com/gitroomhq/postiz-app) | Jadwal & publikasi ke 30+ kanal, analytics | REST `POST /public/v1/posts`, `GET /analytics/{id}` |

## Mulai

```bash
pip install -e .
scripts/install_skills.sh          # clone 4 repo skill; tambah --with-postiz untuk self-host
creator-os init                    # buat config/creator.yaml
$EDITOR config/creator.yaml        # isi brand, platform, integration id
cp .env.example .env && $EDITOR .env
creator-os doctor --probe
creator-os run --topic "AI agents untuk solo founder" --until publish
```

Coba tanpa API key sama sekali:

```bash
creator-os run --topic "AI agents untuk solo founder" --offline --dry-run
```

Mode `--offline` memakai fixture riset dan penulisan deterministik. Mode
`--dry-run` menyusun payload Postiz tanpa mengirim apa pun.

## Perintah

| Perintah | Fungsi |
|---|---|
| `creator-os init` | Salin contoh config dan buat direktori |
| `creator-os run --topic "..."` | Jalankan pipeline penuh |
| `creator-os run ... --until copy` | Berhenti setelah tahap tertentu |
| `creator-os stage video --run <id>` | Jalankan ulang satu tahap |
| `creator-os status [--run <id>]` | Ringkasan run |
| `creator-os site --out docs` | Render artefak run jadi situs statis |
| `creator-os channels` | Daftar kanal Postiz + integration id |
| `creator-os doctor --probe` | Cek tool, skill, config, kanal |

Opsi `run`: `--offline`, `--dry-run`, `--strict` (gagal alih-alih fallback),
`--force` (abaikan cache), `--from <stage>`, `--until <stage>`, `--run-id <id>`.

## Tahapan

| Tahap | Artefak | Isi |
|---|---|---|
| `research` | `research.json` | tren + skor + kutipan + sumber |
| `strategy` | `brief.json` | angle, promise, key points, proof, CTA |
| `copy` | `copy.json` | copy per platform, sudah dipotong ke limit |
| `humanize` | `humanized.json` | copy final + audit sebelum/sesudah |
| `video` | `video.json` | rencana video; `rendered` kalau MP4 jadi |
| `publish` | `schedule.json` | id post / draft per platform |
| `analyze` | `analytics.json` | metrik + engagement rate |

`video/index.html` yang ada adalah komposisi starter hasil demo (9:16, 15 detik,
empat scene). Ganti copy-nya sesuai brief, lalu render ulang dengan
`creator-os stage video --run <id>`. Kontraknya: setiap scene punya
`class="clip"`, `data-start`, dan `data-duration`.

Idempoten: jalankan ulang `--run-id` yang sama, tahap yang artefaknya sudah ada
dilewati, dan platform dengan konten yang sama tidak dipublikasikan dua kali.

## Konfigurasi

Semua di `config/creator.yaml` (contoh lengkap: `config/creator.example.yaml`).
`${VAR}` dibaca dari environment, `${VAR:-default}` punya nilai cadangan.

- `brand` — nama, niche, audiens, voice, sampel tulisan, kata terlarang.
- `platforms[]` — platform, `integration_id`, `media`, `settings` khusus provider.
- `research` — sumber, jumlah tren, fixture untuk mode offline.
- `strategy` — dokumen marketingskills yang dipakai tiap tahap.
- `video` — direktori proyek, kualitas, durasi, `media_base_url`.
- `publishing` — `draft` / `schedule` / `now`, timezone, slot jam.
- `limits` — batas karakter per platform.

`media_base_url` wajib diisi kalau video mau dilampirkan ke Postiz, karena Postiz
mengambil media lewat URL publik.

## Otomasi

Tiga pilihan, semuanya memanggil perintah yang sama:

```bash
# cron: setiap hari 08:00, topik berputar dari config/topics.txt
0 8 * * * cd /path/ke/creator-os && automations/daily-content.sh >> memory/cron.log 2>&1
```

- `automations/daily-content.sh` — cron/systemd.
- `.github/workflows/daily-content.yml` — GitHub Actions terjadwal.
- `automations/README.md` — contoh unit systemd dan catatan rahasia.

### Automation di OpenHands

`plugins/creator-automation` adalah plugin spec (runner `script`, tanpa percakapan
agen) yang dipakai tiga automation di
https://app.all-hands.dev/canvas/automations:

| Automation | Jadwal | Mode | Isi |
|---|---|---|---|
| Creator OS · health check situs | tiap 5 menit | `health` | cek beranda, `/docs/`, dan CSS publik; status disimpan di KV |
| Creator OS · copy tiap 5 menit | tiap 5 menit | `pipeline_light` | riset → copy → humanize → publish tanpa video, topik berputar |
| Creator OS · pipeline penuh tiap 6 jam | 00/06/12/18 WIB | `pipeline_full` | semua tahap termasuk render video |

Tanpa `OPENAI_API_KEY` pipeline berjalan deterministik (fixture); tanpa
`POSTIZ_API_KEY` publikasi jadi dry-run dan render video dilewati. Tambahkan
secret itu lewat Settings -> Secrets supaya automation benar-benar menerbitkan.

Untuk publikasi otomatis, ubah `publishing.type` menjadi `schedule`. Mulai dari
`draft` selama seminggu pertama dan periksa hasilnya.

## YouTube

Dua jalur, pilih satu:

1. **Lewat Postiz** — hubungkan channel di Postiz, lalu simpan
   `POSTIZ_API_KEY` dan `POSTIZ_YOUTUBE_INTEGRATION_ID`. Semua platform lain
   ikut jalur ini.
2. **Upload langsung** — tanpa Postiz. Buat OAuth client tipe *Desktop app* di
   Google Cloud, aktifkan *YouTube Data API v3*, lalu:

   ```bash
   python3 scripts/youtube_refresh_token.py \
       --client-id "$YOUTUBE_CLIENT_ID" --client-secret "$YOUTUBE_CLIENT_SECRET"
   ```

   Login dengan akun pemilik channel, lalu simpan tiga nilai yang dicetak
   (`YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`).

Kalau ketiganya ada, tahap publish mengunggah MP4 hasil render langsung ke
channel dan menulis `video_id` ke `schedule.json`.

Alur lima langkahnya (riset -> naskah -> humanisasi -> video -> publikasi),
beserta perintah manual tiap tahap dan cara menjadwalkan tayang, ada di
[`workflows/youtube-video.md`](workflows/youtube-video.md). `publishing.type: draft`
mengunggah sebagai **private** supaya kamu bisa review dulu; `now` mengunggah
sebagai public.

## Situs publik (GitHub Pages)

https://antonocik.github.io/creator-os/

`creator-os site` merender artefak run menjadi situs statis: beranda, satu
halaman per run, status tahap, copy per platform dengan hitungan karakter,
poster dan video, jadwal, serta analytics.

```bash
creator-os site --out docs            # semua run, terbaru di atas
creator-os site --out docs --run <id> # satu run saja
make site
```

Hasilnya di-commit ke `docs/`. Karena Pages repo ini menyajikan root `main`,
`creator-os site` juga menulis `index.html` di root yang menunjuk ke `docs/`
(plus `.nojekyll`), sehingga https://antonocik.github.io/creator-os/ langsung
menampilkan dashboard tanpa mengubah setting Pages. Kalau kamu lebih suka sumber
`/docs`, ubah Settings -> Pages -> Deploy from a branch -> `main` / `docs`; shim
root otomatis diabaikan.

Semua tautan relatif, jadi situs tetap jalan di subpath `/creator-os/`. Video dan
poster ikut masuk `docs/assets/`; `.gitignore` mengecualikan `*.mp4` secara umum
dengan pengecualian khusus untuk folder itu.

## Keamanan dan biaya

- Pipeline tidak pernah mempublikasikan tanpa `publishing.type`; default `draft`.
- Semua kredensial lewat environment. Tidak ada token di config yang di-commit.
- Biaya keluar hanya dari LLM (`OPENAI_API_KEY`) dan tool berbayar opsional di
  last30days. Reddit, HN, GitHub, Polymarket, arXiv gratis tanpa key.
- `hyperframes` butuh Node 22.19+, FFmpeg, dan Chrome untuk render lokal.

## Lisensi

Kode glue di repo ini MIT. Empat proyek upstream tidak di-vendor, hanya di-clone
oleh `scripts/install_skills.sh`, dan tetap memakai lisensinya masing-masing:

| Proyek | Lisensi |
|---|---|
| last30days-skill | MIT |
| marketingskills | MIT |
| humanizer | MIT |
| hyperframes | Apache-2.0 |
| postiz-app | AGPL-3.0 |

Postiz dipanggil lewat REST API, jadi AGPL-nya tidak menular ke kode ini. Kalau
kamu memodifikasi dan menjalankan Postiz sendiri, kewajiban AGPL berlaku untuk
instance Postiz-mu.

## Struktur

```
src/creator_os/
  cli.py            perintah creator-os
  pipeline.py       urutan tahap, cache, status
  stages/           research, strategy, copy, humanize, video, publish, analyze
  adapters/         last30days, hyperframes, postiz, skills
  humanize.py       audit pola AI + rewrite deterministik
  site.py           render artefak run jadi situs statis
tests/              63 test, termasuk pipeline offline end-to-end
docs/               situs yang disajikan GitHub Pages
```

## Test

```bash
python -m pytest
```

Test memakai executable palsu di PATH dan server HTTP lokal, bukan mock library:
jalur subprocess dan HTTP yang sebenarnya tetap dieksekusi.
