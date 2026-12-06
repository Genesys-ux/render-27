"""
Senin 1% — ElevenLabs Voice-Over Generator & Timeline Synchronizer (75 Detik)
Menghasilkan 6 segmen narasi Bahasa Indonesia menggunakan suara Alul (Indonesian male)
beserta word-level timestamps, master track WAV/MP3 tepat 75.000 detik,
vo_timeline.json (24 fps), dan subtitle vo_senin1persen.srt.

Penggunaan:
    python generate_vo_elevenlabs.py
    python generate_vo_elevenlabs.py --force
"""

import argparse
import base64
import json
import mimetypes
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request
import uuid

BASE_DIR = pathlib.Path(__file__).resolve().parent
AUDIO_DIR = BASE_DIR / "audio"
SEG_DIR = AUDIO_DIR / "vo_segments"
FPS = 24
TOTAL_DURATION_SEC = 75.0

DEFAULT_VOICE_ID = "4hS23Muwz8lyRmm6e832"  # Alul — Warm, calm young male voice, light Javanese accent, natural Indonesian
DEFAULT_VOICE_NAME = "Alul"
MODEL_ID = "eleven_multilingual_v2"
OUTPUT_FORMAT = "mp3_44100_128"

SEGMENTS = [
    {
        "id": "vo_01_hook",
        "scene": "Kamar Kost (Hook)",
        "script_window": [0.0, 8.0],
        "start_sec": 0.55,
        "window_end": 8.00,
        "tts_text": "Pernah ngerasa baru bangun tidur, tapi energi hidup udah sisa satu persen? Kenalin, ini gue setiap Senin pagi.",
        "orig_text": "Pernah ngerasa baru bangun tidur, tapi energi hidup udah sisa 1 persen? Kenalin, ini gue setiap Senin pagi.",
        "voice_settings": {
            "stability": 0.42,
            "similarity_boost": 0.80,
            "style": 0.30,
            "use_speaker_boost": True,
            "speed": 1.06,
        },
    },
    {
        "id": "vo_02_lorong",
        "scene": "Lorong Kost",
        "script_window": [8.0, 18.0],
        "start_sec": 8.25,
        "window_end": 18.00,
        "tts_text": "Baru selangkah keluar kamar, bos pertama udah nunggu. Tagihan kost, keran bocor, sampai pertanyaan kapan nikah... semua borongan di jam tujuh pagi.",
        "orig_text": "Baru selangkah keluar kamar, boss pertama udah nunggu. Tagihan kost, keran bocor, sampai pertanyaan kapan nikah—semua borongan di jam tujuh pagi.",
        "voice_settings": {
            "stability": 0.38,
            "similarity_boost": 0.80,
            "style": 0.38,
            "use_speaker_boost": True,
            "speed": 1.08,
        },
    },
    {
        "id": "vo_03_kantor",
        "scene": "Kantor Open-Space",
        "script_window": [18.0, 35.0],
        "start_sec": 18.30,
        "window_end": 35.00,
        "tts_text": "Sampai kantor, realita makin kejam. Rekan kerja yang energinya kayak minum tiga liter espreso... ketemu bos yang hobi bilang 'revisi tipis ya, Mas', padahal rombak total. Otak ngebul, baterai makin sekarat.",
        "orig_text": "Sampai kantor, realita makin kejam. Rekan kerja yang energinya kayak minum tiga liter espresso... ketemu bos yang hobi bilang 'revisi tipis ya, Mas' padahal rombak total. Otak ngebul, baterai makin sekarat.",
        "voice_settings": {
            "stability": 0.40,
            "similarity_boost": 0.80,
            "style": 0.35,
            "use_speaker_boost": True,
            "speed": 1.07,
        },
    },
    {
        "id": "vo_04_sore",
        "scene": "Kantor Open-Space (Sore)",
        "script_window": [35.0, 48.0],
        "start_sec": 35.60,
        "window_end": 48.00,
        "tts_text": "Jam pulang cuma mitos. Kadang kita bukan capek kerja... kita cuma capek pura-pura kuat di depan semua orang.",
        "orig_text": "Jam pulang cuma mitos. Kadang kita bukan capek kerja... kita cuma capek pura-pura kuat di depan semua orang.",
        "voice_settings": {
            "stability": 0.50,
            "similarity_boost": 0.80,
            "style": 0.22,
            "use_speaker_boost": True,
            "speed": 0.94,
        },
    },
    {
        "id": "vo_05_warkop",
        "scene": "Warung Kopi Pinggir Jalan",
        "script_window": [48.0, 63.0],
        "start_sec": 48.60,
        "window_end": 63.00,
        "tts_text": "Lucunya, buat ngecas hidup yang udah hampir mati total, kita nggak selalu butuh liburan mahal ke luar negeri.",
        "orig_text": "Lucunya, buat nge-cas hidup yang udah hampir mati total, kita nggak selalu butuh liburan mahal ke luar negeri.",
        "voice_settings": {
            "stability": 0.52,
            "similarity_boost": 0.80,
            "style": 0.25,
            "use_speaker_boost": True,
            "speed": 0.96,
        },
    },
    {
        "id": "vo_06_penutup",
        "scene": "Warung Kopi Pinggir Jalan (Penutup)",
        "script_window": [63.0, 75.0],
        "start_sec": 63.40,
        "window_end": 74.50,
        "tts_text": "Cukup kopi panas, gorengan, dan satu orang yang nggak nuntut apa-apa dari kita. Besok? Kita hadapi lagi.",
        "orig_text": "Cukup kopi panas, gorengan, dan satu orang yang nggak nuntut apa-apa dari kita. Besok? Kita hadapi lagi.",
        "voice_settings": {
            "stability": 0.55,
            "similarity_boost": 0.82,
            "style": 0.28,
            "use_speaker_boost": True,
            "speed": 0.95,
        },
    },
]


