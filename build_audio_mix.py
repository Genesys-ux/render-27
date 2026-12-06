"""
Senin 1% — Master 75.0s Audio Mixer (VO + Story-Synced SFX + Warm Acoustic BGM)
Menggunakan hanya NumPy + standard library + FFmpeg (100% portabel Windows & Linux GitHub Actions).
Output:
  - audio/final_mix_75s.wav (44.1 kHz, 16-bit PCM stereo, tepat 75.000 detik)
  - audio/final_mix_75s.mp3 (192 kbps stereo)
"""

import json
import math
import pathlib
import subprocess
import numpy as np

BASE_DIR = pathlib.Path(__file__).resolve().parent
AUDIO_DIR = BASE_DIR / "audio"
SR = 44100
DURATION = 75.0
N_SAMPLES = int(SR * DURATION)


def decode_mp3_to_stereo(mp3_path: pathlib.Path) -> np.ndarray:
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(mp3_path),
        "-f",
        "f32le",
        "-acodec",
        "pcm_f32le",
        "-ar",
        str(SR),
        "-ac",
        "2",
        "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, check=True)
    arr = np.frombuffer(res.stdout, dtype=np.float32).reshape((-1, 2))
    out = np.zeros((N_SAMPLES, 2), dtype=np.float32)
    n = min(N_SAMPLES, arr.shape[0])
    out[:n] = arr[:n]
    return out


def mix_parts(*arrs: np.ndarray) -> np.ndarray:
    """Jumlahkan beberapa array mono 1D dengan padding otomatis ke durasi terpanjang."""
    max_n = max(a.size for a in arrs)
    out = np.zeros(max_n, dtype=np.float32)
    for a in arrs:
        out[: a.size] += a.astype(np.float32)
    return out


def add_mono(buf: np.ndarray, t_sec: float, sig: np.ndarray, gain: float = 1.0, pan: float = 0.0) -> None:
    """Campurkan sinyal mono ke buffer stereo dengan pan (-1 kiri .. +1 kanan)."""
    idx0 = int(round(t_sec * SR))
    if idx0 >= N_SAMPLES or sig.size == 0:
        return
    src_start = max(0, -idx0)
    dst_start = max(0, idx0)
    count = min(sig.size - src_start, N_SAMPLES - dst_start)
    if count <= 0:
        return
    ang = (max(-1.0, min(1.0, pan)) + 1.0) * (math.pi * 0.25)
    gl = float(gain) * math.cos(ang) * 1.15
    gr = float(gain) * math.sin(ang) * 1.15
    seg = sig[src_start : src_start + count].astype(np.float32)
    buf[dst_start : dst_start + count, 0] += seg * gl
    buf[dst_start : dst_start + count, 1] += seg * gr


def tone_burst(freq_start: float, freq_end: float, dur: float, wave_type: str = "sine", decay: float = 6.0, attack: float = 0.004) -> np.ndarray:
    n = max(1, int(round(dur * SR)))
    t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float64)
    freqs = np.linspace(freq_start, freq_end, n)
    phase = 2.0 * np.pi * np.cumsum(freqs) / SR
    if wave_type == "sine":
        s = np.sin(phase)
    elif wave_type == "tri":
        s = 2.0 * np.abs(2.0 * ((phase / (2.0 * np.pi)) % 1.0) - 1.0) - 1.0
    else:
        s = np.tanh(2.4 * np.sin(phase))
    env = np.exp(-decay * t / max(0.01, dur))
    att_n = max(1, int(attack * SR))
    if att_n < n:
        env[:att_n] *= np.linspace(0.0, 1.0, att_n)
    rel_n = max(1, int(0.008 * SR))
    if rel_n < n:
        env[-rel_n:] *= np.linspace(1.0, 0.0, rel_n)
    return (s * env).astype(np.float32)


