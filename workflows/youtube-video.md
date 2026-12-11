# Workflow: video YouTube dari satu topik

Satu perintah menjalankan kelima langkah:

```bash
creator-os run --topic "AI agents untuk solo founder"
```

| Langkah | Tahap pipeline | Yang dipakai | Perintah manual |
|---|---|---|---|
| 1. Riset | `research` | adapter `last30days`, 3 isu paling rame 30 hari terakhir | `creator-os run --topic "..." --until research` |
| 2. Konsep & naskah | `strategy`, `copy` | skill `content-strategy` + `copywriting`, hook dan deskripsi SEO | `creator-os stage strategy --run <id>` lalu `creator-os stage copy --run <id>` |
| 3. Humanisasi | `humanize` | skill `humanizer` | `creator-os stage humanize --run <id>` |
| 4. Produksi video | `video` | skill `hyperframes`, scaffold HTML, `npx hyperframes render` → `output.mp4` | `creator-os stage video --run <id>` |
| 5. Publikasi | `publish` | upload YouTube (draft atau jadwal) | `creator-os stage publish --run <id>` |

## Yang berbeda dari versi slash command

- **Slash command tidak dipakai.** `/last30days`, `/content-strategy`,
  `/copywriting`, `/humanizer`, `/hyperframes` adalah skill di
  `.agents/skills/`; pipeline memanggilnya sendiri, jadi cukup beri topik.
- **Tidak ada MCP Postiz di workspace ini.** Tahap publish memakai adapter
  YouTube langsung (`YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`,
  `YOUTUBE_REFRESH_TOKEN`) atau REST Postiz kalau `POSTIZ_API_KEY` diisi.
  Untuk platform lain, Postiz tetap jalurnya.

## Durasi dan rasio

Atur di `config/creator.yaml`:

```yaml
video:
  duration_s: 60     # 60 = Shorts, 300 = video 5 menit
  aspect: "9:16"     # 16:9 untuk video panjang
```

Render 5 menit jauh lebih lama daripada 60 detik; untuk jadwal otomatis,
pakai Shorts.

## Jadwal tayang besok 18.00

```yaml
publishing:
  type: schedule
  timezone: Asia/Jakarta
  schedule_slots: ["18:00"]
```

Adapter mengirim `status.publishAt` dalam UTC (18:00 WIB menjadi `11:00:00Z`)
dengan `privacyStatus: private`, karena YouTube hanya menerima jadwal untuk
video private. `video_id` dan slot jadwalnya tercatat di `schedule.json`.

## Yang harus tersedia

| Kebutuhan | Tanpa itu |
|---|---|
| `OPENAI_API_KEY` | naskah memakai jalur deterministik, bukan LLM |
| `YOUTUBE_*` atau `POSTIZ_API_KEY` | publish berhenti di dry-run |
| `node` + `npx hyperframes` | tahap video di-skip |

Satu run penuh memakai satu sandbox run pada automation. Jangan pasang jadwal
5 menit untuk workflow ini: satu video butuh 2-5 menit sendiri.
