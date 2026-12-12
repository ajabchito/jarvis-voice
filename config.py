"""Settings and language profiles.

Override anything with environment variables:
  JARVIS_LANG         "en" (default) or "es": the language you speak and hear
  JARVIS_MODEL        Ollama model name (default: qwen3.5:2b)
  JARVIS_TZ           IANA time zone, e.g. "America/Guatemala" (default: system time)
  JARVIS_WHISPER      faster-whisper model size: tiny, base or small (default: base)
  JARVIS_OLLAMA_URL   chat endpoint of your Ollama server
"""
import os
from datetime import datetime
from zoneinfo import ZoneInfo

OLLAMA_URL = os.environ.get("JARVIS_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
MODEL = os.environ.get("JARVIS_MODEL", "qwen3.5:2b")
WHISPER_SIZE = os.environ.get("JARVIS_WHISPER", "base")
SAMPLE_RATE = 16000
LANG = os.environ.get("JARVIS_LANG", "en").lower()

# Phrases that end the session (both languages are always accepted)
EXIT_WORDS = {"exit", "quit", "goodbye", "bye", "shut down",
              "salir", "adios", "apagate", "apagar", "hasta luego"}

PROFILES = {
    "en": {
        "stt_language": "en",
        "tts_voice": "en-US-AriaNeural",
        "espeak_voice": "en-us",
        "time_format": "%I:%M %p",
        "system_prompt": (
            "You are a voice assistant. Always answer in English, in 1 to 3 short "
            "sentences, with no markdown, lists or emojis. Do not ask questions "
            "or offer more help at the end."
        ),
        # Regexes matched against the normalized sentence
        "time_patterns": [
            r"\bwhat time is it\b",
            r"\bwhat s the time\b(?! complexity| zone| limit)",
            r"\btell me the time\b",
            r"\bcurrent time\b(?! zone)",
        ],
        "units": {"second": ("second", "seconds"),
                  "minute": ("minute", "minutes"),
                  "hour": ("hour", "hours")},
        "say": {
            "bye": "Goodbye.",
            "yes": "Yes?",
            "model_error": "I couldn't reach the model.",
            "time": "It's {time}.",
            "opening": "Opening {app}.",
            "unknown_app": "I don't have that app on my list.",
            "timer_set": "Okay, I'll let you know in {amount} {unit}.",
            "timer_bad": "I didn't catch the time. Try: set a timer for five minutes.",
            "timer_range": "That time is not valid.",
            "timer_done": "Time's up.",
            "reminder": "Reminder: {text}",
            "note_empty": "What should I write down?",
            "note_saved": "Noted.",
            "notes_none": "You don't have any notes yet.",
            "notes_read": "Your latest notes: {notes}.",
            "calc": "The result is {result}.",
            "calc_zero": "You can't divide by zero.",
            "search": "Searching for {query}.",
            "search_empty": "What should I search for?",
        },
    },
    "es": {
        "stt_language": "es",
        "tts_voice": "es-CO-SalomeNeural",
        "espeak_voice": "es-419",
        "time_format": "%H:%M",
        "system_prompt": (
            "Eres un asistente por voz. Responde siempre en español, en 1 a 3 "
            "frases cortas, sin markdown, listas ni emojis. No hagas preguntas "
            "ni ofrezcas más ayuda al final."
        ),
        "time_patterns": [r"\bque a?hora\b", r"\bla hora\b", r"\bhora actual\b"],
        "units": {"second": ("segundo", "segundos"),
                  "minute": ("minuto", "minutos"),
                  "hour": ("hora", "horas")},
        "say": {
            "bye": "Hasta luego.",
            "yes": "Dime.",
            "model_error": "No pude conectar con el modelo.",
            "time": "Son las {time}.",
            "opening": "Abriendo {app}.",
            "unknown_app": "No tengo esa aplicación en mi lista.",
            "timer_set": "Listo, te aviso en {amount} {unit}.",
            "timer_bad": "No entendí el tiempo. Dime, por ejemplo: temporizador de cinco minutos.",
            "timer_range": "Ese tiempo no es válido.",
            "timer_done": "Se acabó el tiempo.",
            "reminder": "Recordatorio: {text}",
            "note_empty": "¿Qué quieres que anote?",
            "note_saved": "Anotado.",
            "notes_none": "Aún no tienes notas.",
            "notes_read": "Tus últimas notas: {notes}.",
            "calc": "El resultado es {result}.",
            "calc_zero": "No se puede dividir entre cero.",
            "search": "Buscando {query}.",
            "search_empty": "¿Qué quieres que busque?",
        },
    },
}

PROFILE = PROFILES.get(LANG, PROFILES["en"])
SAY = PROFILE["say"]


def now():
    """Current time in JARVIS_TZ, or in the system time zone if it is not set."""
    tz = os.environ.get("JARVIS_TZ")
    return datetime.now(ZoneInfo(tz)) if tz else datetime.now().astimezone()
