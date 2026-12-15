#!/usr/bin/env python3
"""『瀬戸内の澪標』第3章「神楽島――祭りの太鼓」向け祭りBGM候補2曲（試聴用）。

2026-12-15に採用された上野利幸風（PC-88時代FM音源っぽいエレピ／
シンセストリングス、哀愁のある長い旋律、控えめなベース、派手な
ドラムや管楽器なし）に寄せた自作曲。既存曲の旋律は使っていない。
ゲーム本体には未組み込み。候補として聞いて選ぶためのプレビュー。

既存 tools/generate_music.py は MIDI→FluidSynth+FluidR3_GM だが、
この環境には FluidSynth/SF2 が無いため、同じ編成・小節構成・
ラップアラウンドループ・音量（mean約-21dB／ピーク約-6dB）を
FM合成＋加算合成の自前レンダラーで再現する。MIDIも併せて出力する
（GM音色: エレピ／シンセストリングス／パッド／フレットレス／太鼓）。

  festival-day   「祭りへの道」  イ短調 82BPM 16小節（昼〜夕方）
  festival-night 「夜神楽の裏側」ホ短調 70BPM 16小節（夜・サスペンス）

使い方: python3 generate_festival_candidates.py
出力: 同フォルダに festival-day.{mp3,mid} / festival-night.{mp3,mid}
"""
import math
import os
import struct
import subprocess
import wave

import numpy as np

SR = 44100
PPQ = 480
HERE = os.path.dirname(os.path.abspath(__file__))

# GMプログラム（0始まり）
EP, FRETLESS, SYNTH_BASS = 4, 35, 38
SYNTH_STRINGS, SYNTH_STRINGS2 = 50, 51
PAD_WARM, PAD_CHOIR, BELL, TAIKO = 89, 91, 14, 116


def chord(root, kind):
    iv = {"maj": [0, 4, 7], "min": [0, 3, 7], "7": [0, 4, 7, 10],
          "m7": [0, 3, 7, 10], "maj7": [0, 4, 7, 11],
          "m9": [0, 3, 7, 10, 14], "9": [0, 4, 7, 10, 14],
          "sus4": [0, 5, 7], "7sus": [0, 5, 7, 10],
          "maj9": [0, 4, 7, 11, 14]}[kind]
    return (root, [root + 12 + i for i in iv])


CH = {}
for _name, _root, _kind in [
    ("Am9", 57, "m9"), ("Fmaj9", 53, "maj9"), ("Cmaj9", 48, "maj9"),
    ("G9", 55, "9"), ("Dm9", 50, "m9"), ("E7sus", 52, "7sus"),
    ("E7", 52, "7"), ("Em9", 52, "m9"), ("Cmaj7", 48, "maj7"),
    ("Am7", 57, "m7"), ("B7", 59, "7"), ("Em", 52, "min"),
    ("Gmaj9", 55, "maj9"), ("F", 53, "maj"),
]:
    CH[_name] = chord(_root, _kind)


# ---------------------------------------------------------------- 楽曲モデル
# note = (pitch, start_beat, dur_beats, velocity, voice)
class Song:
    def __init__(self, bpm, bars=16):
        self.bpm, self.bars, self.bpb = bpm, bars, 4
        self.tracks = {}  # name -> (channel, program, [notes])

    @property
    def seconds(self):
        return self.bars * self.bpb * 60.0 / self.bpm

    def track(self, name, ch, prog):
        self.tracks[name] = (ch, prog, [])
        return name

    def note(self, tr, pitch, bar, beat, dur, vel, voice=None):
        self.tracks[tr][2].append(
            (pitch, (bar * self.bpb + beat), dur, vel, voice or tr))

    def melody(self, tr, bars, vel=88, voice=None):
        for i, bar in enumerate(bars):
            assert abs(sum(b for _, b in bar) - self.bpb) < 1e-6, i
            pos = 0.0
            for pitch, beats in bar:
                if pitch is not None:
                    self.note(tr, pitch, i, pos, beats, vel, voice)
                pos += beats

    def pad(self, tr, prog, vel=34, voice=None, first=0):
        for i, name in enumerate(prog):
            for tone in CH[name][1][1:]:
                self.note(tr, tone, first + i, 0.0, self.bpb, vel, voice)

    def bass(self, tr, prog, vel=60, style="slow", voice=None):
        for i, name in enumerate(prog):
            root = CH[name][0] - 12
            if style == "slow":
                notes = [(root, 0.0, 1.9), (root + 7, 2.0, 0.9),
                         (root + 12, 3.0, 0.9)]
            elif style == "walk":
                notes = [(root, 0.0, 0.9), (root + 7, 1.0, 0.9),
                         (root + 12, 2.0, 0.9), (root + 7, 3.0, 0.9)]
            else:  # sparse: 夜用、半音符だけ
                notes = [(root, 0.0, 1.9), (root, 2.0, 1.9)]
            for pitch, beat, dur in notes:
                self.note(tr, pitch, i, beat, dur, vel, voice)

    def taiko(self, tr, hits, vel=40):
        """hits: [(bar, beat, vel_scale, pitch)] 遠くの太鼓。"""
        for bar, beat, scale, pitch in hits:
            self.note(tr, pitch, bar, beat, 0.5, int(vel * scale), "taiko")


