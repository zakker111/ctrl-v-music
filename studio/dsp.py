"""CTRL-V Studio - small headless DSP toolkit for making techno.

Everything is plain NumPy/SciPy. No GUI and no audio device is needed.
Sample rate is fixed at 44100 Hz. Signals are mono (n,) or stereo (n, 2).
"""
from __future__ import annotations

import numpy as np
from scipy import signal

SR = 44100


# ---------------------------------------------------------------- basics

def midi_to_hz(m):
    """MIDI note number -> frequency in Hz (A4 = 69 = 440 Hz)."""
    return 440.0 * 2.0 ** ((np.asarray(m, dtype=float) - 69.0) / 12.0)


def db(gain_db):
    """Decibels -> linear gain."""
    return 10.0 ** (gain_db / 20.0)


def to_stereo(x, pan=0.0):
    """Mono (n,) -> stereo (n, 2) with constant-power pan. pan is in [-1, 1]."""
    x = np.asarray(x, dtype=float)
    if x.ndim == 2:
        return x
    angle = (float(np.clip(pan, -1.0, 1.0)) + 1.0) * np.pi / 4.0
    return np.stack([x * np.cos(angle), x * np.sin(angle)], axis=1)


def normalize(x, peak=1.0):
    """Scale a signal so its largest absolute sample equals `peak`."""
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    if m < 1e-12:
        return x
    return x * (peak / m)


def noise(n, seed=0):
    """Deterministic white noise (n samples)."""
    return np.random.default_rng(seed).standard_normal(int(n))


# ---------------------------------------------------------------- oscillators

def polyblep(t, dt):
    """Polynomial band-limited step residual (reduces aliasing)."""
    t = np.asarray(t, dtype=float)
    y = np.zeros_like(t)
    if dt <= 0.0:
        return y
    m = t < dt
    y[m] = 2.0 * t[m] / dt - (t[m] / dt) ** 2 - 1.0
    m = t > 1.0 - dt
    u = (t[m] - 1.0) / dt
    y[m] = u * u + 2.0 * u + 1.0
    return y


def osc(wave, freq, n, phase=0.0, detune_cents=0.0, sr=SR):
    """Band-limited oscillator: sine, saw, square or triangle.

    phase is a start phase in cycles [0, 1). detune_cents shifts the pitch.
    """
    n = int(n)
    f = float(freq) * 2.0 ** (detune_cents / 1200.0)
    dt = f / sr
    t = (phase + np.arange(n) * dt) % 1.0
    if wave == "sine":
        return np.sin(2.0 * np.pi * t)
    if wave == "saw":
        return 2.0 * t - 1.0 - polyblep(t, dt)
    if wave == "square":
        v = np.where(t < 0.5, 1.0, -1.0)
        return v + polyblep(t, dt) - polyblep((t + 0.5) % 1.0, dt)
    if wave == "triangle":
        return 1.0 - 4.0 * np.abs(t - 0.5)
    raise ValueError(f"unknown wave {wave!r}")


# ---------------------------------------------------------------- envelopes

def fade_edges(x, ms=8.0, sr=SR):
    """Cosine fade-in and fade-out at both ends (removes clicks)."""
    x = np.array(x, dtype=float, copy=True)
    n = len(x)
    k = min(int(sr * ms / 1000.0), n // 2)
    if k <= 1:
        return x
    ramp = 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, k))
    shape = ramp if x.ndim == 1 else ramp[:, None]
    x[:k] *= shape
    x[n - k:] *= shape[::-1]
    return x


def pluck_env(n, attack=0.002, decay=0.2, sr=SR):
    """Fast attack + exponential decay envelope."""
    n = int(n)
    t = np.arange(n) / sr
    e = np.exp(-t / max(decay, 1e-4))
    a = int(attack * sr)
    if a > 1:
        a = min(a, n)
        e[:a] *= np.sin(np.linspace(0.0, np.pi / 2.0, a)) ** 2
    return e


