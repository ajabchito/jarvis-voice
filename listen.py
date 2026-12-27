"""Always-on listening: say "Jarvis" followed by a request.

Audio is processed locally. A sentence is only acted on when the wake word
appears at its start, so background conversation is ignored.
"""
import collections
import difflib
import os
import queue
import time

import numpy as np
import requests
import sounddevice as sd

from assistant import ask, speak, transcribe
from config import EXIT_WORDS, SAMPLE_RATE, SAY
from tasks import normalize

BLOCK = 480                 # 30 ms of audio at 16 kHz
NOISE_FACTOR = 3.0          # how much louder than the background your voice must be
MIN_THRESHOLD = 0.008       # raise it if background noise triggers the assistant
SILENCE_BLOCKS = 25         # ~0.75 s of silence ends a sentence
MAX_BLOCKS = 500            # ~15 s maximum per sentence
FOLLOW_UP_SECONDS = 0       # seconds to keep listening without the wake word (0 = off)
WAKE_SIMILARITY = 0.7       # how close a heard word must be to "jarvis"
ECHO_SIMILARITY = 0.75      # how close a sentence must be to our last reply
DEBUG = os.environ.get("JARVIS_DEBUG", "1") != "0"   # print everything heard


def flush(audio_q):
    """Discard any audio waiting in the queue."""
    while True:
        try:
            audio_q.get_nowait()
        except queue.Empty:
            return


def calibrate(audio_q, seconds=1.0):
    """Measure the background noise level."""
    flush(audio_q)
    levels = []
    end = time.time() + seconds
    while time.time() < end:
        try:
            block = audio_q.get(timeout=0.2)
        except queue.Empty:
            continue
        levels.append(float(np.sqrt(np.mean(block ** 2))))
    return float(np.median(levels)) if levels else 0.003


def capture(audio_q, threshold, max_wait=None):
    """Wait for one sentence. Returns its audio, or None if nobody spoke in time."""
    pre_roll = collections.deque(maxlen=8)      # ~0.25 s before you start talking
    utterance, speaking, silent = [], False, 0
    started = time.time()
    while True:
        try:
            block = audio_q.get(timeout=0.2)
        except queue.Empty:
            if not speaking and max_wait and time.time() - started > max_wait:
                return None
            continue
        loud = np.sqrt(np.mean(block ** 2)) > threshold
        if not speaking:
            pre_roll.append(block)
            if loud:
                speaking, utterance, silent = True, list(pre_roll), 0
            elif max_wait and time.time() - started > max_wait:
                return None
        else:
            utterance.append(block)
            silent = 0 if loud else silent + 1
            if silent > SILENCE_BLOCKS or len(utterance) > MAX_BLOCKS:
                break
    audio = np.concatenate(utterance)
    return audio if len(audio) > SAMPLE_RATE * 0.4 else None


def find_wake_word(text):
    """Return (heard_wake_word, rest_of_sentence). The word must be near the start."""
    words = text.split()
    for i, word in enumerate(words[:3]):
        clean = normalize(word)
        if len(clean) >= 4 and difflib.SequenceMatcher(
                None, clean, "jarvis").ratio() >= WAKE_SIMILARITY:
            rest = " ".join(words[:i] + words[i + 1:])
            return True, rest.strip(" ,.;:!?¡¿")
    return False, ""


def is_echo(text, last_reply):
    """True if `text` sounds like the assistant's own last reply."""
    a, b = normalize(text), normalize(last_reply)
    return bool(a and b) and difflib.SequenceMatcher(
        None, a, b).ratio() >= ECHO_SIMILARITY


def main():
    audio_q = queue.Queue()
    last_reply = {"text": ""}

    def on_audio(indata, frames, time_info, status):
        audio_q.put(indata[:, 0].copy())

    def say(text):
        last_reply["text"] = text
        speak(text)
        time.sleep(1.0)
        flush(audio_q)          # drop what the microphone heard of our own voice

    def handle(command):
        """Answer one request. Returns False when the assistant should stop."""
        print(f"You: {command}")
        if normalize(command) in EXIT_WORDS:
            say(SAY["bye"])
            return False
        try:
            reply = ask(command)
        except requests.exceptions.RequestException as error:
            print(f"Could not reach Ollama: {error}")
            reply = SAY["model_error"]
        print(f"Jarvis: {reply}")
        say(reply)
        return True

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                        blocksize=BLOCK, callback=on_audio):
        print("Calibrating background noise (1 second, stay quiet)...")
        ambient = calibrate(audio_q)
        threshold = max(ambient * NOISE_FACTOR, MIN_THRESHOLD)
        print(f"Background noise: {ambient:.4f} | threshold: {threshold:.4f}")
        print("Ready. Say 'Jarvis' to wake me up. Ctrl+C to quit.")

        while True:
            audio = capture(audio_q, threshold)
            if audio is None:
                continue
            text = transcribe(audio)
            if DEBUG and text:
                print(f"  (heard: {text})")
            woke, command = find_wake_word(text)
            if not woke:
                continue

            if not command:
                say(SAY["yes"])
                audio = capture(audio_q, threshold, max_wait=8)
                if audio is None:
                    print("No request heard, waiting again.")
                    continue
                command = transcribe(audio)
                if not command or is_echo(command, last_reply["text"]):
                    continue

            if not handle(command):
                return
            while FOLLOW_UP_SECONDS:
                audio = capture(audio_q, threshold, max_wait=FOLLOW_UP_SECONDS)
                if audio is None:
                    break
                command = transcribe(audio)
                if not command or is_echo(command, last_reply["text"]):
                    break
                if not handle(command):
                    return
            print("Waiting for 'Jarvis'...")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nGoodbye.")
