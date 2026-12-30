import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DATA = ROOT / "data"
PROMPTS = ROOT / "prompts"

TEXT_MODEL = os.getenv("TEXT_MODEL", "gemini-3.8-flash")
# Free-tier limits are per model per day (20 requests on 2026-12-22), so when one is used up the next one is tried.
TEXT_FALLBACKS = ["gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash", "gemini-3-flash-preview", "gemini-flash-lite-latest"]
TTS_MODEL = os.getenv("TTS_MODEL", "gemini-3.8-flash-tts")
TTS_FALLBACKS = ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.1-flash-tts-preview"]

SIGN_OFF_ML = "ഇതൊക്കെ ചുമ്മാ പൊട്ടും പൊടിയും ആണ് കേട്ടോ... <short pause> പക്ഷേ പെറുക്കി വെച്ചാൽ കാര്യമുണ്ട്. നാളെയും പെറുക്കാൻ follow ചെയ്യാം."
SIGN_OFF_EN = "It's all just bits and crumbs, really... but gather them up and they add up. Follow to pick up more tomorrow too."

# Voices and style notes from the channel bible.
VOICES = {
    "Unni": ("Charon", "A Malayali man in his late twenties from a small Kerala town, speaking everyday spoken Malayalam with natural English words mixed in. Calm, dry and deadpan, like a friend telling you something absurd that happened at home. Unhurried pace, low energy, never shouting. Let a short pause sit before every punchline and deliver the punchline flatter, not louder. Slight tiredness and warmth underneath. In the final lines, soften and slow down, almost thinking aloud."),
    "Ammamma": ("Vindemiatrix", "Elderly Kerala woman, slow, affectionate, a little teasing."),
    "Achan": ("Algenib", "Retired Kerala man, confident, certain of every forward he shares."),
    "Amma": ("Kore", "Kerala mother, practical, quick, mildly exasperated."),
    "Appu": ("Puck", "Overexcited young Malayali man, startup jargon, fast."),
    "Sasi": ("Orus", "Middle-aged Kerala tea shop owner and party worker, loud and sure of himself."),
    "Reshma": ("Achernar", "Warm and tired young Malayali woman on a video call from far away."),
}

# 7 PM IST posting; Kerala time is used for dates.
TZ = "Asia/Kolkata"

# Two reels a day (Vishnu, 2026-12-30). A reel's tag is its date, plus "-acted" for the acted-story add-on.
POST_AT = {"daily": (7, 30), "acted": (19, 0)}   # Kerala time

def slot_of(tag):
    return "acted" if tag.endswith("-acted") else "daily"

def clock(slot):
    h, m = POST_AT[slot]
    return f"{(h - 1) % 12 + 1}:{m:02d} {'AM' if h < 12 else 'PM'}"

# Handle shown on every reel (top right). Set to "" to turn off.
WATERMARK = os.getenv("WATERMARK", "@pottum.podiyum")