def adsr(n, a=0.005, d=0.08, s=0.7, r=0.06, sr=SR):
    """ADSR envelope of n samples total. The release takes the last r seconds."""
    n = int(n)
    a_n = max(1, int(round(a * sr)))
    d_n = max(1, int(round(d * sr)))
    r_n = min(max(1, int(round(r * sr))), n)
    body = n - r_n
    if body <= 0:
        return np.linspace(0.0, 1.0, n)
    env = np.empty(body)
    a_n = min(a_n, body)
    env[:a_n] = np.linspace(0.0, 1.0, a_n, endpoint=False)
    if a_n < body:
        d_n = min(d_n, body - a_n)
        env[a_n:a_n + d_n] = s + (1.0 - s) * np.exp(-np.linspace(0.0, 4.0, d_n))
        if a_n + d_n < body:
            env[a_n + d_n:] = s
    tail = env[-1] * np.linspace(1.0, 0.0, r_n) ** 2
    return np.concatenate([env, tail])


# ---------------------------------------------------------------- filters

def lp(x, cutoff, order=2, sr=SR):
    """Static low-pass filter (Butterworth)."""
    cutoff = float(np.clip(cutoff, 10.0, sr * 0.49))
    sos = signal.butter(order, cutoff / (sr / 2.0), btype="low", output="sos")
    return signal.sosfilt(sos, x, axis=0)


def hp(x, cutoff, order=2, sr=SR):
    """Static high-pass filter (Butterworth)."""
    cutoff = float(np.clip(cutoff, 10.0, sr * 0.49))
    sos = signal.butter(order, cutoff / (sr / 2.0), btype="high", output="sos")
    return signal.sosfilt(sos, x, axis=0)


def bp(x, low, high, order=2, sr=SR):
    """Static band-pass filter (Butterworth)."""
    low = float(np.clip(low, 10.0, sr * 0.49))
    high = float(np.clip(high, low * 1.01, sr * 0.49))
    sos = signal.butter(order, [low / (sr / 2.0), high / (sr / 2.0)], btype="band", output="sos")
    return signal.sosfilt(sos, x, axis=0)


def _sweep_mono(x, f_start, f_end, btype, order, block, sr):
    n = len(x)
    out = np.empty(n)
    zi = None
    for i in range(0, n, block):
        frac = i / max(n - 1, 1)
        fc = f_start * (f_end / f_start) ** frac
        fc = float(np.clip(fc, 20.0, sr * 0.45))
        sos = signal.butter(order, fc / (sr / 2.0), btype=btype, output="sos")
        seg = x[i:i + block]
        if zi is None:
            zi = signal.sosfilt_zi(sos) * seg[0]
        out[i:i + block], zi = signal.sosfilt(sos, seg, zi=zi)
    return out


def lp_sweep(x, f_start, f_end, order=2, block=256, sr=SR):
    """Low-pass sweep from f_start Hz to f_end Hz (state kept between blocks)."""
    x = np.asarray(x, dtype=float)
    if x.ndim == 1:
        return _sweep_mono(x, f_start, f_end, "low", order, block, sr)
    return np.stack(
        [_sweep_mono(x[:, c], f_start, f_end, "low", order, block, sr) for c in range(x.shape[1])],
        axis=1,
    )


# ---------------------------------------------------------------- drums

def kick(duration=0.42, f_start=155.0, f_end=47.0, pitch_decay=0.032,
         amp_decay=0.15, drive=1.9, click=0.3, seed=7, sr=SR):
    """909-style techno kick: pitch-swept sine body, click, soft saturation."""
    n = int(duration * sr)
    t = np.arange(n) / sr
    f = f_end + (f_start - f_end) * np.exp(-t / pitch_decay)
    phase = 2.0 * np.pi * np.cumsum(f) / sr
    body = np.sin(phase) * np.exp(-t / amp_decay)
    atk = int(0.003 * sr)
    body[:atk] *= np.linspace(0.0, 1.0, atk)
    nc = int(0.004 * sr)
    clk = hp(noise(nc, seed), 1800.0, 2, sr) * np.exp(-np.arange(nc) / (0.0009 * sr))
    body[:nc] += click * clk
    body = np.tanh(drive * body) / np.tanh(drive)
    body = hp(body, 28.0, 2, sr)
    return fade_edges(body, 12.0, sr)