def song_day():
    """「祭りへの道」イ短調82BPM。夕方の参道、遠くの太鼓。

    エレピの長い哀愁旋律が主役。太鼓は3小節目から遠く控えめに、
    祭りの高揚は和声（長調への借用）で作り、音数では作らない。
    """
    prog = (["Am9", "Fmaj9", "Cmaj9", "G9"] +
            ["Am9", "Fmaj9", "Dm9", "E7sus"] +
            ["Fmaj9", "Cmaj9", "Dm9", "E7"] +
            ["Am9", "Fmaj9", "Dm9", "E7sus"])
    s = Song(82)
    ep = s.track("epiano-melody", 0, EP)
    arp = s.track("epiano-arp", 1, EP)
    strings = s.track("synth-strings", 2, SYNTH_STRINGS)
    pad = s.track("warm-pad", 3, PAD_WARM)
    bass = s.track("fretless", 4, FRETLESS)
    bell = s.track("bell", 5, BELL)
    taiko = s.track("taiko-distant", 6, TAIKO)
    s.melody(ep, [
        [(76, 3), (None, 1)], [(72, 2), (74, 2)],
        [(76, 2), (79, 2)], [(76, 3), (None, 1)],
        [(74, 2), (72, 1), (71, 1)], [(72, 3), (None, 1)],
        [(74, 2), (77, 2)], [(76, 4)],
        [(77, 2), (76, 1), (74, 1)], [(76, 3), (None, 1)],
        [(74, 2), (72, 2)], [(71, 2), (68, 2)],
        [(69, 3), (None, 1)], [(72, 2), (74, 2)],
        [(76, 2), (74, 1), (71, 1)], [(76, 4)],
    ], vel=88, voice="epiano")
    # 疎らなエレピ・アルペジオ（2小節に1回、裏拍で応答）
    for i, name in enumerate(prog):
        if i % 2 == 1:
            tones = CH[name][1]
            for k, pitch in enumerate([tones[2], tones[1], tones[3 % len(tones)]]):
                s.note(arp, pitch, i, 2.5 + k * 0.5, 0.48, 30, "epiano")
    s.pad(strings, prog, vel=30, voice="strings")
    s.pad(pad, prog, vel=26, voice="pad")
    s.bass(bass, prog, vel=58, style="walk", voice="fretless")
    for i, name in enumerate(prog):
        if i % 4 == 2:
            tones = CH[name][1]
            s.note(bell, tones[0] + 24, i, 3.5, 0.5, 20, "bell")
    # 遠くの太鼓: 3小節目から。ドン…ドン、4小節ごとに小さな返し
    hits = []
    for bar in range(2, 16):
        hits.append((bar, 0.0, 1.0, 41))
        hits.append((bar, 2.5, 0.7, 41))
        if bar % 4 == 3:
            hits.append((bar, 3.5, 0.55, 43))
    s.taiko(taiko, hits, vel=38)
    return s


