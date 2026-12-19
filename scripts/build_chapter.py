#!/usr/bin/env python3
"""
Build a Du-Chinese-style interactive chapter bundle (`audio.mp3` + `data.json`)
from a chapter directory containing:
  - `*_zh-Hans.vtt`
  - `*_en-US.vtt`
  - Source audio/video (`*.m4a`, `*.mp4`, `*.mp3`, etc.)
  - `chapter_meta.json` (translations, overrides, lexicon, YouTube metadata)
"""

import argparse
import difflib
import json
import pathlib
import re
import subprocess
from typing import Any

import imageio_ffmpeg
import jieba
from pypinyin import Style, pinyin

PUNCT_SET = set("，。！？、：；“”‘’（）()《》【】—…·,.!?;:'\"- ")
TONE_CHARS = {
    "ā": 1, "ē": 1, "ī": 1, "ō": 1, "ū": 1, "ǖ": 1, "Ā": 1, "Ē": 1, "Ī": 1, "Ō": 1, "Ū": 1, "Ǖ": 1,
    "á": 2, "é": 2, "í": 2, "ó": 2, "ú": 2, "ǘ": 2, "Á": 2, "É": 2, "Í": 2, "Ó": 2, "Ú": 2, "Ǘ": 2,
    "ǎ": 3, "ě": 3, "ǐ": 3, "ǒ": 3, "ǔ": 3, "ǚ": 3, "Ǎ": 3, "Ě": 3, "Ǐ": 3, "Ǒ": 3, "Ǔ": 3, "Ǚ": 3,
    "à": 4, "è": 4, "ì": 4, "ò": 4, "ù": 4, "ǜ": 4, "À": 4, "È": 4, "Ì": 4, "Ò": 4, "Ù": 4, "Ǜ": 4,
    "ǹ": 4, "ń": 2,
}
NEUTRAL_PARTICLES = set("的了着过吗呢吧啊嘛呀得地")


def is_cjk(ch: str) -> bool:
    return "\u4e00" <= ch <= "\u9fff"


def detect_tone(syllable: str) -> int:
    for ch in syllable:
        if ch in TONE_CHARS:
            return TONE_CHARS[ch]
    return 5 if syllable else 0


def format_word_pinyin(syllables: list[str], proper: bool = False) -> str:
    if not syllables:
        return ""
    out = []
    for idx, syl in enumerate(syllables):
        s = syl.strip()
        if idx == 0 and proper and s:
            s = s[0].upper() + s[1:]
        elif idx > 0 and s and s[0].lower() in "aoeāáǎàōóǒòēéěè":
            s = "'" + s
        out.append(s)
    return "".join(out)