def hat(duration=0.07, decay=0.018, cutoff=7500.0, seed=11, sr=SR):
    """Closed hi-hat: high-passed noise with a fast decay."""
    n = int(duration * sr)
    t = np.arange(n) / sr
    x = hp(noise(n, seed), cutoff, 4, sr)
    e = np.exp(-t / decay)
    a = int(0.0008 * sr)
    e[:a] *= np.linspace(0.0, 1.0, a)
    return normalize(x * e)


def open_hat(duration=0.24, decay=0.075, cutoff=6500.0, seed=13, sr=SR):
    """Open hi-hat: longer decay than the closed hat."""
    return hat(duration=duration, decay=decay, cutoff=cutoff, seed=seed, sr=sr)


def clap(duration=0.32, seed=21, tail=0.09, sr=SR):
    """Three-noise-burst clap with a short room tail."""
    n = int(duration * sr)
    x = bp(noise(n, seed), 850.0, 3800.0, 2, sr)
    env = np.zeros(n)
    for off, amp in ((0.0, 0.75), (0.010, 0.8), (0.021, 0.9)):
        i = int(off * sr)
        if i >= n:
            continue
        m = n - i
        env[i:] = np.maximum(env[i:], amp * np.exp(-np.arange(m) / (0.010 * sr)))
    i = int(0.032 * sr)
    m = n - i
    env[i:] = np.maximum(env[i:], np.exp(-np.arange(m) / (tail * sr)))
    out = hp(x * env, 500.0, 2, sr)
    return normalize(fade_edges(out, 4.0, sr))


def tick(freq=1800.0, duration=0.05, decay=0.008, seed=31, sr=SR):
    """Short percussive tick for offbeat movement."""
    n = int(duration * sr)
    t = np.arange(n) / sr
    body = np.sin(2.0 * np.pi * freq * t) * np.exp(-t / decay)
    body += 0.4 * bp(noise(n, seed), 1500.0, 6000.0, 2, sr) * np.exp(-t / (decay * 0.6))
    return normalize(fade_edges(body, 3.0, sr))


# ---------------------------------------------------------------- pitched instruments

def bass_note(midi, dur, cutoff=520.0, drive=1.4, sub=0.6, sr=SR):
    """Rolling techno bass: saw + square + sine sub, low-passed and driven."""
    n = int(dur * sr)
    f = float(midi_to_hz(midi))
    raw = 0.6 * osc("saw", f, n, sr=sr) + 0.25 * osc("square", f, n, sr=sr) + sub * osc("sine", f, n, sr=sr)
    x = lp(raw, cutoff, 2, sr)
    env = pluck_env(n, 0.002, max(dur * 0.55, 0.02), sr)
    x = np.tanh(drive * x * env) / np.tanh(drive)
    return fade_edges(x, 3.0, sr)


def stab(notes, dur=0.22, cutoff=2200.0, detune=9.0, sr=SR):
    """Offbeat chord stab: detuned saws with a falling filter."""
    n = int(dur * sr)
    out = np.zeros(n)
    for i, m in enumerate(notes):
        f = float(midi_to_hz(m))
        for j, c in enumerate((-detune, 0.0, detune)):
            out += osc("saw", f, n, phase=((m * 7 + i * 13 + j * 29) % 100) / 100.0,
                       detune_cents=c, sr=sr)
    out /= (len(notes) * 3)
    env = pluck_env(n, 0.003, 0.09, sr)
    x = lp_sweep(out * env, cutoff * 1.8, max(120.0, cutoff * 0.3), order=2, sr=sr)
    return normalize(fade_edges(x, 4.0, sr))