def song_night():
    """「夜神楽の裏側」ホ短調70BPM。低く間隔の空いた太鼓。

    シンセストリングスのロングトーンと、不穏な短9度・増4度を含む
    エレピの単音。祭りの裏側の緊張を、音数を減らして作る。
    """
    prog = (["Em9", "Em9", "Cmaj7", "B7"] +
            ["Em9", "F", "Cmaj7", "B7"] +
            ["Am7", "Am7", "Em9", "Em9"] +
            ["F", "Cmaj7", "B7", "B7"])
    s = Song(70)
    ep = s.track("epiano", 0, EP)
    strings = s.track("synth-strings", 1, SYNTH_STRINGS)
    pad = s.track("choir-pad", 2, PAD_CHOIR)
    bass = s.track("synth-bass", 3, SYNTH_BASS)
    taiko = s.track("taiko-low", 4, TAIKO)
    s.melody(ep, [
        [(76, 3), (None, 1)], [(None, 2), (75, 2)],
        [(72, 2), (None, 2)], [(75, 3), (None, 1)],
        [(76, 2), (None, 2)], [(77, 2), (76, 1), (None, 1)],
        [(72, 3), (None, 1)], [(75, 2), (None, 2)],
        [(69, 2), (72, 2)], [(None, 2), (71, 2)],
        [(76, 3), (None, 1)], [(None, 2), (70, 2)],
        [(77, 2), (75, 2)], [(72, 2), (None, 2)],
        [(75, 4)], [(71, 2), (None, 2)],
    ], vel=82, voice="epiano")
    s.pad(strings, prog, vel=36, voice="strings")
    s.pad(pad, prog[8:], vel=24, voice="pad", first=8)
    s.bass(bass, prog, vel=54, style="sparse", voice="synthbass")
    # 低い太鼓: 2小節に1回だけ。終盤だけ裏で一度返す
    hits = [(bar, 0.0, 1.0, 36) for bar in range(0, 16, 2)]
    hits += [(11, 3.5, 0.6, 36), (15, 3.5, 0.5, 36)]
    s.taiko(taiko, hits, vel=46)
    return s


# ---------------------------------------------------------------- MIDI出力
def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def write_midi(song, path):
    end = int(song.bars * song.bpb * PPQ)
    chunks = []
    cond = [(0, b"\xff\x03" + vlq(9) + b"conductor"),
            (0, b"\xff\x51\x03" + struct.pack(">I", int(60_000_000 / song.bpm))[1:]),
            (0, b"\xff\x58\x04" + bytes([song.bpb, 2, 24, 8]))]
    for name, (ch, prog, notes) in [("conductor", (0, None, []))] + list(song.tracks.items()):
        evs = list(cond) if name == "conductor" else [
            (0, b"\xff\x03" + vlq(len(name)) + name.encode()),
            (0, bytes([0xC0 | ch, prog]))]
        for pitch, beat, dur, vel, _ in notes:
            start = int(beat * PPQ)
            evs.append((start, bytes([0x90 | ch, pitch, vel])))
            evs.append((min(end, start + max(1, int(dur * PPQ) - 8)),
                        bytes([0x80 | ch, pitch, 0])))
        evs.append((end, b"\xff\x2f\x00"))
        evs.sort(key=lambda e: (e[0], 0 if e[1][0] & 0xF0 == 0x80 else 1))
        body, prev = b"", 0
        for tick, data in evs:
            tick = max(tick, prev)
            body += vlq(tick - prev) + data
            prev = tick
        chunks.append(b"MTrk" + struct.pack(">I", len(body)) + body)
    header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ)
    with open(path, "wb") as f:
        f.write(header + b"".join(chunks))


# ---------------------------------------------------------------- FM/加算合成
def freq(pitch):
    return 440.0 * 2 ** ((pitch - 69) / 12)


def env_adsr(n, attack, decay_tau, sustain, release, sr=SR):
    t = np.arange(n) / sr
    e = sustain + (1 - sustain) * np.exp(-t / max(decay_tau, 1e-4))
    a = min(n, int(attack * sr))
    if a > 0:
        e[:a] *= np.linspace(0, 1, a) ** 1.5
    r = min(n, int(release * sr))
    if r > 0:
        e[-r:] *= np.linspace(1, 0, r) ** 1.5
    return e


