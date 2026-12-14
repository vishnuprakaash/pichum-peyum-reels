"""Audio first: one Gemini TTS call per scene, in the speaker's fixed voice."""
import base64, io
import numpy as np, soundfile as sf
from google.genai import types
from .config import VOICES, TTS_MODEL, TTS_FALLBACKS
from .gemini import client, retry

SR = 24000

def _decode(data):
    if isinstance(data, str):
        data = base64.b64decode(data)
    if data[:4] == b"RIFF":
        a, sr = sf.read(io.BytesIO(data), dtype="float32")
    else:
        a, sr = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0, SR
    if a.ndim > 1:
        a = a.mean(axis=1)
    if sr != SR:
        idx = np.linspace(0, len(a) - 1, int(len(a) * SR / sr))
        a = np.interp(idx, np.arange(len(a)), a).astype(np.float32)
    return a

def _via_interactions(c, model, text, voice, style):
    it = c.interactions.create(
        model=model,
        input=[{"type": "user_input", "content": [{"type": "text", "text": text,
                "annotations": [{"type": "speech_metadata", "style": style}]}]}],
        response_format={"type": "audio"},
        generation_config={"speech_config": [{"voice": voice}]},
    )
    oa = it.output_audio
    return _decode(oa.data if hasattr(oa, "data") else oa["data"])

def _via_generate(c, model, text, voice, style):
    r = c.models.generate_content(
        model=model, contents=f"Read this aloud. Delivery: {style}\n\n{text}",
        config=types.GenerateContentConfig(response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)))))
    return _decode(r.candidates[0].content.parts[0].inline_data.data)

_WORKING = None  # (model, method) that worked last, reused for the rest of the run

def _tts_models():
    """Configured models first, then any TTS model this key can actually see."""
    names = [TTS_MODEL] + [m for m in TTS_FALLBACKS if m != TTS_MODEL]
    try:
        for m in client().models.list():
            n = m.name.split("/")[-1]
            if "tts" in n and n not in names:
                print("  key can see TTS model:", n)
                names.append(n)
    except Exception as e:
        print("could not list models:", str(e)[:120])
    return names

def _not_found(e):
    m = str(e).lower()
    return any(k in m for k in ("404", "not found", "not supported", "not_found", "invalid_argument", "400"))

def trim_silence(a, thresh=0.01, pad=0.08):
    idx = np.where(np.abs(a) > thresh)[0]
    if len(idx) == 0:
        return a
    s = max(0, idx[0] - int(pad * SR)); e = min(len(a), idx[-1] + int(pad * SR))
    return a[s:e]

def speak(text, speaker):
    global _WORKING
    voice, style = VOICES.get(speaker, VOICES["Unni"])
    c = client()
    tries = [_WORKING] if _WORKING else []
    for m in _tts_models():
        for meth in ((_via_interactions, _via_generate) if hasattr(c, "interactions") else (_via_generate,)):
            if (m, meth) != _WORKING:
                tries.append((m, meth))
    last = None
    for m, meth in tries:
        try:
            a = retry(lambda: meth(c, m, text, voice, style), what=f"TTS {m}")
            if _WORKING != (m, meth):
                print(f"Using TTS model {m} via {meth.__name__}")
            _WORKING = (m, meth)
            return trim_silence(a)
        except Exception as e:
            last = e
            print(f"  TTS {m} via {meth.__name__} failed: {str(e)[:300]}")
            if _not_found(e):
                continue
            raise
    raise RuntimeError(f"TTS failed on every model: {last}")

def _with_deadline(fn, seconds):
    """Run fn in a daemon thread and stop waiting after `seconds` (some TTS requests never return)."""
    import threading, queue
    q = queue.Queue()
    threading.Thread(target=lambda: q.put(_try(fn)), daemon=True).start()
    try:
        ok, val = q.get(timeout=seconds)
    except queue.Empty:
        raise TimeoutError(f"no answer in {seconds} s")
    if not ok:
        raise val
    return val

def _try(fn):
    try:
        return True, fn()
    except Exception as e:
        return False, e

def _speak_guarded(text, speaker, pieces, seconds=150, tries=3):
    """Long-form takes: a request that hangs is abandoned and asked again; if the whole take keeps hanging,
    it is read line by line (shorter requests come back fast) and joined with short breaths."""
    import time
    for k in range(tries):
        try:
            return _with_deadline(lambda: speak(text, speaker), seconds)
        except TimeoutError as e:
            print(f"   {speaker} take: {e}, asking again ({k + 1}/{tries})", flush=True)
    if len(pieces) < 2:
        raise RuntimeError(f"TTS kept hanging for: {text[:80]}")
    print(f"   {speaker} take: reading its {len(pieces)} lines one by one", flush=True)
    gap = np.zeros(int(SR * 0.25), dtype=np.float32)
    out = []
    for p in pieces:
        out += [_speak_guarded(p, speaker, [p], seconds, tries), gap]
    return np.concatenate(out[:-1])