def arp_note(midi, dur=0.16, cutoff=3200.0, wave="square", sr=SR):
    """Short plucky arp note."""
    n = int(dur * sr)
    f = float(midi_to_hz(midi))
    raw = 0.7 * osc(wave, f, n, sr=sr) + 0.3 * osc("saw", f, n, detune_cents=-8.0, sr=sr)
    env = pluck_env(n, 0.002, 0.07, sr)
    x = lp_sweep(raw * env, cutoff, max(200.0, cutoff * 0.3), order=2, sr=sr)
    return normalize(fade_edges(x, 3.0, sr))


def lead_note(midi, dur, cutoff=2600.0, sr=SR):
    """Lead synth note: saw + square + detuned saw, ADSR shaped."""
    n = int((dur + 0.06) * sr)
    f = float(midi_to_hz(midi))
    raw = (0.55 * osc("saw", f, n, sr=sr)
           + 0.30 * osc("square", f, n, detune_cents=-6.0, sr=sr)
           + 0.25 * osc("saw", f, n, detune_cents=11.0, sr=sr))
    env = adsr(n, a=0.012, d=0.09, s=0.7, r=0.06, sr=sr)
    x = lp(raw * env, cutoff, 2, sr)
    return normalize(fade_edges(x, 4.0, sr))


def pad_chord(notes, dur, cutoff=1100.0, attack=0.45, release=0.9, sr=SR):
    """Wide detuned-saw pad chord with a slow attack and long release."""
    n = int((dur + release) * sr)
    out = np.zeros(n)
    for i, m in enumerate(notes):
        f = float(midi_to_hz(m))
        for j, c in enumerate((-11.0, -4.0, 0.0, 5.0, 12.0)):
            out += osc("saw", f, n, phase=((m * 7 + i * 13 + j * 29) % 100) / 100.0,
                       detune_cents=c, sr=sr)
    out /= (len(notes) * 5)
    a = min(int(attack * sr), n)
    r = min(int(release * sr), n)
    env = np.ones(n)
    env[:a] = np.sin(np.linspace(0.0, np.pi / 2.0, a)) ** 2
    env[n - r:] *= np.cos(np.linspace(0.0, np.pi / 2.0, r)) ** 2
    x = lp(out, cutoff, 2, sr) * env
    return normalize(fade_edges(x, 6.0, sr))


# ---------------------------------------------------------------- fx

def riser(dur, f_start=250.0, f_end=9000.0, seed=41, sr=SR):
    """Noise riser: brightening sweep with a rising level."""
    n = int(dur * sr)
    x = hp(noise(n, seed), 200.0, 2, sr)
    y = lp_sweep(x, f_start, f_end, order=2, sr=sr)
    env = np.linspace(0.0, 1.0, n) ** 2.2
    return normalize(fade_edges(y * env, 10.0, sr))


def impact(dur=1.6, seed=51, sr=SR):
    """Drop impact: low thump plus a short bright noise crash."""
    n = int(dur * sr)
    t = np.arange(n) / sr
    f = 35.0 + 85.0 * np.exp(-t / 0.06)
    thump = np.sin(2.0 * np.pi * np.cumsum(f) / sr) * np.exp(-t / 0.4)
    crash = lp(noise(n, seed), 5200.0, 2, sr) * np.exp(-t / 0.28)
    return normalize(fade_edges(thump + 0.5 * crash, 5.0, sr))


def sidechain_curve(n, hit_samples, depth=0.75, attack=0.004, hold=0.02, release=0.13, sr=SR):
    """Gain curve that ducks the signal after every kick hit."""
    curve = np.ones(n)
    a = max(1, int(attack * sr))
    h = max(1, int(hold * sr))
    r = int(release * 5.0 * sr)
    length = a + h + r
    shape = np.empty(length)
    shape[:a] = np.linspace(0.0, 1.0, a, endpoint=False)
    shape[a:a + h] = 1.0
    shape[a + h:] = np.exp(-np.arange(length - a - h) / (release * sr))
    duck = 1.0 - depth * shape
    for h0 in hit_samples:
        s = max(0, int(h0))
        e = min(n, s + length)
        if e > s:
            curve[s:e] = np.minimum(curve[s:e], duck[:e - s])
    return curve