def voice_epiano(pitch, dur_s, vel):
    """FMエレピ: 減衰する変調指数＋チンの部分音。"""
    n = int((dur_s + 1.2) * SR)
    t = np.arange(n) / SR
    f = freq(pitch)
    idx = 2.6 * np.exp(-t / 0.35) + 0.35 * np.exp(-t / 1.8)
    fm = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * t))
    tine = 0.35 * np.sin(2 * np.pi * f * 3.98 * t) * np.exp(-t / 0.18)
    e = env_adsr(n, 0.004, 0.9, 0.32, 0.25)
    # 音符長を超えたら速く減衰（残響テール分だけ残す）
    over = t > dur_s
    e[over] *= np.exp(-(t[over] - dur_s) / 0.35)
    return (fm + tine) * e * (vel / 127) * 0.5


def voice_strings(pitch, dur_s, vel):
    """シンセストリングス: デチューンした倍音列、遅いアタックとビブラート。"""
    n = int((dur_s + 0.8) * SR)
    t = np.arange(n) / SR
    f = freq(pitch)
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.2 * t) * np.minimum(1, t / 0.8)
    out = np.zeros((n, 2))
    for side, det in enumerate((-6, 6)):  # cents
        ph = 2 * np.pi * f * (2 ** (det / 1200)) * np.cumsum(vib) / SR
        sig = sum(np.sin(k * ph) / k ** 1.7 for k in range(1, 7))
        out[:, side] = sig
    e = env_adsr(n, 0.55, 2.5, 0.85, 0.6)
    return out * e[:, None] * (vel / 127) * 0.16


def voice_pad(pitch, dur_s, vel):
    n = int((dur_s + 0.8) * SR)
    t = np.arange(n) / SR
    f = freq(pitch)
    out = np.zeros((n, 2))
    for side, det in enumerate((-4, 4)):
        ff = f * (2 ** (det / 1200))
        out[:, side] = (np.sin(2 * np.pi * ff * t)
                        + 0.4 * np.sin(2 * np.pi * ff * 2 * t)
                        + 0.12 * np.sin(2 * np.pi * ff * 3 * t))
    e = env_adsr(n, 0.8, 3.0, 0.9, 0.7)
    return out * e[:, None] * (vel / 127) * 0.13


def voice_bass(pitch, dur_s, vel, synth=False):
    n = int((dur_s + 0.4) * SR)
    t = np.arange(n) / SR
    f = freq(pitch)
    scoop = 1 - 0.012 * np.exp(-t / 0.09)  # フレットレスの滑り込み
    ph = 2 * np.pi * f * np.cumsum(scoop) / SR
    sig = np.sin(ph) + (0.45 if synth else 0.3) * np.sin(2 * ph)
    if synth:
        sig += 0.15 * np.sin(3 * ph)
    e = env_adsr(n, 0.03 if synth else 0.06, 1.2, 0.7, 0.18)
    over = t > dur_s
    e[over] *= np.exp(-(t[over] - dur_s) / 0.15)
    return sig * e * (vel / 127) * 0.42


def voice_bell(pitch, dur_s, vel):
    n = int(1.6 * SR)
    t = np.arange(n) / SR
    f = freq(pitch)
    idx = 3.0 * np.exp(-t / 0.25)
    sig = np.sin(2 * np.pi * f * t + idx * np.sin(2 * np.pi * f * 2.76 * t))
    return sig * np.exp(-t / 0.7) * (vel / 127) * 0.22


def voice_taiko(pitch, dur_s, vel, rng):
    """遠くの太鼓: ピッチが落ちる低音＋ローパスした皮のノイズ。"""
    n = int(1.8 * SR)
    t = np.arange(n) / SR
    f0 = freq(pitch) * 1.9
    f = f0 * (0.55 + 0.45 * np.exp(-t / 0.09))
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t / 0.42)
    noise = rng.standard_normal(n)
    k = np.exp(-np.arange(240) / 60.0)
    noise = np.convolve(noise, k / k.sum(), mode="same") * np.exp(-t / 0.07)
    return (body + 1.6 * noise) * (vel / 127) * 0.85


VOICES = {
    "epiano": lambda p, d, v, rng: voice_epiano(p, d, v),
    "strings": lambda p, d, v, rng: voice_strings(p, d, v),
    "pad": lambda p, d, v, rng: voice_pad(p, d, v),
    "fretless": lambda p, d, v, rng: voice_bass(p, d, v),
    "synthbass": lambda p, d, v, rng: voice_bass(p, d, v, synth=True),
    "bell": lambda p, d, v, rng: voice_bell(p, d, v),
    "taiko": voice_taiko,
}
# パン（-1..1）と残響送り量。太鼓は遠く＝残響多め・直接音控えめ
PAN = {"epiano": 0.0, "strings": 0.0, "pad": 0.0, "fretless": 0.0,
       "synthbass": 0.0, "bell": 0.35, "taiko": -0.15}