def pink_noise_stereo(n_samples: int, seed: int = 101) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = np.zeros((n_samples, 2), dtype=np.float32)
    for ch in range(2):
        w = rng.standard_normal(n_samples)
        # Filter 1-pole sederhana membentuk tekstur hujan / desis hangat
        b0 = b1 = b2 = 0.0
        y = np.empty(n_samples, dtype=np.float64)
        for i in range(0, n_samples, 4096):
            blk = w[i : i + 4096]
            # Vektorisasi FFT low-shelf + gentle roll-off untuk kecepatan tinggi
            y[i : i + len(blk)] = blk
        spec = np.fft.rfft(y)
        freqs = np.fft.rfftfreq(n_samples, 1.0 / SR)
        shape = 1.0 / np.sqrt(np.maximum(freqs, 40.0))
        # Band-pass hangat hujan (220 Hz - 4200 Hz)
        shape *= np.clip((freqs - 120.0) / 280.0, 0.0, 1.0) * np.exp(-freqs / 4200.0)
        flt = np.fft.irfft(spec * shape, n=n_samples)
        flt /= max(1e-6, float(np.std(flt)))
        out[:, ch] = flt.astype(np.float32)
    return out


def filtered_noise_burst(dur: float, f_low: float, f_high: float, seed: int = 7, env_pow: float = 1.0) -> np.ndarray:
    n = max(16, int(round(dur * SR)))
    rng = np.random.default_rng(seed)
    w = rng.standard_normal(n)
    spec = np.fft.rfft(w)
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    bp = ((freqs >= f_low) & (freqs <= f_high)).astype(np.float64)
    # Soft roll-off
    bp *= np.exp(-((freqs - 0.5 * (f_low + f_high)) / max(80.0, 0.5 * (f_high - f_low))) ** 2 * 0.6)
    s = np.fft.irfft(spec * bp, n=n)
    s /= max(1e-6, float(np.max(np.abs(s))))
    t = np.linspace(0.0, 1.0, n, endpoint=False)
    env = np.sin(np.pi * t) ** env_pow
    return (s * env).astype(np.float32)


def karplus_strong_pluck(freq: float, dur: float, brightness: float = 0.44, seed: int = 1) -> np.ndarray:
    """Petikan gitar akustik hangat (Karplus-Strong)."""
    n = max(16, int(round(dur * SR)))
    period = max(4, int(round(SR / freq)))
    rng = np.random.default_rng(seed)
    buf = rng.uniform(-1.0, 1.0, period).astype(np.float64)
    # Haluskan eksitasi awal agar terdengar seperti jari memetik senar nilon/akustik
    for _ in range(2):
        buf = 0.5 * buf + 0.5 * np.roll(buf, 1)

    out = np.zeros(n, dtype=np.float64)
    decay = 0.9968
    idx = 0
    for i in range(n):
        nxt = (idx + 1) % period
        val = decay * ((1.0 - brightness) * buf[idx] + brightness * buf[nxt])
        out[i] = val
        buf[idx] = val
        idx = nxt

    rel = min(n, int(0.08 * SR))
    out[-rel:] *= np.linspace(1.0, 0.0, rel)
    mx = float(np.max(np.abs(out)))
    if mx > 1e-6:
        out /= mx
    return out.astype(np.float32)


