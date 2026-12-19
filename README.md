# Chinese with Lumi — Interactive Chinese Graded Reader

![Chinese with Lumi](channels4_banner.jpg)

🌐 **Live Site:** https://chinesewithlumi.online  
📺 **Companion Transcriptions for the YouTube channel _Chinese with Lumi_** (HSK 1–3 · Mandarin Chinese · Pinyin · English & Español)

A static, mobile-first web app for studying Mandarin Chinese stories and dialogues with tone-colored characters, toggleable Pinyin and bilingual translations (English / Spanish), tap-to-lookup word cards, isolated vocabulary audio, and synchronized continuous playback.

---

## Season 1 · Lumi & Kai (`S1 [Lumi & Kai | Learn Chinese Through Manga Stories]`)

| Chapter | Title (EN / ES) | Level | Format | Live URL |
| :--- | :--- | :--- | :--- | :--- |
| **Chapter 1** | Lumi's Daily Life & Hobbies / La vida diaria y pasatiempos de Lumi | HSK 1–2 | 61 lines · Synced continuous audio, word lookup & Anki `.apkg` | https://chinesewithlumi.online/chapter-1/ |
| **Chapter 2** | Lumi Meets Kai at a Café / Lumi conoce a Kai en una cafetería | HSK 1–2 | 87 lines · Synced continuous audio, word lookup & Anki `.apkg` | https://chinesewithlumi.online/chapter-2/ |
| **Chapter 3** | Sunday Lunch / El almuerzo del domingo | HSK 1–3 | 160 lines · Synced continuous audio, word lookup & Anki `.apkg` | https://chinesewithlumi.online/chapter-3/ |
| **Chapter 4** | First Time in Beijing / Primera vez en Pekín | HSK 1–2 | 119 lines · Synced continuous audio, word lookup & Anki `.apkg` | https://chinesewithlumi.online/chapter-4/ |
| **Chapter 5** | First Chinese Class / La primera clase de chino | HSK 1–2 | 138 lines · Synced continuous audio, word lookup & Anki `.apkg` | https://chinesewithlumi.online/chapter-5/ |
| **Chapter 6** | Supermarket Chinese Test / Examen de chino en el supermercado | HSK 1–3 | 154 lines · Synced continuous audio, word lookup & Anki `.apkg` | https://chinesewithlumi.online/chapter-6/ |

---

## Interactive Reader Features (Chapters 1–6)

- **Bidirectional Audio-Text Sync:** Character- and word-level timestamps aligned against a single continuous CBR MP3 (`audio.mp3`), highlighting the active line and character in real time with optional auto-scroll.
- **Tap-to-Seek & Sticky Mobile Player:** Tap any sentence bullet to jump directly there; adjust playback speed (`0.75x`, `1.0x`, `1.25x`) and scrub freely (`Blob` preload ensures exact seeking even on simple static HTTP servers).
- **Word Popover & Isolated Pronunciation (`🔊`):** Tap any Chinese word for Pinyin, tone breakdown, EN/ES definition, HSK level badge, `🔊` isolated word pronunciation (from `vocab-audio/`), **Listen from here**, and **Repeat sentence**.
- **Study Mode & Tone Colors:** Toggle tone colors (1st Red, 2nd Amber, 3rd Green, 4th Blue, Neutral Gray), hide Pinyin or translations globally, and tap `👁` per line to peek individually.
- **Bilingual UI (EN / ES):** Switch all interface labels, definitions, and story translations between English and Español, plus an optional floating YouTube mini-player.
- **Downloadable Anki Decks (`.apkg`):** Each chapter includes a ready-to-import Anki flashcard package (HSK story cards with illustrations, cloze deletion, sentence audio & isolated word audio).
- **Light & Dark Mode:** Follows system `prefers-color-scheme` automatically.

---

## Repository Structure

```text
Chinese-Study-/
├── index.html                  # Homepage, Tone Color Guide & chapter directory
├── chapter-1/                  # Chapter 1 interactive reader, audio.mp3, data.json & .apkg
├── chapter-2/                  # Chapter 2 interactive reader, audio.mp3, data.json & .apkg
├── chapter-3/                  # Chapter 3 interactive reader, audio.mp3, data.json & .apkg
├── chapter-4/                  # Chapter 4 interactive reader, audio.mp3, data.json & .apkg
├── chapter-5/                  # Chapter 5 interactive reader, audio.mp3, data.json & .apkg
├── chapter-6/                  # Chapter 6 interactive reader, audio.mp3, data.json & .apkg
├── vocab-audio/                # Shared word-level MP3 dictionary + index.json
├── scripts/build_chapter.py    # Python forced-alignment & data.json builder
├── sitemap.xml                 # XML sitemap for search engines
├── robots.txt                  # Crawler directives pointing to sitemap.xml
├── favicon.svg / favicon.ico   # Site icons
└── CNAME                       # Custom domain config (chinesewithlumi.online)
```

---

## Run Locally

Because chapters load `data.json` via `fetch()`, serve the repository over HTTP rather than opening files via `file://`:

```powershell
python -m http.server 8000
```

Then open http://localhost:8000/ (or http://localhost:8000/chapter-2/).

### Rebuild a Chapter Bundle (`data.json`)

```powershell
python scripts/build_chapter.py --dir chapter-2 --whisper-cache path\to\ch2_whisper.json
```

---

*Built to make comprehensible Mandarin input interactive on any phone or desktop browser.*
