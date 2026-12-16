#!/usr/bin/env python3
"""環境音・効果音を合成して audio/*.ogg を生成する（外部素材なし）。

環境音は12秒ループ（末尾1秒を先頭へクロスフェードして継ぎ目を消す）。
波=低域ノイズのうねり、祭り=人混みノイズ+遠い太鼓、室内=静かな部屋鳴り、
夜=虫の声。効果音は汽笛・ドア・足音・電話・太鼓・紙。
実行: python3 tools/generate_ambience.py
"""
import subprocess
import numpy as np
from pathlib import Path

SR = 44100
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "audio"
rng = np.random.default_rng(20261217)


def lowpass(x, cutoff):
    # 一次ローパスの簡易実装（FFTで減衰）
    f = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    f *= 1.0 / (1.0 + (freqs / cutoff) ** 2)
    return np.fft.irfft(f, len(x))


def bandpass(x, lo, hi):
    f = np.fft.rfft(x)
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    f *= ((freqs >= lo) & (freqs <= hi))
    return np.fft.irfft(f, len(x))


def norm(x, peak=0.7):
    m = np.max(np.abs(x)) or 1.0
    return x / m * peak


def loopify(x, fade=1.0):
    n = int(fade * SR)
    head, tail = x[:n].copy(), x[-n:].copy()
    w = np.linspace(0, 1, n)
    x = x[:-n].copy()
    x[:n] = head * w + tail * (1 - w)
    return x


def waves(dur=12.0, swell=0.12):
    t = np.arange(int(dur * SR)) / SR
    noise = lowpass(rng.standard_normal(len(t)), 700)
    env = 0.55 + 0.45 * np.sin(2 * np.pi * swell * t + 1.3 * np.sin(2 * np.pi * 0.031 * t))
    hiss = bandpass(rng.standard_normal(len(t)), 1500, 4500) * 0.08
    return norm((noise * env + hiss * env), 0.55)


def gull(t0, dur=0.5, base=1400):
    t = np.arange(int(dur * SR)) / SR
    freq = base * (1 - 0.35 * t / dur) + 120 * np.sin(2 * np.pi * 18 * t)
    phase = 2 * np.pi * np.cumsum(freq) / SR
    env = np.sin(np.pi * t / dur) ** 2
    return np.sin(phase) * env * 0.12


def place(x, sig, at):
    i = int(at * SR)
    end = min(len(x), i + len(sig))
    x[i:end] += sig[:end - i]
    return x


def amb_port():
    x = waves()
    for at, base in [(2.2, 1500), (2.9, 1350), (7.5, 1600), (10.1, 1450)]:
        place(x, gull(at, base=base), at)
    return loopify(norm(x, 0.6))


def amb_ship():
    t = np.arange(12 * SR) / SR
    hum = 0.05 * np.sin(2 * np.pi * 55 * t) + 0.03 * np.sin(2 * np.pi * 110 * t)
    return loopify(norm(waves(swell=0.09) * 0.8 + hum, 0.55))


def amb_festival():
    t = np.arange(12 * SR) / SR
    crowd = bandpass(rng.standard_normal(len(t)), 300, 2200)
    env = 0.7 + 0.3 * np.sin(2 * np.pi * 0.07 * t)
    x = crowd * env * 0.35
    # 遠い太鼓（ドン・ドン・ドドン）
    for beat in range(6):
        for off, amp in [(0, 0.5), (0.55, 0.35), (1.1, 0.45), (1.38, 0.3)]:
            at = beat * 2.0 + off
            tt = np.arange(int(0.35 * SR)) / SR
            drum = np.sin(2 * np.pi * (85 - 30 * tt) * tt) * np.exp(-tt * 14) * amp
            place(x, lowpass(drum, 400), at)
    return loopify(norm(x, 0.6))


def amb_indoor():
    t = np.arange(12 * SR) / SR
    room = lowpass(rng.standard_normal(len(t)), 250) * 0.05
    # 柱時計の秒針
    for sec in range(12):
        tt = np.arange(int(0.03 * SR)) / SR
        tick = np.sin(2 * np.pi * 2000 * tt) * np.exp(-tt * 180) * 0.05
        place(room, tick, sec + 0.5)
    return loopify(norm(room, 0.35))