def build_sfx_track() -> np.ndarray:
    sfx = np.zeros((N_SAMPLES, 2), dtype=np.float32)

    # --- SCENE 1 (0-8s): Kamar Kost Hook ---
    # Alarm HP BEEP! BEEP! (0.15s, 0.70s, 1.25s, 2.05s) + getar HP
    for bt in [0.15, 0.31, 0.72, 0.88, 1.32, 1.48, 2.05, 2.21, 3.85, 4.01]:
        beep = tone_burst(2420.0, 2380.0, 0.11, "square", decay=2.2, attack=0.003)
        add_mono(sfx, bt, beep, gain=0.22, pan=0.28)
    for vt in [0.12, 1.28, 2.75, 4.10]:
        t = np.linspace(0.0, 0.36, int(0.36 * SR), endpoint=False)
        vib = np.sin(2.0 * np.pi * 135.0 * t) * np.sin(np.pi * t / 0.36) * 0.5
        add_mono(sfx, vt, vib.astype(np.float32), gain=0.14, pan=0.28)
    # Low battery 1% warning descending chime (3.15s)
    add_mono(sfx, 3.15, tone_burst(880.0, 620.0, 0.14, "sine", decay=5.0), gain=0.20, pan=0.0)
    add_mono(sfx, 3.31, tone_burst(560.0, 340.0, 0.24, "sine", decay=6.5), gain=0.22, pan=0.0)
    # Tepuk HP di kasur (4.92s)
    thud = mix_parts(tone_burst(165.0, 52.0, 0.16, "sine", decay=9.0), filtered_noise_burst(0.10, 120, 900, seed=12) * 0.45)
    add_mono(sfx, 4.92, thud, gain=0.36, pan=0.20)
    # Pintu berderit & dibuka (7.30s)
    add_mono(sfx, 7.30, tone_burst(290.0, 380.0, 0.28, "tri", decay=4.0) * 0.5, gain=0.12, pan=-0.25)

    # --- SCENE 2 (8-18s): Lorong Kost & Bu Ratna ---
    # Langkah sandal/sepatu terburu-buru (8.2s - 9.6s)
    for si, st in enumerate([8.22, 8.58, 8.95, 9.32]):
        step = mix_parts(tone_burst(140.0, 58.0, 0.08, "sine", decay=11.0) * 0.6, filtered_noise_burst(0.07, 400, 2200, seed=20 + si) * 0.4)
        add_mono(sfx, st, step, gain=0.20, pan=-0.10 if si % 2 == 0 else 0.10)
    # Suara ocehan Bu Ratna dipercepat (fast-forward cartoon chatter bed, pelan di balik VO)
    rng = np.random.default_rng(42)
    t_ch = 10.25
    while t_ch < 15.85:
        dur_c = float(rng.uniform(0.055, 0.095))
        f0 = float(rng.uniform(310.0, 520.0))
        f1 = float(rng.uniform(260.0, 580.0))
        syl = tone_burst(f0, f1, dur_c, "tri", decay=3.5, attack=0.008) * 0.45
        add_mono(sfx, t_ch, syl, gain=0.065, pan=-0.38)
        t_ch += dur_c + float(rng.uniform(0.015, 0.045))
    # Pop keringat komik (14.10s)
    add_mono(sfx, 14.10, tone_burst(520.0, 1180.0, 0.09, "sine", decay=7.0), gain=0.24, pan=0.15)
    # Langkah mundur Bima cepat (15.0s - 17.3s)
    for si, st in enumerate([15.10, 15.42, 15.74, 16.06, 16.40, 16.75, 17.10]):
        step = mix_parts(tone_burst(130.0, 55.0, 0.065, "sine", decay=12.0), filtered_noise_burst(0.05, 500, 2400, seed=70 + si) * 0.35)
        add_mono(sfx, st, step, gain=0.18, pan=-0.15 if si % 2 == 0 else 0.15)

    # --- TRANSISI WHIP-PAN -> KANTOR (17.65s) ---
    whoosh = filtered_noise_burst(0.46, 180, 3200, seed=99, env_pow=1.6)
    add_mono(sfx, 17.65, whoosh, gain=0.40, pan=0.0)

    # --- SCENE 3 (18-35s): Kantor Open-Space ---
    # Ketikan keyboard mekanis bertubi-tubi (18.4s - 21.1s)
    kt = 18.40
    kseed = 120
    while kt < 21.10:
        clk = filtered_noise_burst(0.024, 1800, 6200, seed=kseed, env_pow=0.7)
        add_mono(sfx, kt, clk, gain=0.16, pan=float(rng.uniform(-0.18, 0.18)))
        kt += float(rng.uniform(0.065, 0.125))
        kseed += 1
    # Notifikasi Slack/WA ting-ting-ting (19.2s, 19.75s, 20.45s, 22.15s)
    for ni, (nt, nf) in enumerate([(19.20, 1318.5), (19.75, 1567.98), (20.45, 1760.0), (22.15, 1567.98)]):
        ping = tone_burst(nf, nf * 1.002, 0.24, "sine", decay=7.0, attack=0.002)
        ping2 = tone_burst(nf * 1.5, nf * 1.5, 0.18, "sine", decay=8.5, attack=0.002) * 0.45
        add_mono(sfx, nt, mix_parts(ping, ping2), gain=0.22, pan=0.25 if ni % 2 == 0 else -0.25)
    # Roda kursi Dina meluncur (21.15s)
    add_mono(sfx, 21.15, filtered_noise_burst(0.65, 140, 820, seed=180, env_pow=1.2), gain=0.20, pan=-0.35)
    # Gebukan tumpukan map Pak Hendra di meja (25.50s)
    slam = mix_parts(tone_burst(145.0, 44.0, 0.22, "sine", decay=8.0), filtered_noise_burst(0.14, 120, 1400, seed=195) * 0.55)
    add_mono(sfx, 25.50, slam, gain=0.40, pan=0.30)
    # Tepuk bahu Pak Hendra 2x (27.30s, 27.85s)
    for pt in [27.30, 27.85]:
        pat = mix_parts(tone_burst(185.0, 72.0, 0.10, "sine", decay=10.0), filtered_noise_burst(0.06, 250, 1100, seed=205) * 0.35)
        add_mono(sfx, pt, pat, gain=0.24, pan=0.18)
    # Kepala ngebul uap komik (29.20s)
    steam_sfx = mix_parts(filtered_noise_burst(1.15, 2200, 6800, seed=220, env_pow=1.1), tone_burst(920.0, 1340.0, 0.70, "sine", decay=3.2, attack=0.05) * 0.25)
    add_mono(sfx, 29.20, steam_sfx, gain=0.22, pan=0.0)
    # Baterai 1% berkedip makin cepat (30.2s - 33.8s)
    for bt in [30.20, 30.85, 31.40, 31.88, 32.30, 32.68, 33.02, 33.34, 33.64]:
        add_mono(sfx, bt, tone_burst(960.0, 780.0, 0.08, "sine", decay=8.0), gain=0.16, pan=0.0)

    # --- SCENE 4 (35-48s): Time-lapse Kantor Sore ke Malam ---
    # Jam dinding berdetak cepat (35.05s - 38.50s)
    tt = 35.05
    step_t = 0.22
    ti = 0
    while tt < 38.45:
        freq_tk = 1850.0 if ti % 2 == 0 else 1420.0
        tick = mix_parts(tone_burst(freq_tk, freq_tk * 0.85, 0.028, "sine", decay=16.0, attack=0.001), filtered_noise_burst(0.02, 1600, 4800, seed=300 + ti) * 0.35)
        add_mono(sfx, tt, tick, gain=0.22, pan=0.25)
        tt += step_t
        step_t = max(0.095, step_t * 0.94)
        ti += 1
    # Lampu neon kantor berkedip lalu mati klik (38.55s, 38.88s, 39.25s)
    for lt in [38.55, 38.88]:
        add_mono(sfx, lt, mix_parts(filtered_noise_burst(0.14, 100, 3200, seed=350), tone_burst(120.0, 120.0, 0.12, "square", decay=4.0) * 0.25), gain=0.18, pan=0.0)
    add_mono(sfx, 39.25, tone_burst(190.0, 55.0, 0.14, "sine", decay=9.5), gain=0.28, pan=0.0)
    # Helaan napas berat Bima (42.80s)
    sigh = filtered_noise_burst(1.15, 220, 1450, seed=390, env_pow=1.4)
    add_mono(sfx, 42.80, sigh, gain=0.16, pan=0.0)
    # Komputer/monitor mati klik -> hening dramatis (45.20s)
    add_mono(sfx, 45.20, tone_burst(320.0, 68.0, 0.16, "sine", decay=8.5), gain=0.26, pan=0.0)

    # --- SCENE 5 & 6 (48-75s): Warkop Malam / Gerimis ---
    # Hujan gerimis stereo hangat (48.0s - 75.0s)
    rain_len = N_SAMPLES - int(48.0 * SR)
    rain_bed = pink_noise_stereo(rain_len, seed=500)
    t_r = np.linspace(0.0, 27.0, rain_len, endpoint=False, dtype=np.float32)
    fade_in = np.clip(t_r / 1.4, 0.0, 1.0)
    fade_out = np.clip((27.0 - t_r) / 1.8, 0.0, 1.0)
    rain_env = (fade_in * fade_out)[:, None]
    sfx[int(48.0 * SR) :] += rain_bed * rain_env * 0.055
    # Rintik air lembut sesekali
    for di in range(28):
        dt = 48.6 + di * 0.88 + float(rng.uniform(-0.2, 0.2))
        if dt < 73.5:
            drop = tone_burst(float(rng.uniform(1100, 2400)), float(rng.uniform(1600, 3200)), 0.045, "sine", decay=11.0)
            add_mono(sfx, dt, drop, gain=0.055, pan=float(rng.uniform(-0.75, 0.75)))

    # Minyak goreng mendesis pelan di wajan belakang (50.2s - 62.5s)
    sizzle = pink_noise_stereo(int(12.5 * SR), seed=610)
    ts = np.linspace(0.0, 12.5, sizzle.shape[0], endpoint=False, dtype=np.float32)
    s_env = (np.clip(ts / 1.2, 0.0, 1.0) * np.clip((12.5 - ts) / 2.2, 0.0, 1.0))[:, None]
    sfx[int(50.2 * SR) : int(50.2 * SR) + sizzle.shape[0]] += sizzle * s_env * 0.032

    # Gelas kopi ditaruh di meja kayu: klak! (54.60s) & piring pisang goreng (55.60s)
    klak = mix_parts(tone_burst(480.0, 190.0, 0.085, "sine", decay=12.0), filtered_noise_burst(0.04, 700, 3600, seed=620) * 0.45)
    add_mono(sfx, 54.60, klak, gain=0.34, pan=0.08)
    piring = mix_parts(tone_burst(640.0, 240.0, 0.075, "sine", decay=13.0), filtered_noise_burst(0.035, 900, 4200, seed=625) * 0.35)
    add_mono(sfx, 55.60, piring, gain=0.28, pan=-0.12)
    # Mas Agung menepuk meja pelan 2x (57.70s, 58.38s)
    for wt in [57.70, 58.38]:
        wpat = tone_burst(155.0, 62.0, 0.11, "sine", decay=10.5)
        add_mono(sfx, wt, wpat, gain=0.22, pan=0.18)

    # Charging lembut DING! saat baterai berubah hijau ke 15% (66.45s / F1595)
    ding = mix_parts(
        tone_burst(1046.5, 1046.5, 1.25, "sine", decay=4.5, attack=0.004) * 0.55,
        tone_burst(1318.5, 1318.5, 1.10, "sine", decay=5.2, attack=0.005) * 0.35,
        tone_burst(1567.98, 1567.98, 0.95, "sine", decay=6.0, attack=0.005) * 0.25,
        tone_burst(2093.0, 2093.0, 0.75, "sine", decay=7.0, attack=0.004) * 0.15,
    )
    add_mono(sfx, 66.45, ding, gain=0.32, pan=0.0)
    return sfx