def load_api_key() -> str:
    env_val = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if env_val:
        return env_val
    for fname in (".env", ".env.local"):
        p = BASE_DIR / fname
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if s.startswith("ELEVENLABS_API_KEY="):
                    val = s.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val
    raise RuntimeError("ELEVENLABS_API_KEY tidak ditemukan di environment maupun .env / .env.local")


def api_request(method: str, path: str, api_key: str, payload: dict | None = None) -> dict:
    url = "https://api.elevenlabs.io" + path
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"xi-api-key": api_key, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} pada {path}: {body}") from exc


def probe_duration(filepath: pathlib.Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(filepath),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(res.stdout.strip())


def extract_words_from_alignment(align_data: dict, time_scale: float = 1.0) -> list[dict]:
    """Konversi alignment dari ElevenLabs TTS timestamps maupun Forced Alignment ke word-level timestamps."""
    # Format Forced Alignment API (/v1/forced-alignment): {"words": [{"text": ..., "start": ..., "end": ...}]}
    fa_words = align_data.get("words")
    if isinstance(fa_words, list) and fa_words:
        out = []
        for w in fa_words:
            txt = (w.get("text") or "").strip()
            if not txt:
                continue
            out.append({
                "word": txt,
                "local_start": round(float(w["start"]) * time_scale, 4),
                "local_end": round(float(w["end"]) * time_scale, 4),
            })
        if out:
            return out

    # Format TTS /with-timestamps: {"normalized_alignment" | "alignment": {"characters": [...], ...}}
    al = align_data.get("normalized_alignment") or align_data.get("alignment") or {}
    chars = al.get("characters") or []
    starts = al.get("character_start_times_seconds") or []
    ends = al.get("character_end_times_seconds") or []

    words = []
    cur_chars = []
    cur_start = None
    cur_end = None

    for ch, st, en in zip(chars, starts, ends):
        if ch.isspace():
            if cur_chars:
                words.append({
                    "word": "".join(cur_chars),
                    "local_start": round(cur_start * time_scale, 4),
                    "local_end": round(cur_end * time_scale, 4),
                })
                cur_chars = []
                cur_start = None
                cur_end = None
        else:
            if cur_start is None:
                cur_start = float(st)
            cur_end = float(en)
            cur_chars.append(ch)

    if cur_chars and cur_start is not None:
        words.append({
            "word": "".join(cur_chars),
            "local_start": round(cur_start * time_scale, 4),
            "local_end": round(cur_end * time_scale, 4),
        })
    return words


def proportional_word_timing(text: str, duration: float) -> list[dict]:
    """Fallback pembagian timestamp kata berbobot jumlah huruf bila Forced Alignment tidak tersedia."""
    tokens = [t for t in text.strip().split() if t]
    if not tokens:
        return []
    weights = [max(1, len(t.strip(".,?!'\"—-"))) for t in tokens]
    total_w = float(sum(weights))
    words = []
    cur_t = 0.0
    for tok, w in zip(tokens, weights):
        span = (w / total_w) * duration
        words.append({
            "word": tok,
            "local_start": round(cur_t, 4),
            "local_end": round(cur_t + span, 4),
        })
        cur_t += span
    return words


def find_segment_audio(seg_index: int, seg_id: str) -> pathlib.Path | None:
    """Cari file audio segmen lokal (1.mp3, 01.mp3, vo_01_hook.mp3, dll.) di audio/vo_segments/."""
    exts = (".mp3", ".wav", ".m4a", ".ogg")
    exact_stems = [seg_id, f"{seg_index:02d}", f"{seg_index}"]
    for stem in exact_stems:
        for ext in exts:
            cand = SEG_DIR / f"{stem}{ext}"
            if cand.exists() and cand.stat().st_size > 500:
                return cand

    # Pencarian prefix fleksibel (abaikan file hasil proses _clean.wav / _fit.wav)
    prefixes = (f"{seg_id}", f"vo_{seg_index:02d}", f"{seg_index:02d}_", f"{seg_index}_")
    for p in sorted(SEG_DIR.iterdir()):
        if not p.is_file() or p.suffix.lower() not in exts:
            continue
        if p.stem.endswith("_clean") or p.stem.endswith("_fit"):
            continue
        low = p.stem.lower()
        if any(low.startswith(pref.lower()) for pref in prefixes) and p.stat().st_size > 500:
            return p
    return None


def trim_silence(src_path: pathlib.Path, dst_wav: pathlib.Path) -> pathlib.Path:
    """Pangkas keheningan berlebih di awal/akhir klip dari Web Studio ke WAV 44.1kHz stereo."""
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src_path),
            "-filter:a",
            "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-45dB,areverse,"
            "silenceremove=start_periods=1:start_duration=0.02:start_threshold=-45dB,areverse",
            "-c:a",
            "pcm_s16le",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(dst_wav),
        ],
        capture_output=True,
        check=True,
    )
    return dst_wav