def _split_points(a, weights):
    """Split one continuous take into pieces: start from the text-length estimate,
    then snap each cut to the quietest spot within 0.7 s so no word is cut."""
    n = len(a); total = sum(weights) or 1
    hop = int(SR * 0.02)
    env = np.array([np.sqrt(np.mean(a[i:i + hop] ** 2)) for i in range(0, n, hop)]) if n else np.zeros(1)
    cuts, acc = [], 0
    for w in weights[:-1]:
        acc += w
        guess = int(n * acc / total) // hop
        lo, hi = max(1, guess - 35), min(len(env) - 1, guess + 35)
        best = lo + int(np.argmin(env[lo:hi])) if hi > lo else guess
        cuts.append(best * hop)
    return cuts

def narrate(scenes, out_dir, gap_between_speakers=0.35, final_gap_s=0.8, max_take_chars=None, cache_dir=None, parallel=1):
    """Audio first, as continuous takes: consecutive lines by the same speaker are read in ONE call,
    so Unni's narration flows like one person telling a story. Returns (path, [(start, end)] per scene).
    Long-form episodes pass max_take_chars (a take ends at a scene boundary once it is this long) and
    cache_dir (takes already made are reused, so a run stopped by the free-tier daily limit resumes)."""
    import re, hashlib, os
    runs = []  # (speaker, [scene indexes])
    for i, sc in enumerate(scenes):
        if i == len(scenes) - 1:            # the sign-off is its own take, after a beat
            runs.append((sc["speaker"], [i])); continue
        full = max_take_chars and runs and sum(len(scenes[j]["line_ml"]) for j in runs[-1][1]) >= max_take_chars
        if runs and runs[-1][0] == sc["speaker"] and runs[-1][1][-1] == i - 1 and i - 1 != len(scenes) - 1 and not full:
            runs[-1][1].append(i)
        else:
            runs.append((sc["speaker"], [i]))
    parts, timings, t = [], [None] * len(scenes), 0.0
    if cache_dir and parallel > 1:      # long-form: make the missing takes several at a time, then assemble in order
        import time
        from concurrent.futures import ThreadPoolExecutor
        os.makedirs(cache_dir, exist_ok=True)
        jobs = []
        for r, (spk, idxs) in enumerate(runs):
            text = " ".join(scenes[i]["line_ml"].strip() for i in idxs)
            path = f"{cache_dir}/{hashlib.sha1((spk + '|' + text).encode()).hexdigest()[:16]}.wav"
            if not os.path.exists(path):
                jobs.append((r, spk, text, path))
        print(f"{len(runs) - len(jobs)} of {len(runs)} voice takes already made; making {len(jobs)} ({parallel} at a time)", flush=True)
        def make(job):
            r, spk, text, path = job
            t0 = time.time()
            a = _speak_guarded(text, spk, [scenes[i]["line_ml"].strip() for i in runs[r][1]])
            sf.write(path, a, SR)
            print(f"   take {r + 1}/{len(runs)} ({spk}) made in {time.time() - t0:.0f} s", flush=True)
        with ThreadPoolExecutor(parallel) as ex:
            list(ex.map(make, jobs))
    for r, (spk, idxs) in enumerate(runs):
        text = " ".join(scenes[i]["line_ml"].strip() for i in idxs)
        print(f"Voice take {r+1}/{len(runs)} ({spk}, {len(idxs)} line(s))")
        cached = None
        if cache_dir:
            os.makedirs(cache_dir, exist_ok=True)
            cached = f"{cache_dir}/{hashlib.sha1((spk + '|' + text).encode()).hexdigest()[:16]}.wav"
        if cached and os.path.exists(cached):
            a, _ = sf.read(cached, dtype="float32"); print("   (reused from an earlier run)")
        else:
            a = speak(text, spk)
            if cached:
                sf.write(cached, a, SR)
        sf.write(f"{out_dir}/take_{r+1:02d}.wav", a, SR)
        weights = [len(re.sub(r"<[^>]+>", "", scenes[i]["line_ml"])) for i in idxs]
        cuts = [0] + _split_points(a, weights) + [len(a)]
        for k, i in enumerate(idxs):
            timings[i] = (t + cuts[k] / SR, t + cuts[k + 1] / SR)
        parts.append(a); t += len(a) / SR
        if r < len(runs) - 1:
            g = final_gap_s if r == len(runs) - 2 else gap_between_speakers
            parts.append(np.zeros(int(SR * g), dtype=np.float32)); t += g
            last = idxs[-1]; timings[last] = (timings[last][0], t)   # hold the shot through the pause
    tail = np.zeros(int(SR * 0.6), dtype=np.float32)
    audio = np.concatenate(parts + [tail]); t += 0.6
    timings[-1] = (timings[-1][0], t)
    peak = np.max(np.abs(audio)) or 1.0
    audio = audio / peak * 0.89
    path = f"{out_dir}/narration.wav"
    sf.write(path, audio, SR)
    return path, timings
