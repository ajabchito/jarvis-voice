"""Voice assistant core: speech-to-text, a local LLM and text-to-speech.

Run this file directly for push-to-talk mode (press Enter to start and stop).
`listen.py` reuses these functions for the always-on wake-word mode.
"""
import os
import subprocess
import sys
import tempfile

import numpy as np
import requests
import sounddevice as sd
from faster_whisper import WhisperModel

from config import (EXIT_WORDS, MODEL, OLLAMA_URL, PROFILE, SAMPLE_RATE, SAY,
                    WHISPER_SIZE, now)
from tasks import normalize, run_task

NO_SPEECH_MAX = 0.6       # raise to accept more doubtful audio
MIN_CONFIDENCE = -1.2     # lower to accept more doubtful audio
# Phrases Whisper tends to invent when it hears silence or noise
HALLUCINATIONS = ("thanks for watching", "subscribe", "subtitles by", "amara org",
                  "gracias por ver", "suscribete", "subtitulos",
                  "no olvides suscribirte")

_stt = None
history = []


def get_stt():
    """Load the speech-to-text model on first use."""
    global _stt
    if _stt is None:
        print("Loading speech-to-text model...")
        _stt = WhisperModel(WHISPER_SIZE, device="cpu", compute_type="int8")
    return _stt


def transcribe(audio):
    """Convert a float32 audio array to text, dropping low-confidence segments."""
    segments, _ = get_stt().transcribe(
        audio, language=PROFILE["stt_language"], beam_size=1,
        vad_filter=True, condition_on_previous_text=False)
    kept = [s.text for s in segments
            if s.no_speech_prob <= NO_SPEECH_MAX and s.avg_logprob >= MIN_CONFIDENCE]
    text = " ".join(kept).strip()
    if any(h in normalize(text) for h in HALLUCINATIONS):
        return ""
    return text


def ask(text):
    """Answer with a local task when one matches, otherwise with the LLM."""
    reply = run_task(text, speak)
    if reply:
        return reply
    system = {"role": "system",
              "content": f"{PROFILE['system_prompt']} "
                         f"Current date and time: {now().strftime('%Y-%m-%d %H:%M')}."}
    history.append({"role": "user", "content": text})
    try:
        response = requests.post(
            OLLAMA_URL,
            json={"model": MODEL, "messages": [system] + history[-12:],
                  "stream": False, "think": False},
            timeout=300)
        response.raise_for_status()
    except requests.exceptions.RequestException:
        history.pop()
        raise
    answer = response.json()["message"]["content"].strip()
    history.append({"role": "assistant", "content": answer})
    return answer


def speak(text):
    """Speak with edge-tts (needs internet), falling back to offline espeak-ng."""
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "reply.mp3")
            subprocess.run(
                [sys.executable, "-m", "edge_tts", "--voice", PROFILE["tts_voice"],
                 f"--text={text}", f"--write-media={path}"],
                check=True, timeout=30)
            subprocess.run(["mpg123", "-q", "-o", "pulse", path], check=True)
    except (subprocess.SubprocessError, FileNotFoundError):
        try:
            subprocess.run(["espeak-ng", "-v", PROFILE["espeak_voice"],
                            "-s", "160", text])
        except FileNotFoundError:
            print("No speech engine available (install mpg123 or espeak-ng).")


def record():
    """Push-to-talk: Enter to start, Enter to stop."""
    input("\nPress Enter to speak...")
    chunks = []

    def on_audio(indata, frames, time_info, status):
        chunks.append(indata.copy())

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                        callback=on_audio):
        input("🎙️  Listening... press Enter to stop.")
    return np.concatenate(chunks).flatten() if chunks else None


def main():
    print("Push-to-talk mode. Ctrl+C to quit.")
    while True:
        audio = record()
        if audio is None or len(audio) < SAMPLE_RATE // 2:
            print("I didn't hear anything, try again.")
            continue
        text = transcribe(audio)
        if not text:
            print("I couldn't understand that, try again.")
            continue
        print(f"You: {text}")
        if normalize(text) in EXIT_WORDS:
            speak(SAY["bye"])
            break
        try:
            reply = ask(text)
        except requests.exceptions.RequestException as error:
            print(f"Could not reach Ollama: {error}")
            continue
        print(f"Jarvis: {reply}")
        speak(reply)


if __name__ == "__main__":
    main()