def with_delay(stereo, delay_s, feedback=0.4, mix=0.25, taps=6, damp=6000.0, sr=SR):
    """Ping-pong delay. Returns dry + wet (stereo)."""
    stereo = np.asarray(stereo, dtype=float)
    if stereo.ndim == 1:
        stereo = to_stereo(stereo)
    n = len(stereo)
    d = int(round(delay_s * sr))
    wet = np.zeros_like(stereo)
    cur = (stereo[:, 0] + stereo[:, 1]) * 0.5
    g = 1.0
    for k in range(1, taps + 1):
        shift = d * k
        if shift >= n:
            break
        if k > 1:
            cur = lp(cur, damp, 1, sr)
            g *= feedback
        wet[shift:, (k - 1) % 2] += g * cur[: n - shift]
    return stereo + mix * wet


def make_ir(duration=2.4, decay=0.55, predelay=0.02, damp=6000.0, seed=71, sr=SR):
    """Stereo reverb impulse response: decaying, low-passed noise. Unit energy."""
    n = int(duration * sr)
    t = np.arange(n) / sr
    rng = np.random.default_rng(seed)
    env = np.exp(-t / decay)
    ir = np.stack([rng.standard_normal(n) * env, rng.standard_normal(n) * env], axis=1)
    ir = lp(ir, damp, 1, sr)
    pre = int(predelay * sr)
    if pre > 0:
        ir = np.vstack([np.zeros((pre, 2)), ir])
    ir /= np.sqrt(np.sum(ir ** 2, axis=0, keepdims=True)) + 1e-12
    return ir


def with_reverb(stereo, ir, mix=0.3, sr=SR):
    """Convolution reverb. Returns dry + mix * wet (stereo)."""
    stereo = np.asarray(stereo, dtype=float)
    if stereo.ndim == 1:
        stereo = to_stereo(stereo)
    n = len(stereo)
    wet = np.zeros_like(stereo)
    for c in range(2):
        wet[:, c] = signal.fftconvolve(stereo[:, c], ir[:, c])[:n]
    return stereo + mix * wet


def soft_limit(x, ceiling=0.95, knee=0.75):
    """Soft limiter: linear below `knee`, tanh curve up to `ceiling`."""
    x = np.asarray(x, dtype=float)
    y = x.copy()
    a = np.abs(y)
    over = a > knee
    if np.any(over):
        span = ceiling - knee
        y[over] = np.sign(y[over]) * (knee + span * np.tanh((a[over] - knee) / span))
    return y

def limiter(x, ceiling=0.75, lookahead_ms=4.0, release_ms=90.0, sr=SR):
    """Stereo-linked look-ahead peak limiter. It only turns the gain down, so the
    waveform shape and the punch stay intact (no flat-topping like a clipper)."""
    x = np.asarray(x, dtype=np.float64)
    mono = x.ndim == 1
    if mono:
        x = x[:, None]
    pk = np.max(np.abs(x), axis=1)
    tgt = np.minimum(1.0, ceiling / np.maximum(pk, 1e-12))
    L = max(1, int(lookahead_ms * 1e-3 * sr))
    pad = np.concatenate([tgt, np.ones(L)])
    gmin = np.lib.stride_tricks.sliding_window_view(pad, L + 1).min(axis=1)
    # causal moving average over the look-ahead window (soft attack)
    cs = np.cumsum(np.concatenate([[0.0], gmin]))
    idx = np.arange(len(gmin))
    lo = np.maximum(0, idx - L + 1)
    gs = (cs[idx + 1] - cs[lo]) / (idx - lo + 1)
    # release smoothing: the gain recovers slowly after a peak
    rel = float(np.exp(-1.0 / (release_ms * 1e-3 * sr)))
    g = np.empty(len(gs))
    prev = 1.0
    for i in range(len(gs)):
        v = gs[i]
        prev = v if v < prev else v + (prev - v) * rel
        g[i] = prev
    out = x * g[:, None]
    pk2 = float(np.max(np.abs(out)))
    if pk2 > ceiling:
        out *= ceiling / pk2
    return out[:, 0] if mono else out