def build_warm_acoustic_bgm() -> np.ndarray:
    """Arpeggio gitar akustik hangat Karplus-Strong masuk lembut di Warkop (63.4s - 74.8s)."""
    bgm = np.zeros((N_SAMPLES, 2), dtype=np.float32)
    # Akor progresi hangat Cmaj7 -> G6 -> Am7 -> Fmaj7 -> C
    chords = [
        # (start_t, [(offset, freq_hz, pan), ...])
        (63.40, [(0.00, 130.81, -0.25), (0.36, 196.00, -0.10), (0.72, 246.94, 0.12), (1.08, 329.63, 0.28), (1.52, 246.94, 0.10)]),
        (65.40, [(0.00, 123.47, -0.22), (0.36, 196.00, -0.08), (0.72, 293.66, 0.14), (1.08, 329.63, 0.26), (1.52, 293.66, 0.12)]),
        (67.40, [(0.00, 110.00, -0.24), (0.36, 196.00, -0.06), (0.72, 261.63, 0.12), (1.08, 329.63, 0.25), (1.52, 261.63, 0.08)]),
        (69.40, [(0.00, 87.31, -0.26),  (0.36, 174.61, -0.10), (0.72, 220.00, 0.10), (1.08, 329.63, 0.24), (1.52, 261.63, 0.08)]),
        (71.45, [(0.00, 130.81, -0.18), (0.14, 196.00, -0.06), (0.28, 261.63, 0.08), (0.42, 329.63, 0.20), (0.56, 392.00, 0.28)]),
    ]
    note_idx = 1
    for ch_start, notes in chords:
        for off, freq, pan in notes:
            t_play = ch_start + off
            dur = min(3.2, max(0.8, 74.6 - t_play))
            if dur <= 0.2:
                continue
            pluck = karplus_strong_pluck(freq, dur=dur, brightness=0.38, seed=900 + note_idx)
            add_mono(bgm, t_play, pluck, gain=0.16, pan=pan)
            note_idx += 1

    # Fade out halus sebelum detik ke-75.0
    t_all = np.linspace(0.0, DURATION, N_SAMPLES, endpoint=False, dtype=np.float32)
    tail_fade = np.clip((74.85 - t_all) / 1.4, 0.0, 1.0)[:, None]
    bgm *= tail_fade
    return bgm