WET = {"epiano": 0.35, "strings": 0.4, "pad": 0.45, "fretless": 0.12,
       "synthbass": 0.1, "bell": 0.6, "taiko": 0.85}


def reverb_ir(rng, seconds=2.6):
    n = int(seconds * SR)
    t = np.arange(n) / SR
    ir = rng.standard_normal((n, 2)) * np.exp(-t / 0.75)[:, None]
    # 高域を落として遠く・温かく
    k = np.exp(-np.arange(160) / 45.0)
    k /= k.sum()
    for c in range(2):
        ir[:, c] = np.convolve(ir[:, c], k, mode="same")
    return ir / np.sqrt((ir ** 2).sum())


def render(song, name):
    rng = np.random.default_rng(20261215)
    spb = 60.0 / song.bpm
    loop_n = int(round(song.seconds * SR))
    total_n = loop_n + int(4.0 * SR)  # 残響テール分
    dry = np.zeros((total_n, 2))
    wet = np.zeros((total_n, 2))
    for tr_name, (ch, prog, notes) in song.tracks.items():
        for pitch, beat, dur, vel, voice in notes:
            sig = VOICES[voice](pitch, dur * spb, vel, rng)
            if sig.ndim == 1:
                pan = PAN[voice]
                gl = math.cos((pan + 1) * math.pi / 4)
                gr = math.sin((pan + 1) * math.pi / 4)
                sig = np.column_stack([sig * gl, sig * gr])
            start = int(beat * spb * SR)
            end = min(total_n, start + len(sig))
            if end <= start:
                continue
            dry[start:end] += sig[:end - start]
            wet[start:end] += sig[:end - start] * WET[voice]
    ir = reverb_ir(rng)
    wet_rev = np.zeros_like(wet)
    for c in range(2):  # FFT畳み込み（直接畳み込みは遅すぎる）
        nfft = 1 << int(np.ceil(np.log2(total_n + len(ir))))
        wet_rev[:, c] = np.fft.irfft(
            np.fft.rfft(wet[:, c], nfft) * np.fft.rfft(ir[:, c], nfft),
            nfft)[:total_n]
    mix = dry + wet_rev * 0.55
    # ラップアラウンド: 小節ちょうどで切り、残響テールを冒頭に重ねる
    loop = mix[:loop_n].copy()
    tail = mix[loop_n:]
    loop[:len(tail)] += tail
    # 軽いソフトクリップで既存曲と同程度の密度に
    loop = np.tanh(loop * 0.8) / 0.8
    # 音量そろえ: mean約-21dB、ピーク約-6dB（MP3化で約0.3dB下がる分を見込む）
    rms = math.sqrt(float((loop ** 2).mean()))
    peak = float(np.abs(loop).max())
    gain_db = min(-20.7 - 20 * math.log10(rms), -6.0 - 20 * math.log10(peak))
    loop *= 10 ** (gain_db / 20)
    wav_path = os.path.join(HERE, f"{name}.wav")
    with wave.open(wav_path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(loop, -1, 1) * 32767).astype("<i2").tobytes())
    mp3_path = os.path.join(HERE, f"{name}.mp3")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", wav_path,
                    "-c:a", "libmp3lame", "-b:a", "192k", mp3_path], check=True)
    os.remove(wav_path)
    write_midi(song, os.path.join(HERE, f"{name}.mid"))
    rms2 = math.sqrt(float((loop ** 2).mean()))
    peak2 = float(np.abs(loop).max())
    print(f"{name}: {song.bpm}BPM {song.bars}bars {song.seconds:.1f}s "
          f"mean {20 * math.log10(rms2):.1f}dB peak {20 * math.log10(peak2):.1f}dB "
          f"-> {mp3_path} ({os.path.getsize(mp3_path)} bytes)")


if __name__ == "__main__":
    render(song_day(), "festival-day")
    render(song_night(), "festival-night")
