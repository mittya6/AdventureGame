#!/usr/bin/env python3
"""『瀬戸内の澪標』BGM 4曲の生成（MIDI作成→FluidSynth→OGG）。

Python標準ライブラリでSMF format 1を構築し、FluidSynth＋FluidR3_GMで
レンダリングする。ループはラップアラウンド処理（小節ちょうどで切り、
残響テールを冒頭に重ねる）でシームレスにする。音量はmean約-21dBにそろえる。

曲目:
  title   「澪標」       ト長調 72BPM 16小節（タイトル／オープニング）
  explore 「島の昼下がり」ヘ長調 84BPM 16小節（島の探索・会話）
  tension 「潮の底」     ニ短調 116BPM 24小節（緊迫・対峙）
  ending  「夕凪」       変ホ長調 66BPM 16小節（結末・余韻）

使い方: python3 tools/generate_music.py
出力: audio/<name>.mid と audio/<name>.ogg
"""
import math
import os
import struct
import subprocess
import wave

PPQ = 480
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUDIO = os.path.join(ROOT, "audio")
SF2 = "/usr/share/sounds/sf2/FluidR3_GM.sf2"

# GMプログラム（0始まり）
PIANO, EP = 0, 4
ACOUSTIC_BASS, FINGER_BASS = 32, 33
CELLO, PIZZ, HARP, TIMPANI = 42, 45, 46, 47
STRINGS, CHOIR = 48, 52
HORN, TROMBONE = 60, 57
CLARINET, OBOE, FLUTE = 71, 68, 73
KICK, SIDESTICK, HAT = 36, 37, 42


def chord(root, kind):
    iv = {"maj": [0, 4, 7], "min": [0, 3, 7], "7": [0, 4, 7, 10],
          "m7": [0, 3, 7, 10], "maj7": [0, 4, 7, 11],
          "m9": [0, 3, 7, 10, 14], "9": [0, 4, 7, 10, 14],
          "maj9": [0, 4, 7, 11, 14]}[kind]
    return (root, [root + 12 + i for i in iv])


CH = {}
for _name, _root, _kind in [
    ("Gmaj9", 55, "maj9"), ("Em9", 52, "m9"), ("Cmaj9", 48, "maj9"),
    ("D9", 50, "9"), ("Am9", 57, "m9"), ("Bm7", 59, "m7"),
    ("Fmaj9", 53, "maj9"), ("Dm9", 50, "m9"), ("Bbmaj7", 58, "maj7"),
    ("C9", 48, "9"), ("Gm9", 55, "m9"), ("Am7", 57, "m7"),
    ("Dm", 50, "min"), ("Bb", 58, "maj"), ("A7", 57, "7"),
    ("Gm", 55, "min"),
    ("Ebmaj9", 51, "maj9"), ("Cm9", 48, "m9"), ("Abmaj7", 56, "maj7"),
    ("Bb9", 58, "9"), ("Fm9", 53, "m9"), ("Gm7", 55, "m7"),
]:
    CH[_name] = chord(_root, _kind)


def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


class Track:
    def __init__(self, name, prog=None):
        self.events = []
        self.meta(0, 0x03, name.encode())
        if prog is not None:
            self.events.append((0, 1, bytes([0xC0, prog])))

    def meta(self, tick, kind, data):
        self.events.append((tick, 0, b"\xff" + bytes([kind]) + vlq(len(data)) + data))

    def note(self, pitch, start, dur, vel):
        self.events.append((start, 3, (pitch, vel)))
        self.events.append((start + max(1, dur - 8), 2, (pitch, 0)))

    def encode(self, ch, end_tick):
        self.meta(end_tick, 0x2F, b"")
        evs = sorted(self.events,
                     key=lambda e: (e[0] if e[2][:2] != b"\xff\x2f" else 10**9, e[1]))
        body, prev = b"", 0
        for tick, order, data in evs:
            tick = max(tick, prev)  # 曲末を超えた分をクランプ
            body += vlq(tick - prev)
            prev = tick
            if isinstance(data, tuple):
                pitch, vel = data
                body += bytes([(0x90 if vel else 0x80) | ch, pitch, vel])
            elif data[0] & 0xF0 == 0xC0:
                body += bytes([0xC0 | ch, data[1]])
            else:
                body += data
        return b"MTrk" + struct.pack(">I", len(body)) + body