def parse_vtt(path: pathlib.Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    blocks = re.split(r"\r?\n\r?\n+", text.strip())
    ts_re = re.compile(r"(\d{2}):(\d{2}):(\d{2})\.(\d{3})\s+-->\s+(\d{2}):(\d{2}):(\d{2})\.(\d{3})")

    def to_sec(h: str, m: str, s: str, ms: str) -> float:
        return round(int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0, 3)

    cues = []
    for blk in blocks:
        lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
        if not lines:
            continue
        m = ts_re.search(lines[0])
        if not m:
            continue
        body = " ".join(lines[1:])
        body = re.sub(r"<[^>]+>", "", body).strip()
        cues.append({
            "start": to_sec(*m.groups()[:4]),
            "end": to_sec(*m.groups()[4:]),
            "text": body,
        })
    return cues


def ensure_cbr_mp3(chapter_dir: pathlib.Path, force: bool = False) -> tuple[pathlib.Path, float]:
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    mp3_path = chapter_dir / "audio.mp3"
    if force or not mp3_path.exists():
        sources = list(chapter_dir.glob("*.m4a")) + list(chapter_dir.glob("*.mp4")) + list(chapter_dir.glob("*.wav"))
        assert sources, f"No source audio/video found in {chapter_dir}"
        src = sources[0]
        cmd = [
            ffmpeg, "-y", "-i", str(src),
            "-vn", "-ac", "1", "-ar", "44100",
            "-c:a", "libmp3lame", "-b:a", "64k",
            str(mp3_path),
        ]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert p.returncode == 0, f"ffmpeg failed: {p.stderr}"

    probe = subprocess.run(
        [ffmpeg, "-i", str(mp3_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.\d+)", probe.stderr)
    assert m, f"Could not parse duration from ffmpeg output: {probe.stderr}"
    dur = round(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 3)
    return mp3_path, dur


def run_or_load_whisper(audio_path: pathlib.Path, whisper_cache: pathlib.Path | None, initial_prompt: str) -> list[dict[str, Any]]:
    if whisper_cache and whisper_cache.exists():
        return json.loads(whisper_cache.read_text(encoding="utf-8"))

    from faster_whisper import WhisperModel

    model = WhisperModel("small", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(
        str(audio_path),
        language="zh",
        word_timestamps=True,
        vad_filter=False,
        initial_prompt=initial_prompt,
    )
    segs = []
    for s in segments:
        segs.append({
            "start": round(s.start, 3),
            "end": round(s.end, 3),
            "text": s.text,
            "words": [
                {"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3), "prob": round(w.probability, 3)}
                for w in (s.words or [])
            ],
        })
    if whisper_cache:
        whisper_cache.parent.mkdir(parents=True, exist_ok=True)
        whisper_cache.write_text(json.dumps(segs, ensure_ascii=False, indent=2), encoding="utf-8")
    return segs


def flatten_whisper_chars(whisper_segs: list[dict[str, Any]], max_end: float) -> list[dict[str, Any]]:
    num_map = {"0": "零", "1": "一", "2": "二", "3": "三", "4": "四", "5": "五", "6": "六", "7": "七", "8": "八", "9": "九"}
    chars: list[dict[str, Any]] = []
    for seg in whisper_segs:
        for w in seg.get("words", []):
            raw = w["word"].strip()
            if not raw:
                continue
            cleaned = "".join(c for c in raw if is_cjk(c) or c.isdigit())
            if not cleaned:
                continue
            st, en = float(w["start"]), float(w["end"])
            if st >= max_end:
                continue
            en = min(en, max_end)
            if en <= st:
                en = st + 0.08
            n = len(cleaned)
            step = (en - st) / n
            for idx, ch in enumerate(cleaned):
                norm_ch = num_map.get(ch, ch)
                chars.append({
                    "raw": ch,
                    "norm": norm_ch,
                    "start": round(st + idx * step, 3),
                    "end": round(st + (idx + 1) * step, 3),
                })
    return chars


def normalize_zh_for_align(text: str) -> list[tuple[int, str]]:
    """Return list of (original_char_idx, normalized_char) for non-punctuation characters."""
    digit_words = {
        "25": "二十五",
        "85": "八五",
        "12": "十二",
        "7": "七",
        "5": "五",
        "8": "八",
        "1": "一",
    }
    out: list[tuple[int, str]] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch.isdigit():
            j = i
            while j < len(text) and text[j].isdigit():
                j += 1
            num_str = text[i:j]
            spoken = digit_words.get(num_str, num_str)
            for k, sc in enumerate(spoken):
                orig_idx = i + min(k, (j - i) - 1)
                out.append((orig_idx, sc))
            i = j
            continue
        if is_cjk(ch) or (ch.isascii() and ch.isalpha()):
            out.append((i, ch))
        i += 1
    return out


def align_sentence_chars(
    zh_text: str,
    cue_start: float,
    cue_end: float,
    whisper_chars: list[dict[str, Any]],
) -> list[tuple[float, float]]:
    """Align each character in `zh_text` to timestamps strictly inside [cue_start, cue_end]."""
    n = len(zh_text)
    anchors: list[tuple[float, float] | None] = [None] * n

    # Candidate whisper chars overlapping this cue window
    w_slice = [wc for wc in whisper_chars if wc["end"] > cue_start - 0.35 and wc["start"] < cue_end + 0.35]
    gt_items = normalize_zh_for_align(zh_text)

    if w_slice and gt_items:
        gt_seq = [c for _, c in gt_items]
        w_seq = [wc["norm"] for wc in w_slice]
        sm = difflib.SequenceMatcher(None, gt_seq, w_seq, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for offset in range(i2 - i1):
                    orig_idx = gt_items[i1 + offset][0]
                    wc = w_slice[j1 + offset]
                    st = max(cue_start, min(cue_end - 0.04, wc["start"]))
                    en = max(st + 0.04, min(cue_end, wc["end"]))
                    if anchors[orig_idx] is None:
                        anchors[orig_idx] = (st, en)
                    else:
                        prev_st, prev_en = anchors[orig_idx]
                        anchors[orig_idx] = (min(prev_st, st), max(prev_en, en))

    # Enforce strictly non-decreasing anchors and fill gaps using phonetic weights
    weights = []
    for ch in zh_text:
        if ch in PUNCT_SET:
            weights.append(0.35)
        elif ch in NEUTRAL_PARTICLES:
            weights.append(0.75)
        elif ch.isdigit():
            weights.append(1.4)
        else:
            weights.append(1.0)

    # Clean out any out-of-order anchor from greedy match
    last_t = cue_start
    for idx in range(n):
        if anchors[idx] is not None:
            st, en = anchors[idx]
            if st < last_t:
                st = last_t
            if en <= st:
                anchors[idx] = None
            else:
                anchors[idx] = (st, en)
                last_t = en

    # Interpolate unanchored spans smoothly between anchored neighbors
    result: list[tuple[float, float]] = [(0.0, 0.0)] * n
    i = 0
    while i < n:
        if anchors[i] is not None:
            result[i] = anchors[i]
            i += 1
            continue
        j = i
        while j < n and anchors[j] is None:
            j += 1
        span_start = result[i - 1][1] if i > 0 else cue_start
        span_end = anchors[j][0] if j < n else cue_end
        if span_end <= span_start:
            span_end = min(cue_end, span_start + 0.05 * (j - i))
        total_w = sum(weights[i:j]) or 1.0
        cur = span_start
        for k in range(i, j):
            dur = (span_end - span_start) * (weights[k] / total_w)
            nxt = span_end if k == j - 1 else cur + dur
            result[k] = (round(cur, 3), round(max(cur + 0.02, nxt), 3))
            cur = nxt
        i = j

    # Close micro-gaps (< 0.12s) between consecutive characters so live highlight never flickers
    for idx in range(n - 1):
        st, en = result[idx]
        nxt_st, nxt_en = result[idx + 1]
        if en < nxt_st and (nxt_st - en) < 0.25:
            result[idx] = (round(st, 3), round(nxt_st, 3))
        elif en > nxt_st:
            mid = round((en + nxt_st) / 2, 3)
            result[idx] = (round(st, 3), max(round(st + 0.02, 3), mid))
            result[idx + 1] = (result[idx][1], max(round(result[idx][1] + 0.02, 3), round(nxt_en, 3)))

    # Clamp strictly within [cue_start, cue_end] while preserving non-decreasing order
    clamped: list[tuple[float, float]] = []
    min_step = min(0.015, max(0.002, (cue_end - cue_start) / max(n * 2, 1)))
    prev_end = cue_start
    for idx, (st, en) in enumerate(result):
        rem = (n - 1 - idx) * min_step
        max_end_here = cue_end - rem
        st = max(prev_end, min(max_end_here - min_step, st))
        if idx == n - 1:
            en = cue_end
        else:
            en = max(st + min_step, min(max_end_here, en))
        st_r = round(st, 3)
        en_r = round(en, 3)
        if en_r <= st_r:
            en_r = round(min(cue_end, st_r + 0.002), 3)
        clamped.append((st_r, en_r))
        prev_end = en_r
    return clamped


def build_chapter(
    chapter_dir: pathlib.Path,
    whisper_cache: pathlib.Path | None,
    force_audio: bool = False,
    cues_json: pathlib.Path | None = None,
) -> None:
    meta = json.loads((chapter_dir / "chapter_meta.json").read_text(encoding="utf-8"))
    for w in meta.get("customWords", []):
        jieba.add_word(w, freq=100000)

    mp3_path, duration = ensure_cbr_mp3(chapter_dir, force=force_audio)

    cues_payload = json.loads(cues_json.read_text(encoding="utf-8")) if cues_json else None
    if cues_payload:
        zh_cues = cues_payload["sentences"]
        en_cues = []
    else:
        zh_vtt = next(chapter_dir.glob("*_zh-Hans.vtt"))
        en_vtt = next(chapter_dir.glob("*_en-US.vtt"))
        zh_cues = parse_vtt(zh_vtt)
        en_cues = parse_vtt(en_vtt)

    prompt = meta.get("whisperPrompt", "大家好！我叫露米，这是我的小猫咪洛。")
    whisper_segs = run_or_load_whisper(mp3_path, whisper_cache, prompt)
    story_end = zh_cues[-1]["end"] + 0.5
    whisper_chars = flatten_whisper_chars(whisper_segs, story_end)

    split_overrides: dict[str, list[str]] = meta.get("splitOverrides", {})
    pinyin_overrides: dict[str, list[list[Any]]] = meta.get("pinyinOverrides", {})
    proper_nouns = set(meta.get("properNouns", []))
    lexicon_meta: dict[str, dict[str, Any]] = meta.get("lexicon", {})
    es_sentences: dict[str, str] = meta.get("esSentences", {})

    vocab_index_path = chapter_dir.parent / "vocab-audio" / "index.json"
    vocab_index: dict[str, dict[str, Any]] = (
        json.loads(vocab_index_path.read_text(encoding="utf-8"))
        if vocab_index_path.exists()
        else {}
    )

    # Detect end-of-video key vocabulary timestamps from explicit cues or whisper segments
    vocab_audio_map: dict[str, dict[str, float]] = {}
    explicit_vocab_cues = (cues_payload or {}).get("vocabCues") or meta.get("vocabCues")
    if explicit_vocab_cues:
        for k, span in explicit_vocab_cues.items():
            vocab_audio_map[k] = {
                "start": round(max(0.0, float(span["start"])), 3),
                "end": round(min(duration, float(span["end"])), 3),
            }
    else:
        t2s = str.maketrans(
            "機場車學師圖書館間飯認識開緊張課邊紹聽廳複習選擇發現願麵條點東廣說話這裡對歡買賣貴錢號時候沒關係兒雲氣樓號嗎誰問該讀寫醫院機",
            "机场车学师图书馆间饭认识开紧张课边绍听厅复习选择发现愿面条点东广说话这里对欢买卖贵钱号时候没关系儿云气楼号吗谁问该读写医院机",
        )
        vocab_outro_start = float(meta.get("vocabOutroStart", zh_cues[-1]["end"] - 0.3))
        vocab_outro_end = float(meta.get("vocabOutroEnd", duration + 1.0))
        allowed_outro = meta.get("vocabOutroWords")
        allowed_set = set(allowed_outro) if allowed_outro else None
        raw_outro_map: dict[str, dict[str, float]] = {}
        for seg in whisper_segs:
            if vocab_outro_start <= seg["start"] <= vocab_outro_end and (seg["end"] - seg["start"]) >= 0.2:
                clean_seg = re.sub(r"[，。！？、,.!? ]+", "", seg["text"]).translate(t2s)
                if clean_seg in lexicon_meta and (allowed_set is None or clean_seg in allowed_set):
                    if clean_seg not in raw_outro_map:
                        raw_outro_map[clean_seg] = {
                            "start": round(max(0.0, seg["start"] - 0.15), 3),
                            "end": round(min(duration, seg["end"] + 0.15), 3),
                        }
        if allowed_outro:
            for k in allowed_outro:
                if k in raw_outro_map:
                    vocab_audio_map[k] = raw_outro_map[k]
        else:
            vocab_audio_map = raw_outro_map

    lexicon_out: dict[str, Any] = {}
    sentences_out: list[dict[str, Any]] = []

    for sent_idx, zc in enumerate(zh_cues, 1):
        zh_text = zc["text"] if "text" in zc else zc["zh"]
        if "en" in zc:
            en_text = zc["en"].strip()
        else:
            en_parts = [
                ec["text"]
                for ec in en_cues
                if min(zc["end"], ec["end"]) - max(zc["start"], ec["start"]) > 0.15
            ]
            en_text = " ".join(en_parts).strip()
        es_text = zc.get("es") or es_sentences.get(str(sent_idx), en_text)
        gt_tones = zc.get("char_tones")
        gt_idx = 0

        char_times = align_sentence_chars(zh_text, zc["start"], zc["end"], whisper_chars)

        # Tokenize with jieba + apply manual learner-friendly splits
        raw_tokens = list(jieba.cut(zh_text, HMM=False))
        tokens: list[str] = []
        for tok in raw_tokens:
            if tok in split_overrides:
                tokens.extend(split_overrides[tok])
            else:
                tokens.append(tok)

        assert "".join(tokens) == zh_text, f"Token mismatch on sentence {sent_idx}: {tokens} != {zh_text}"

        words_out: list[dict[str, Any]] = []
        sent_py_parts: list[str] = []
        char_cursor = 0

        for w_idx, tok in enumerate(tokens):
            tok_len = len(tok)
            tok_times = char_times[char_cursor : char_cursor + tok_len]
            char_cursor += tok_len

            is_punct = all(c in PUNCT_SET for c in tok)
            if is_punct:
                chars_list = [
                    {
                        "ch": tok[k],
                        "py": "",
                        "tone": 0,
                        "start": tok_times[k][0],
                        "end": tok_times[k][1],
                    }
                    for k in range(tok_len)
                ]
                words_out.append({
                    "id": f"s{sent_idx}_w{w_idx}",
                    "text": tok,
                    "lexId": None,
                    "punct": True,
                    "start": tok_times[0][0],
                    "end": tok_times[-1][1],
                    "chars": chars_list,
                })
                # Append clean ASCII-equivalent punctuation spacing to sentence pinyin
                p_map = {"，": ", ", "、": ", ", "。": ".", "！": "!", "？": "?", "：": ": "}
                sent_py_parts.append(p_map.get(tok, tok))
                continue

            # Resolve per-character pinyin & tone
            if tok in pinyin_overrides:
                ov = pinyin_overrides[tok]
                if tok.isdigit() and len(ov) == 1:
                    syls = [ov[0][0]] * tok_len
                    tones = [ov[0][1]] * tok_len
                    word_py = ov[0][0]
                else:
                    assert len(ov) == tok_len, f"Override length mismatch for {tok}: {ov}"
                    syls = [p[0] for p in ov]
                    tones = [p[1] for p in ov]
                    if tok == "大家好":
                        word_py = "dàjiā hǎo"
                    elif tok == "T恤":
                        word_py = "T-xù"
                    elif tok == "一言为定":
                        word_py = "yì yán wéi dìng"
                    elif tok == "宫保鸡丁":
                        word_py = "Gōngbǎo jīdīng"
                    else:
                        word_py = format_word_pinyin(syls, proper=(tok in proper_nouns))
            elif tok.isascii() and any(c.isalpha() for c in tok):
                syls = [""] * tok_len
                tones = [0] * tok_len
                word_py = tok
            else:
                py_res = pinyin(tok, style=Style.TONE, heteronym=False)
                syls = [x[0] for x in py_res]
                tones = [detect_tone(s) for s in syls]
                word_py = format_word_pinyin(syls, proper=(tok in proper_nouns))

            # Build sentence pinyin spacing cleanly
            if sent_py_parts and not sent_py_parts[-1].endswith((" ", ", ")):
                sent_py_parts.append(" ")
            sent_py_parts.append(word_py)

            chars_list = []
            for k in range(tok_len):
                ch_char = tok[k]
                char_tone = tones[k]
                if gt_tones is not None and gt_idx + k < len(gt_tones):
                    if tok in ("一", "不") and gt_tones[gt_idx + k][0] == ch_char:
                        char_tone = gt_tones[gt_idx + k][1]
                chars_list.append({
                    "ch": ch_char,
                    "py": "" if (tok.isdigit() or ch_char.isascii()) else syls[k],
                    "tone": char_tone,
                    "start": tok_times[k][0],
                    "end": tok_times[k][1],
                })
            if gt_tones is not None:
                gt_idx += tok_len

            if tok not in lexicon_out:
                entry = lexicon_meta.get(tok, {})
                assert entry, f"Missing lexicon entry for token {tok!r} in sentence {sent_idx}"
                lex_obj: dict[str, Any] = {
                    "zh": tok,
                    "pinyin": word_py,
                    "tones": [0] * tok_len if (tok.isdigit() or tok.isascii()) else tones,
                    "en": entry["en"],
                    "es": entry["es"],
                    "hsk": entry.get("hsk"),
                    "vocab": tok in vocab_audio_map,
                }
                if tok in vocab_audio_map:
                    lex_obj["vocabAudio"] = vocab_audio_map[tok]
                v_entry = vocab_index.get(f"{tok}|{word_py}")
                if v_entry:
                    lex_obj["wordAudio"] = f"../vocab-audio/{v_entry['file']}"
                lexicon_out[tok] = lex_obj

            words_out.append({
                "id": f"s{sent_idx}_w{w_idx}",
                "text": tok,
                "lexId": tok,
                "punct": False,
                "start": tok_times[0][0],
                "end": tok_times[-1][1],
                "chars": chars_list,
            })

        sent_pinyin = zc.get("pinyin") or "".join(sent_py_parts).strip()
        if sent_pinyin and "pinyin" not in zc:
            sent_pinyin = sent_pinyin[0].upper() + sent_pinyin[1:]

        sentences_out.append({
            "id": sent_idx,
            "start": zc["start"],
            "end": zc["end"],
            "zh": zh_text,
            "pinyin": sent_pinyin,
            "en": en_text,
            "es": es_text,
            "words": words_out,
        })

    # Validate timestamp invariants across all sentences, words, and characters
    prev_sent_end = 0.0
    for s in sentences_out:
        assert s["start"] < s["end"], f"Invalid sentence span {s['id']}"
        assert s["start"] >= prev_sent_end - 0.001, f"Overlap at sentence {s['id']}"
        prev_sent_end = s["end"]
        prev_w_end = s["start"]
        for w in s["words"]:
            assert s["start"] <= w["start"] < w["end"] <= s["end"], f"Word out of bounds {w['id']}"
            assert w["start"] >= prev_w_end - 0.001, f"Word overlap {w['id']}"
            prev_w_end = w["end"]
            for c in w["chars"]:
                assert w["start"] <= c["start"] < c["end"] <= w["end"], f"Char out of bounds {w['id']}"

    data = {
        "schemaVersion": 1,
        "chapter": {
            "id": meta["id"],
            "number": meta["number"],
            "level": meta["level"],
            "title": meta["title"],
            "youtubeId": meta["youtubeId"],
            "youtubeUrl": meta["youtubeUrl"],
        },
        "audio": {
            "src": "audio.mp3",
            "mimeType": "audio/mpeg",
            "duration": duration,
        },
        "vocabList": [k for k in vocab_audio_map.keys()],
        "lexicon": lexicon_out,
        "sentences": sentences_out,
    }
    if "anki" in meta:
        data["anki"] = meta["anki"]

    out_path = chapter_dir / "data.json"
    out_path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Generated {out_path} ({out_path.stat().st_size} bytes)")
    print(f"Sentences: {len(sentences_out)} | Lexicon entries: {len(lexicon_out)} | Vocab words: {len(data['vocabList'])}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", required=True, help="Chapter directory (e.g. chapter-1)")
    parser.add_argument("--whisper-cache", default=None, help="Optional cached Whisper JSON path")
    parser.add_argument("--force-audio", action="store_true", help="Re-encode audio.mp3 even if present")
    parser.add_argument("--cues-json", default=None, help="Optional explicit cues JSON path instead of VTT")
    args = parser.parse_args()
    build_chapter(
        pathlib.Path(args.dir),
        pathlib.Path(args.whisper_cache) if args.whisper_cache else None,
        force_audio=args.force_audio,
        cues_json=pathlib.Path(args.cues_json) if args.cues_json else None,
    )


if __name__ == "__main__":
    main()