def forced_alignment_api(audio_path: pathlib.Path, text: str, api_key: str) -> dict:
    """Panggil POST /v1/forced-alignment (multipart/form-data) untuk word/char timestamps presisi."""
    boundary = f"----ELBoundary{uuid.uuid4().hex}"
    mime_type = mimetypes.guess_type(str(audio_path))[0] or "audio/wav"
    audio_bytes = audio_path.read_bytes()

    parts = [
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="text"\r\n\r\n'
            f"{text}\r\n"
        ).encode("utf-8"),
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{audio_path.name}"\r\n'
            f"Content-Type: {mime_type}\r\n\r\n"
        ).encode("utf-8"),
        audio_bytes,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    body = b"".join(parts)

    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/forced-alignment",
        data=body,
        headers={
            "xi-api-key": api_key,
            "Accept": "application/json",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} pada /v1/forced-alignment: {err_body}") from exc


def format_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def build_srt(timeline_segments: list[dict], out_path: pathlib.Path) -> None:
    lines = []
    idx = 1
    for seg in timeline_segments:
        words = seg.get("words") or []
        if not words:
            lines.append(f"{idx}\n{format_srt_time(seg['start_sec'])} --> {format_srt_time(seg['end_sec'])}\n{seg['orig_text']}\n")
            idx += 1
            continue

        # Pecah tiap ~7 kata atau setelah tanda baca kalimat agar nyaman dibaca di format 9:16
        chunk = []
        for w in words:
            chunk.append(w)
            ends_sentence = w["word"][-1:] in (".", "?", "!", ",") and len(chunk) >= 4
            if len(chunk) >= 7 or ends_sentence:
                lines.append(
                    f"{idx}\n"
                    f"{format_srt_time(chunk[0]['start_sec'])} --> {format_srt_time(chunk[-1]['end_sec'])}\n"
                    f"{' '.join(c['word'] for c in chunk)}\n"
                )
                idx += 1
                chunk = []
        if chunk:
            lines.append(
                f"{idx}\n"
                f"{format_srt_time(chunk[0]['start_sec'])} --> {format_srt_time(chunk[-1]['end_sec'])}\n"
                f"{' '.join(c['word'] for c in chunk)}\n"
            )
            idx += 1

    out_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate/Assemble ElevenLabs VO untuk Senin 1% (75s)")
    parser.add_argument("--voice-id", default=DEFAULT_VOICE_ID)
    parser.add_argument("--voice-name", default=DEFAULT_VOICE_NAME)
    parser.add_argument("--force", action="store_true", help="Paksa regenerasi TTS/alignment meskipun sudah ada cache")
    parser.add_argument("--assemble-only", action="store_true", help="Rakit master VO dari 6 file audio lokal di audio/vo_segments/")
    args = parser.parse_args()

    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    SEG_DIR.mkdir(parents=True, exist_ok=True)

    api_key = None
    try:
        api_key = load_api_key()
    except RuntimeError:
        if not args.assemble_only:
            raise

    voice_name = args.voice_name
    voice_labels = {}

    if args.assemble_only:
        missing = []
        found_sources = {}
        for idx, seg in enumerate(SEGMENTS, start=1):
            src = find_segment_audio(idx, seg["id"])
            if src is None:
                missing.append(f"  - Segmen {idx} ({seg['id']}): taruh sebagai {idx}.mp3 atau {seg['id']}.mp3")
            else:
                found_sources[seg["id"]] = src
        if missing:
            print("File audio segmen belum lengkap di:", SEG_DIR)
            print("\n".join(missing))
            raise SystemExit(1)
        print(f"[ASSEMBLE-ONLY] Ditemukan ke-6 file segmen di {SEG_DIR}")
        for idx, seg in enumerate(SEGMENTS, start=1):
            print(f"  {idx}. {seg['id']} <- {found_sources[seg['id']].name}")
    else:
        sub = api_request("GET", "/v1/user/subscription", api_key)
        remaining = int(sub.get("character_limit", 0)) - int(sub.get("character_count", 0))
        print(f"ElevenLabs Quota: tier={sub.get('tier')} | used={sub.get('character_count')}/{sub.get('character_limit')} | remaining={remaining}")

        pending_chars = 0
        for seg in SEGMENTS:
            mp3_p = SEG_DIR / f"{seg['id']}.mp3"
            aln_p = SEG_DIR / f"{seg['id']}_align.json"
            if args.force or not (mp3_p.exists() and mp3_p.stat().st_size > 1000 and aln_p.exists()):
                pending_chars += len(seg["tts_text"])

        if pending_chars > remaining:
            raise RuntimeError(f"Sisa kuota karakter ({remaining}) tidak cukup untuk {pending_chars} karakter.")

        # Verifikasi suara aktif di akun
        try:
            vinfo = api_request("GET", f"/v1/voices/{args.voice_id}", api_key)
            voice_name = vinfo.get("name", args.voice_name)
            voice_labels = vinfo.get("labels") or {}
        except Exception:
            pass

        print(f"Voice terpilih: {voice_name} ({args.voice_id}) | labels={voice_labels} | model={MODEL_ID}")

        # 1. Generate tiap segmen via TTS API (dengan cache guard agar hemat kuota)
        for i, seg in enumerate(SEGMENTS):
            mp3_p = SEG_DIR / f"{seg['id']}.mp3"
            aln_p = SEG_DIR / f"{seg['id']}_align.json"
            if not args.force and mp3_p.exists() and mp3_p.stat().st_size > 1000 and aln_p.exists():
                print(f"[CACHE] {seg['id']} sudah ada, melewati TTS API call.")
                continue

            prev_txt = SEGMENTS[i - 1]["tts_text"] if i > 0 else None
            next_txt = SEGMENTS[i + 1]["tts_text"] if i + 1 < len(SEGMENTS) else None
            payload = {
                "text": seg["tts_text"],
                "model_id": MODEL_ID,
                "voice_settings": seg["voice_settings"],
            }
            if prev_txt:
                payload["previous_text"] = prev_txt
            if next_txt:
                payload["next_text"] = next_txt

            print(f"[TTS] Mengenerate {seg['id']} ({len(seg['tts_text'])} chars)...")
            resp = api_request(
                "POST",
                f"/v1/text-to-speech/{args.voice_id}/with-timestamps?output_format={OUTPUT_FORMAT}",
                api_key,
                payload=payload,
            )
            audio_b64 = resp.get("audio_base64")
            if not audio_b64:
                raise RuntimeError(f"Response TTS {seg['id']} tidak memiliki audio_base64.")
            mp3_p.write_bytes(base64.b64decode(audio_b64))
            aln_data = {
                "alignment": resp.get("alignment"),
                "normalized_alignment": resp.get("normalized_alignment"),
            }
            aln_p.write_text(json.dumps(aln_data, ensure_ascii=False, indent=2), encoding="utf-8")

    # 2. Trim keheningan, atempo ringan (<= 1.12), & ekstraksi word-level timestamps
    prepared_clips = []
    timeline_segments = []

    for idx, seg in enumerate(SEGMENTS, start=1):
        aln_p = SEG_DIR / f"{seg['id']}_align.json"
        if args.assemble_only:
            src_clip = find_segment_audio(idx, seg["id"])
            clean_p = SEG_DIR / f"{seg['id']}_clean.wav"
            trim_silence(src_clip, clean_p)
            base_clip = clean_p
            raw_dur = probe_duration(clean_p)
        else:
            src_clip = SEG_DIR / f"{seg['id']}.mp3"
            base_clip = src_clip
            raw_dur = probe_duration(src_clip)

        max_dur = seg["window_end"] - seg["start_sec"] - 0.15
        tempo = 1.0
        use_clip = base_clip
        eff_dur = raw_dur
        if raw_dur > max_dur:
            tempo = min(1.12, max(1.01, raw_dur / max_dur))
            fit_p = SEG_DIR / f"{seg['id']}_fit.wav"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(base_clip),
                    "-filter:a",
                    f"atempo={tempo:.4f}",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    str(fit_p),
                ],
                capture_output=True,
                check=True,
            )
            use_clip = fit_p
            eff_dur = probe_duration(fit_p)

        if args.assemble_only:
            src_sig = f"{src_clip.name}:{src_clip.stat().st_mtime_ns}:{round(eff_dur, 4)}"
            cached_aln = None
            if not args.force and aln_p.exists():
                try:
                    tmp_aln = json.loads(aln_p.read_text(encoding="utf-8"))
                    if tmp_aln.get("source_sig") == src_sig:
                        cached_aln = tmp_aln
                except Exception:
                    cached_aln = None

            if cached_aln is not None:
                words_local = extract_words_from_alignment(cached_aln, time_scale=1.0)
            else:
                words_local = []
                if api_key:
                    try:
                        print(f"[ALIGN] Menyelaraskan kata {seg['id']} via ElevenLabs Forced Alignment...")
                        fa_resp = forced_alignment_api(use_clip, seg["orig_text"], api_key)
                        fa_resp["source_sig"] = src_sig
                        aln_p.write_text(json.dumps(fa_resp, ensure_ascii=False, indent=2), encoding="utf-8")
                        words_local = extract_words_from_alignment(fa_resp, time_scale=1.0)
                    except Exception as exc:
                        print(f"[ALIGN-FALLBACK] {seg['id']}: {exc}")
                if not words_local:
                    words_local = proportional_word_timing(seg["orig_text"], eff_dur)
        else:
            time_scale = eff_dur / raw_dur if raw_dur > 0 else 1.0
            aln_data = json.loads(aln_p.read_text(encoding="utf-8"))
            words_local = extract_words_from_alignment(aln_data, time_scale=time_scale)

        start_sec = seg["start_sec"]
        # Jika segmen sebelumnya selesai sangat dekat, pastikan ada jeda minimal 0.12s
        if timeline_segments:
            prev_end = timeline_segments[-1]["end_sec"]
            if start_sec < prev_end + 0.12:
                start_sec = round(prev_end + 0.15, 3)

        end_sec = round(start_sec + eff_dur, 4)
        words_global = []
        for w in words_local:
            ws = round(start_sec + w["local_start"], 4)
            we = round(start_sec + w["local_end"], 4)
            words_global.append({
                "word": w["word"],
                "start_sec": ws,
                "end_sec": we,
                "start_frame": int(round(ws * FPS)),
                "end_frame": int(round(we * FPS)),
            })

        prepared_clips.append({"path": use_clip, "start_sec": start_sec})
        timeline_segments.append({
            "id": seg["id"],
            "scene": seg["scene"],
            "script_window": seg["script_window"],
            "start_sec": start_sec,
            "end_sec": end_sec,
            "duration_sec": round(eff_dur, 4),
            "raw_duration_sec": round(raw_dur, 4),
            "atempo_applied": round(tempo, 4),
            "start_frame": int(round(start_sec * FPS)),
            "end_frame": int(round(end_sec * FPS)),
            "orig_text": seg["orig_text"],
            "tts_text": seg["tts_text"],
            "words": words_global,
        })

    # 3. Rakit master audio tepat 75.000 detik (WAV + MP3)
    master_wav = AUDIO_DIR / "vo_senin1persen_master.wav"
    master_mp3 = AUDIO_DIR / "vo_senin1persen_master.mp3"

    ffmpeg_inputs = []
    filter_parts = []
    mix_labels = []
    for idx, clip in enumerate(prepared_clips):
        ffmpeg_inputs.extend(["-i", str(clip["path"])])
        delay_ms = max(0, int(round(clip["start_sec"] * 1000)))
        filter_parts.append(
            f"[{idx}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms}[a{idx}]"
        )
        mix_labels.append(f"[a{idx}]")

    filter_complex = (
        ";".join(filter_parts)
        + f";{''.join(mix_labels)}amix=inputs={len(prepared_clips)}:duration=longest:normalize=0,"
        + "dynaudnorm=f=150:g=11:p=0.92:m=6.0,"
        + "alimiter=limit=0.95:attack=5:release=50,"
        + f"apad=whole_dur={TOTAL_DURATION_SEC:.3f},"
        + f"atrim=duration={TOTAL_DURATION_SEC:.3f}[out]"
    )

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            *ffmpeg_inputs,
            "-filter_complex",
            filter_complex,
            "-map",
            "[out]",
            "-c:a",
            "pcm_s16le",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(master_wav),
        ],
        capture_output=True,
        check=True,
    )

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(master_wav),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(master_mp3),
        ],
        capture_output=True,
        check=True,
    )

    master_dur = probe_duration(master_wav)

    # 4. Tulis timeline JSON & SRT
    timeline_json = AUDIO_DIR / "vo_timeline.json"
    srt_path = AUDIO_DIR / "vo_senin1persen.srt"

    timeline_payload = {
        "project": "Senin 1%",
        "fps": FPS,
        "total_duration_sec": round(master_dur, 4),
        "total_frames": int(round(TOTAL_DURATION_SEC * FPS)),
        "voice": {
            "voice_id": args.voice_id,
            "name": voice_name,
            "labels": voice_labels,
            "model_id": MODEL_ID,
            "output_format": OUTPUT_FORMAT,
        },
        "files": {
            "master_wav": str(master_wav),
            "master_mp3": str(master_mp3),
            "srt": str(srt_path),
        },
        "segments": timeline_segments,
    }
    timeline_json.write_text(json.dumps(timeline_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    build_srt(timeline_segments, srt_path)

    print("\n=== HASIL GENERASI VOICE-OVER ===")
    print(f"Master WAV : {master_wav} ({master_dur:.3f}s)")
    print(f"Master MP3 : {master_mp3}")
    print(f"Timeline   : {timeline_json}")
    print(f"Subtitle   : {srt_path}\n")
    for s in timeline_segments:
        print(
            f"- {s['id']:13s} | {s['start_sec']:5.2f}s -> {s['end_sec']:5.2f}s "
            f"(dur={s['duration_sec']:5.2f}s, window={s['script_window'][0]:.0f}-{s['script_window'][1]:.0f}s, atempo={s['atempo_applied']:.2f}) "
            f"| frames {s['start_frame']:4d}-{s['end_frame']:4d}"
        )


if __name__ == "__main__":
    main()
