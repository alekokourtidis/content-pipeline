#!/usr/bin/env python3
"""Beat grid for a music bed (Aleko 17 Nov: sync every cut to the beat on list/b-roll reels).
  python3 tools/beats.py music/X.mp3 [start]   -> tempo, beat times, spacing evenness
beat_cuts(path, start, n, min_gap) -> n+1 cut times (seconds into the reel) on beats, each >= min_gap apart."""
import sys, numpy as np, librosa

def beat_times(path, start=0.0, dur=90):
    y, sr = librosa.load(path, sr=22050, offset=start, duration=dur)
    tempo, fr = librosa.beat.beat_track(y=y, sr=sr, units="frames")
    t = librosa.frames_to_time(fr, sr=sr)
    return float(np.atleast_1d(tempo)[0]), t

def beat_cuts(path, start, n, min_gap, first):
    """first = hook length target; returns cut list [hook_end, item1_end, ...] snapped to beats."""
    _, t = beat_times(path, start)
    cuts, cur = [], first
    for _ in range(n + 1):
        cand = t[t >= cur - 0.12]
        if not len(cand): cand = [cur]
        c = float(cand[0]); cuts.append(c); cur = c + min_gap
    return cuts

if __name__ == "__main__":
    tempo, t = beat_times(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0)
    d = np.diff(t)
    print(f"tempo {tempo:.1f} bpm, {len(t)} beats, spacing {d.mean():.3f}s +/- {d.std():.3f}")
    print(" ".join(f"{x:.2f}" for x in t[:40]))


def bass_hits(path, start=0.0, dur=90, cutoff=150):
    """Strong low-end hits (kick/bass), Aleko 17 Nov: 'sync on the bass'. Returns (times, strengths 0-1)."""
    y, sr = librosa.load(path, sr=22050, offset=start, duration=dur)
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=256))
    low = S[librosa.fft_frequencies(sr=sr, n_fft=2048) < cutoff].sum(0)
    env = np.maximum(0, np.diff(low, prepend=low[0])); env = env / (env.max() or 1)
    pk = librosa.util.peak_pick(env, pre_max=8, post_max=8, pre_avg=20, post_avg=20, delta=0.15, wait=20)
    return librosa.frames_to_time(pk, sr=sr, hop_length=256), env[pk]


def bass_grid(path, start=0.0):
    """The STRONG bass hits only (above the 55th percentile), i.e. the downbeats you feel."""
    t, s = bass_hits(path, start)
    if not len(t): return t
    return t[s >= np.percentile(s, 55)]


def snap_cuts(path, start, targets, min_gap=0.8):
    """Move each cut time to the nearest strong bass hit, keeping cuts >= min_gap apart."""
    g = bass_grid(path, start); out, prev = [], 0.0
    for x in targets:
        c = g[g >= prev + min_gap]
        v = float(c[abs(c - x).argmin()]) if len(c) else x
        out.append(v); prev = v
    return out


def find_drop(path, start=0.0, dur=60):
    """Beat drop = first moment the low end jumps (bass/kick comes in). Returns seconds into the file or None."""
    try:  # Aleko 25 Nov: drops he heard himself (music/drops.json, seconds into the song file) beat the detector
        import json as _j, os as _o
        _d = _j.load(open(_o.path.join(_o.path.dirname(_o.path.abspath(__file__)), "..", "music", "drops.json")))
        _k = _o.path.basename(str(path)).rsplit(".", 1)[0]
        if _k in _d and float(_d[_k]) >= start: return round(float(_d[_k]), 2)
    except Exception: pass
    y, sr = librosa.load(path, sr=22050, offset=start, duration=dur)
    S = np.abs(librosa.stft(y, n_fft=2048, hop_length=512))
    low = S[librosa.fft_frequencies(sr=sr, n_fft=2048) < 150].sum(0)
    t = librosa.frames_to_time(np.arange(len(low)), sr=sr, hop_length=512)
    fps = len(t) / (t[-1] or 1)
    w = int(1.5 * fps)
    best, bt = 0, None
    for i in range(w, len(low) - w):
        before, after = low[i - w:i].mean() + 1e-6, low[i:i + w].mean()
        r = after / before
        if after > np.percentile(low, 60) and r > 2.5 and t[i] > 1.0:   # FIRST real drop, not the biggest
            best, bt = r, t[i]; break
        if r > best and after > np.percentile(low, 60): best, bt = r, t[i]
    if best < 1.8: return None
    g = bass_grid(path, start)
    if len(g):  # snap to the actual bass hit
        bt = float(g[abs(g - bt).argmin()])
    return round(start + bt, 2)


def kick_grid(path, start=0.0, dur=90):
    """Aleko 20 Nov: cuts must land on the KICK drum (the ear follows the kick; syncopated bass lines and beat_track's grid can
    both sit off it). Returns (tempo, times of the actual kick hits = strong 30-120 Hz onsets, median offset vs beat_track)."""
    from scipy.signal import butter, sosfilt
    y, sr = librosa.load(path, sr=22050, offset=start, duration=dur)
    tempo, fr = librosa.beat.beat_track(y=y, sr=sr, units="frames")
    tempo = float(np.atleast_1d(tempo)[0]); bt = librosa.frames_to_time(fr, sr=sr)
    low = sosfilt(butter(4, [30, 120], btype="bandpass", fs=sr, output="sos"), y)
    env = librosa.onset.onset_strength(y=low, sr=sr)
    on = librosa.onset.onset_detect(onset_envelope=env, sr=sr, units="frames")
    if not len(on): return tempo, bt, 0.0
    strength = env[on]; on_t = librosa.frames_to_time(on, sr=sr)
    kicks = on_t[strength >= np.percentile(strength, 40)]
    off = float(np.median([kicks[np.argmin(abs(kicks - b))] - b for b in bt])) if len(bt) else 0.0
    return tempo, kicks, off


def strong_grid(path, start, hook, dropped, step=2):
    """Same kick-locked grid mix_reel builds (20 Nov): tempo+phase search on real kick hits, cuts every `step` beats after the
    drop, each snapped onto the actual kick within 40 ms. Returns (grid_times, hook_cut, tempo) or (None, hook, None)."""
    tempo, kg, _ = kick_grid(path, start)
    if len(kg) <= 4 or not tempo: return None, hook, None
    per0 = 60.0 / tempo; best = (-1, per0, 0.0)
    for pc in np.linspace(per0 * 0.94, per0 * 1.06, 241):
        for phc in np.linspace(0, pc, 40, endpoint=False):
            sc = (np.abs(((kg - phc + pc / 2) % pc) - pc / 2) < 0.035).sum()
            if sc > best[0]: best = (sc, pc, phc)
    per, ph0 = best[1], best[2]
    ref = hook if dropped else float(kg[0]); anchor = ph0 + round((ref - ph0) / per) * per
    grid = []
    for k in range(-int(anchor / per) - 1, 400):
        t = anchor + k * per
        if t <= 0: continue
        if t > anchor + 0.01 and k % step: continue
        near = kg[np.argmin(np.abs(kg - t))]
        grid.append(float(near) if abs(near - t) < 0.04 else t)
    hook_cut = anchor if (dropped and abs(anchor - hook) < 0.25) else hook
    return np.array(sorted(set(grid))), hook_cut, 60.0 / per