class Song:
    def __init__(self, bpm, bars, beats_per_bar=4):
        self.bpm = bpm
        self.bars = bars
        self.bpb = beats_per_bar
        self.tracks = []

    def add(self, ch, name, prog=None):
        tr = Track(name, prog)
        self.tracks.append((ch, tr))
        return tr

    def t(self, bar, beat=0.0):
        return int((bar * self.bpb + beat) * PPQ)

    @property
    def seconds(self):
        return self.bars * self.bpb * 60.0 / self.bpm

    def melody(self, tr, bars, first_bar=0, vel=90):
        for i, bar in enumerate(bars):
            pos = 0.0
            total = sum(b for _, b in bar)
            assert abs(total - self.bpb) < 1e-6, f"bar {i} sum={total}"
            for pitch, beats in bar:
                if pitch is not None:
                    tr.note(pitch, self.t(first_bar + i, pos),
                            int(beats * PPQ), vel)
                pos += beats

    def pad(self, tr, prog, vel=44, first_bar=0):
        for i, name in enumerate(prog):
            for tone in CH[name][1][1:]:
                tr.note(tone, self.t(first_bar + i), self.bpb * PPQ, vel)

    def piano_arp(self, tr, prog, vel=58, first_bar=0):
        """波のような8分アルペジオ。"""
        for i, name in enumerate(prog):
            root, tones = CH[name]
            seq = [root, tones[1], tones[2], tones[3 % len(tones)],
                   tones[0] + 12, tones[2], tones[1], tones[2]]
            for k, pitch in enumerate(seq):
                tr.note(pitch, self.t(first_bar + i, k * 0.5),
                        int(0.48 * PPQ), vel + (10 if k == 0 else 0))

    def piano_comp(self, tr, prog, vel=52, first_bar=0):
        """裏拍のやわらかいコード刻み。"""
        for i, name in enumerate(prog):
            for p in (0.5, 1.5, 2.5, 3.5):
                for tone in CH[name][1][1:4]:
                    tr.note(tone, self.t(first_bar + i, p),
                            int(0.4 * PPQ), vel)

    def bass_line(self, tr, prog, vel=72, first_bar=0, style="slow"):
        for i, name in enumerate(prog):
            root = CH[name][0] - 12
            if style == "slow":
                notes = [(root, 0.0, 1.9), (root + 7, 2.0, 0.9),
                         (root + 12, 3.0, 0.9)]
            elif style == "walk":
                notes = [(root, 0.0, 0.9), (root + 7, 1.0, 0.9),
                         (root + 12, 2.0, 0.9), (root + 7, 3.0, 0.9)]
            else:  # pulse: 緊迫用の刻み
                notes = [(root, k * 0.5, 0.42) for k in range(8)]
            for pitch, beat, dur in notes:
                tr.note(pitch, self.t(first_bar + i, beat),
                        int(dur * PPQ), vel)

    def pizz(self, tr, prog, vel=50, first_bar=0):
        for i, name in enumerate(prog):
            root, tones = CH[name]
            for beat, pitch in ((0.0, root), (1.5, tones[1]),
                                (2.0, root + 12), (3.5, tones[2])):
                tr.note(pitch, self.t(first_bar + i, beat),
                        int(0.4 * PPQ), vel)

    def harp_sparkle(self, tr, prog, vel=40, first_bar=0):
        for i, name in enumerate(prog):
            if i % 2:
                continue
            tones = CH[name][1]
            seq = [tones[0] + 12, tones[2] + 12, tones[1] + 12]
            for k, pitch in enumerate(seq):
                tr.note(pitch, self.t(first_bar + i, 2.0 + k * 0.5),
                        int(0.5 * PPQ), vel)

    def ostinato(self, tr, prog, vel=62, first_bar=0):
        """低弦の8分オスティナート（緊迫）。"""
        for i, name in enumerate(prog):
            root = CH[name][0] - 12
            seq = [root, root, root + 12, root, root, root, root + 10, root + 12]
            for k, pitch in enumerate(seq):
                tr.note(pitch, self.t(first_bar + i, k * 0.5),
                        int(0.44 * PPQ), vel + (14 if k == 0 else 0))

    def timpani(self, tr, prog, vel=84, first_bar=0):
        for i, name in enumerate(prog):
            root = CH[name][0] - 24
            notes = [(root, 0.0, 1.4), (root, 2.5, 0.9)]
            if i % 4 == 3:
                notes += [(root, 3.0 + k * 0.125, 0.12) for k in range(8)]
            for pitch, beat, dur in notes:
                tr.note(pitch, self.t(first_bar + i, beat),
                        int(dur * PPQ), vel)

    def soft_drums(self, tr, bars, vel=44, first_bar=0):
        for i in range(bars):
            bar = first_bar + i
            tr.note(KICK, self.t(bar), PPQ // 2, vel)
            tr.note(SIDESTICK, self.t(bar, 1.0), PPQ // 2, vel - 6)
            tr.note(KICK, self.t(bar, 2.5), PPQ // 2, vel - 10)
            tr.note(SIDESTICK, self.t(bar, 3.0), PPQ // 2, vel - 6)
            for k in range(8):
                tr.note(HAT, self.t(bar, k * 0.5), PPQ // 4,
                        26 if k % 2 == 0 else 18)

    def write(self, path):
        end = self.t(self.bars)
        cond = Track("conductor")
        cond.meta(0, 0x51, struct.pack(">I", int(60_000_000 / self.bpm))[1:])
        cond.meta(0, 0x58, bytes([self.bpb, 2, 24, 8]))
        chunks = [cond.encode(0, end)]
        for ch, tr in self.tracks:
            chunks.append(tr.encode(ch, end))
        header = b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ)
        with open(path, "wb") as f:
            f.write(header + b"".join(chunks))


# ---------------------------------------------------------------- 曲定義

def song_title():
    """「澪標」ト長調72BPM。海と島影、旅の始まり。"""
    prog = (["Gmaj9", "Em9", "Cmaj9", "D9"] +
            ["Gmaj9", "Em9", "Am9", "D9"] +
            ["Cmaj9", "Bm7", "Am9", "D9"] +
            ["Gmaj9", "Em9", "Am9", "D9"])
    s = Song(72, 16)
    flute = s.add(0, "flute", FLUTE)
    piano = s.add(1, "piano", PIANO)
    strings = s.add(2, "strings", STRINGS)
    cello = s.add(3, "cello", CELLO)
    harp = s.add(4, "harp", HARP)
    s.melody(flute, [
        [(74, 2), (71, 1), (69, 1)], [(71, 3), (69, 1)],
        [(72, 2), (71, 1), (69, 1)], [(74, 4)],
        [(76, 2), (74, 1), (71, 1)], [(72, 3), (71, 1)],
        [(69, 2), (71, 1), (72, 1)], [(74, 4)],
        [(76, 2), (79, 1), (76, 1)], [(74, 3), (71, 1)],
        [(72, 2), (69, 1), (71, 1)], [(74, 2), (71, 2)],
        [(71, 2), (69, 1), (67, 1)], [(69, 3), (71, 1)],
        [(72, 2), (74, 1), (71, 1)], [(69, 4)],
    ], vel=88)
    s.piano_arp(piano, prog, vel=56)
    s.pad(strings, prog, vel=40)
    s.bass_line(cello, prog, vel=66, style="slow")
    s.harp_sparkle(harp, prog, vel=38)
    return s


def song_explore():
    """「島の昼下がり」ヘ長調84BPM。港・民宿の日常。"""
    prog = (["Fmaj9", "Dm9", "Bbmaj7", "C9"] * 2 +
            ["Gm9", "Am7", "Bbmaj7", "C9"] +
            ["Fmaj9", "Dm9", "Gm9", "C9"])
    s = Song(84, 16)
    clarinet = s.add(0, "clarinet", CLARINET)
    piano = s.add(1, "piano", PIANO)
    pizz = s.add(2, "pizz", PIZZ)
    bass = s.add(3, "bass", ACOUSTIC_BASS)
    drums = s.add(9, "drums")
    s.melody(clarinet, [
        [(69, 1), (72, 1), (74, 2)], [(72, 1), (69, 1), (65, 2)],
        [(70, 2), (69, 1), (67, 1)], [(72, 4)],
        [(69, 1), (72, 1), (77, 2)], [(76, 1), (74, 1), (72, 2)],
        [(74, 2), (72, 1), (70, 1)], [(69, 4)],
        [(70, 2), (74, 2)], [(72, 2), (76, 2)],
        [(74, 1), (72, 1), (70, 1), (69, 1)], [(72, 4)],
        [(77, 2), (74, 1), (72, 1)], [(74, 3), (72, 1)],
        [(70, 2), (69, 1), (67, 1)], [(69, 2), (72, 2)],
    ], vel=84)
    s.piano_comp(piano, prog, vel=50)
    s.pizz(pizz, prog, vel=48)
    s.bass_line(bass, prog, vel=70, style="walk")
    s.soft_drums(drums, 16, vel=42)
    return s


def song_tension():
    """「潮の底」ニ短調116BPM。事件の核心、不穏と推進力。"""
    prog8 = ["Dm", "Dm", "Bb", "A7", "Dm", "Dm", "Gm", "A7"]
    prog = prog8 * 3
    s = Song(116, 24)
    oboe = s.add(0, "oboe", OBOE)
    strings = s.add(1, "strings", STRINGS)
    piano = s.add(2, "piano", PIANO)
    choir = s.add(3, "choir", CHOIR)
    horn = s.add(4, "horn", HORN)
    timp = s.add(5, "timpani", TIMPANI)
    phrase = [
        [(74, 2), (None, 2)], [(73, 2), (None, 2)],
        [(70, 3), (69, 1)], [(73, 4)],
        [(74, 1), (76, 1), (77, 2)], [(76, 2), (74, 2)],
        [(75, 2), (74, 1), (73, 1)], [(69, 4)],
    ]
    s.melody(oboe, phrase, first_bar=0, vel=86)
    s.melody(oboe, phrase, first_bar=8, vel=92)
    s.melody(oboe, [[(p + 12 if p else None, b) for p, b in bar]
                    for bar in phrase], first_bar=16, vel=90)
    s.ostinato(strings, prog, vel=60)
    s.bass_line(piano, prog, vel=74, style="pulse")
    s.pad(choir, prog[8:], vel=36, first_bar=8)
    # 後半にホルンの低音ヒットを足して圧を上げる
    for i, name in enumerate(prog[16:], start=16):
        root = CH[name][0] - 12
        for beat in (0.0, 1.5, 2.5):
            horn.note(root, s.t(i, beat), int(0.4 * PPQ), 78)
            horn.note(root + 7, s.t(i, beat), int(0.4 * PPQ), 70)
    s.timpani(timp, prog, vel=82)
    return s


def song_ending():
    """「夕凪」変ホ長調66BPM。解決後の夕景、静かで温かい。"""
    prog = (["Ebmaj9", "Cm9", "Abmaj7", "Bb9"] +
            ["Ebmaj9", "Cm9", "Fm9", "Bb9"] +
            ["Abmaj7", "Gm7", "Fm9", "Bb9"] +
            ["Ebmaj9", "Cm9", "Fm9", "Bb9"])
    s = Song(66, 16)
    horn = s.add(0, "horn", HORN)
    piano = s.add(1, "piano", PIANO)
    strings = s.add(2, "strings", STRINGS)
    cello = s.add(3, "cello", CELLO)
    harp = s.add(4, "harp", HARP)
    s.melody(horn, [
        [(75, 2), (74, 1), (72, 1)], [(74, 3), (72, 1)],
        [(72, 2), (70, 1), (67, 1)], [(70, 4)],
        [(75, 2), (79, 1), (75, 1)], [(74, 3), (72, 1)],
        [(72, 2), (74, 1), (75, 1)], [(74, 4)],
        [(77, 2), (75, 1), (74, 1)], [(75, 3), (74, 1)],
        [(72, 2), (70, 1), (72, 1)], [(74, 2), (70, 2)],
        [(72, 2), (70, 1), (67, 1)], [(70, 3), (72, 1)],
        [(74, 2), (72, 1), (70, 1)], [(75, 4)],
    ], vel=82)
    s.piano_arp(piano, prog, vel=52)
    s.pad(strings, prog, vel=42)
    s.bass_line(cello, prog, vel=64, style="slow")
    s.harp_sparkle(harp, prog, vel=36)
    return s


SONGS = {
    "title": song_title,
    "explore": song_explore,
    "tension": song_tension,
    "ending": song_ending,
}


# ---------------------------------------------------------------- レンダリング

def render(name, song):
    os.makedirs(AUDIO, exist_ok=True)
    mid = os.path.join(AUDIO, f"{name}.mid")
    wav = os.path.join(AUDIO, f"{name}.render.wav")
    loop_wav = os.path.join(AUDIO, f"{name}.loop.wav")
    ogg = os.path.join(AUDIO, f"{name}.ogg")
    song.write(mid)
    subprocess.run(["fluidsynth", "-ni", SF2, mid, "-F", wav, "-r", "44100"],
                   check=True, capture_output=True)
    # ラップアラウンド: 小節ちょうどで切り、残響テールを冒頭に重ねる
    with wave.open(wav) as w:
        nch, sw, rate, n = (w.getnchannels(), w.getsampwidth(),
                            w.getframerate(), w.getnframes())
        raw = w.readframes(n)
    assert sw == 2
    total = n  # getnframes() はフレーム数（1フレーム=nchサンプル）
    loop_len = int(round(song.seconds * rate))
    samples = list(struct.unpack(f"<{total * nch}h", raw))
    out = samples[:loop_len * nch] + [0] * max(0, (loop_len - total) * nch)
    tail = samples[loop_len * nch:]
    for i, v in enumerate(tail[:loop_len * nch]):
        out[i] = max(-32768, min(32767, out[i] + v))
    # 音量そろえ: mean約-21dB、ピーク-3dB上限
    rms = math.sqrt(sum(v * v for v in out) / len(out)) / 32768
    mean_db = 20 * math.log10(rms) if rms else -99
    peak = max(abs(v) for v in out) / 32768
    gain_db = min(-21.0 - mean_db, -3.0 - 20 * math.log10(peak))
    gain = 10 ** (gain_db / 20)
    out = [max(-32768, min(32767, int(v * gain))) for v in out]
    with wave.open(loop_wav, "wb") as w:
        w.setnchannels(nch)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack(f"<{len(out)}h", *out))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", loop_wav,
                    "-c:a", "libvorbis", "-q:a", "5", ogg], check=True)
    os.remove(wav)
    os.remove(loop_wav)
    print(f"{name}: {song.bpm}BPM {song.bars}bars {song.seconds:.1f}s "
          f"gain {gain_db:+.1f}dB -> {ogg} ({os.path.getsize(ogg)} bytes)")


if __name__ == "__main__":
    for name, fn in SONGS.items():
        render(name, fn())