def amb_night():
    t = np.arange(12 * SR) / SR
    x = waves(swell=0.08) * 0.35
    for base, rate, amp in [(4200, 13, 0.035), (5100, 17, 0.025), (3600, 11, 0.03)]:
        chirp = np.sin(2 * np.pi * base * t) * (np.sin(2 * np.pi * rate * t) > 0.55)
        chirp *= 0.6 + 0.4 * np.sin(2 * np.pi * 0.05 * t + base)
        x += chirp * amp
    return loopify(norm(x, 0.5))


def amb_orchard():
    t = np.arange(12 * SR) / SR
    wind = lowpass(rng.standard_normal(len(t)), 500)
    env = 0.4 + 0.6 * (0.5 + 0.5 * np.sin(2 * np.pi * 0.06 * t)) ** 2
    x = wind * env * 0.4
    for at in [1.8, 5.4, 9.2]:  # 小鳥
        tt = np.arange(int(0.22 * SR)) / SR
        freq = 2800 + 900 * np.sin(2 * np.pi * 9 * tt)
        bird = np.sin(2 * np.pi * np.cumsum(freq) / SR) * np.sin(np.pi * tt / 0.22) ** 2 * 0.06
        place(x, bird, at)
    return loopify(norm(x, 0.5))


def se_horn():
    t = np.arange(int(2.2 * SR)) / SR
    env = np.minimum(1, t / 0.25) * np.exp(-np.maximum(0, t - 1.4) * 2.2)
    x = sum(np.sin(2 * np.pi * f * t) * a for f, a in [(164, 0.5), (220, 0.4), (330, 0.2)])
    return norm(x * env, 0.65)


def se_door():
    t = np.arange(int(0.9 * SR)) / SR
    creak = np.sin(2 * np.pi * (300 + 500 * t) * t) * np.exp(-t * 3) * 0.15
    thud_t = np.arange(int(0.25 * SR)) / SR
    thud = np.sin(2 * np.pi * 75 * thud_t) * np.exp(-thud_t * 18) * 0.6
    x = creak.copy()
    place(x, thud, 0.55)
    return norm(x, 0.6)


def se_steps():
    x = np.zeros(int(1.6 * SR))
    for i in range(4):
        tt = np.arange(int(0.12 * SR)) / SR
        step = lowpass(rng.standard_normal(len(tt)), 600) * np.exp(-tt * 30)
        place(x, step * (0.5 if i % 2 else 0.65), i * 0.38)
    return norm(x, 0.55)


def se_phone():
    x = np.zeros(int(1.8 * SR))
    for start in [0, 0.9]:
        tt = np.arange(int(0.7 * SR)) / SR
        ring = (np.sin(2 * np.pi * 1250 * tt) + np.sin(2 * np.pi * 1660 * tt)) \
            * (np.sin(2 * np.pi * 20 * tt) > 0) * 0.12
        place(x, ring, start)
    return norm(x, 0.5)


def se_drum():
    x = np.zeros(int(1.4 * SR))
    for at, amp in [(0, 0.8), (0.45, 0.55), (0.9, 0.9)]:
        tt = np.arange(int(0.4 * SR)) / SR
        drum = np.sin(2 * np.pi * (95 - 35 * tt) * tt) * np.exp(-tt * 11) * amp
        place(x, drum, at)
    return norm(x, 0.7)


def se_page():
    t = np.arange(int(0.45 * SR)) / SR
    x = bandpass(rng.standard_normal(len(t)), 1200, 6000) * np.sin(np.pi * t / 0.45) ** 1.5
    return norm(x, 0.45)


def write_ogg(name, x):
    stereo = np.stack([x, x * 0.96], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype("<i2").tobytes()
    path = OUT / f"{name}.ogg"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", str(SR),
         "-ac", "2", "-i", "-", "-c:a", "libvorbis", "-q:a", "4", str(path)],
        input=pcm, check=True)
    print(name, path.stat().st_size)


if __name__ == "__main__":
    write_ogg("amb-waves", loopify(waves()))
    write_ogg("amb-port", amb_port())
    write_ogg("amb-ship", amb_ship())
    write_ogg("amb-festival", amb_festival())
    write_ogg("amb-indoor", amb_indoor())
    write_ogg("amb-night", amb_night())
    write_ogg("amb-orchard", amb_orchard())
    write_ogg("se-horn", se_horn())
    write_ogg("se-door", se_door())
    write_ogg("se-steps", se_steps())
    write_ogg("se-phone", se_phone())
    write_ogg("se-drum", se_drum())
    write_ogg("se-page", se_page())