def compute_vo_envelope(vo: np.ndarray) -> np.ndarray:
    """Amplop halus VO untuk ducking SFX/BGM secara alami saat narasi berbicara."""
    mono = np.max(np.abs(vo), axis=1)
    # Block-average tiap ~40ms lalu interpolasi untuk menghindari loop Python lambat
    hop = 1764
    pad = (-len(mono)) % hop
    m_pad = np.pad(mono, (0, pad)).reshape((-1, hop))
    peaks = np.max(m_pad, axis=1)
    # Smooth IIR ringan pada blok (panjang ~1875)
    sm = np.copy(peaks)
    for i in range(1, len(sm)):
        a = 0.35 if peaks[i] > sm[i - 1] else 0.08
        sm[i] = (1.0 - a) * sm[i - 1] + a * peaks[i]
    x_blk = np.arange(len(sm)) * hop + hop * 0.5
    env = np.interp(np.arange(len(mono)), x_blk, sm).astype(np.float32)
    return np.clip(env * 3.8, 0.0, 1.0)[:, None]


def main() -> None:
    vo_mp3 = AUDIO_DIR / "vo_senin1persen_master.mp3"
    if not vo_mp3.exists():
        raise FileNotFoundError(f"Master VO MP3 tidak ditemukan: {vo_mp3}")

    vo = decode_mp3_to_stereo(vo_mp3)
    sfx = build_sfx_track()
    bgm = build_warm_acoustic_bgm()

    vo_env = compute_vo_envelope(vo)
    sfx_duck = 1.0 - 0.38 * vo_env
    bgm_duck = 1.0 - 0.32 * vo_env

    mix = vo * 1.05 + sfx * sfx_duck + bgm * bgm_duck
    # Soft-clip & normalisasi puncak aman (-1.0 dBFS ~ 0.89)
    mix = np.tanh(mix * 1.02)
    peak = float(np.max(np.abs(mix)))
    if peak > 0.89:
        mix *= 0.89 / peak

    # Fade in/out ultra singkat di ujung 0 dan 75s
    fi = int(0.02 * SR)
    fo = int(0.25 * SR)
    mix[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
    mix[-fo:] *= np.linspace(1.0, 0.0, fo, dtype=np.float32)[:, None]

    out_wav = AUDIO_DIR / "final_mix_75s.wav"
    out_mp3 = AUDIO_DIR / "final_mix_75s.mp3"

    pcm16 = np.clip(mix * 32767.0, -32768, 32767).astype("<i2")
    import wave
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm16.tobytes())

    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(out_wav),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "192k",
            str(out_mp3),
        ],
        capture_output=True,
        check=True,
    )
    print(f"Master Audio Mix OK: {out_wav} & {out_mp3} (peak={float(np.max(np.abs(mix))):.3f})")


if __name__ == "__main__":
    main()
