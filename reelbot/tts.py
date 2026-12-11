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

def _once(model, text, voice, style):
    c = client()
    if hasattr(c, "interactions"):
        it = c.interactions.create(
            model=model,
            input=[{"type": "user_input", "content": [{"type": "text", "text": text,
                    "annotations": [{"type": "speech_metadata", "style": style}]}]}],
            response_format={"type": "audio"},
            generation_config={"speech_config": [{"voice": voice}]},
        )
        oa = it.output_audio
        return _decode(oa.data if hasattr(oa, "data") else oa["data"])
    r = c.models.generate_content(
        model=model, contents=f"{style}\n\n{text}",
        config=types.GenerateContentConfig(response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice)))))
    return _decode(r.candidates[0].content.parts[0].inline_data.data)

def trim_silence(a, thresh=0.01, pad=0.08):
    idx = np.where(np.abs(a) > thresh)[0]
    if len(idx) == 0:
        return a
    s = max(0, idx[0] - int(pad * SR)); e = min(len(a), idx[-1] + int(pad * SR))
    return a[s:e]

def speak(text, speaker):
    voice, style = VOICES.get(speaker, VOICES["Unni"])
    models = [TTS_MODEL] + [m for m in TTS_FALLBACKS if m != TTS_MODEL]
    last = None
    for m in models:
        try:
            return trim_silence(retry(lambda: _once(m, text, voice, style), what=f"TTS {m}"))
        except Exception as e:
            last = e
            if any(k in str(e).lower() for k in ("404", "not found", "not supported")):
                print(f"{m} not available, trying next TTS model")
                continue
            raise
    raise RuntimeError(f"TTS failed: {last}")

def narrate(scenes, out_dir, gap_s=0.35, final_gap_s=0.8):
    """Returns (narration_path, [(start, end)] per scene)."""
    parts, timings, t = [], [], 0.0
    for i, sc in enumerate(scenes, 1):
        print(f"Voice {i}/{len(scenes)} ({sc['speaker']})")
        a = speak(sc["line_ml"], sc["speaker"])
        sf.write(f"{out_dir}/scene_{i:02d}.wav", a, SR)
        start = t; parts.append(a); t += len(a) / SR
        if i < len(scenes):
            g = final_gap_s if i == len(scenes) - 1 else gap_s  # longer beat before the sign-off
            parts.append(np.zeros(int(SR * g), dtype=np.float32)); t += g
        timings.append((start, t))
    tail = np.zeros(int(SR * 0.6), dtype=np.float32)  # breathing room at the end
    audio = np.concatenate(parts + [tail]); t += 0.6
    timings[-1] = (timings[-1][0], t)
    peak = np.max(np.abs(audio)) or 1.0
    audio = audio / peak * 0.89
    path = f"{out_dir}/narration.wav"
    sf.write(path, audio, SR)
    return path, timings
