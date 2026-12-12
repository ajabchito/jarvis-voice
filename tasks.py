"""Tasks the assistant runs locally, without asking the language model.

Every task is a fixed, allow-listed action. Nothing here executes arbitrary
commands, so a transcription mistake cannot run something unintended.
Trigger words work in English and Spanish; replies follow JARVIS_LANG.
"""
import ast
import operator
import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata
from urllib.parse import quote_plus

from config import PROFILE, SAY, now

NOTES_FILE = os.path.expanduser("~/jarvis-notes.txt")

# Only these apps can be opened by voice: name -> (spoken aliases, URL or program)
APPS = {
    "Spotify": (["spotify"], "https://open.spotify.com"),
    "WhatsApp": (["whatsapp"], "https://web.whatsapp.com"),
    "YouTube": (["youtube"], "https://www.youtube.com"),
    "Chrome": (["chrome"], "chrome"),
    "Calculator": (["calculator", "calculadora"], "calc"),
    "Notepad": (["notepad", "bloc de notas"], "notepad"),
    "File Explorer": (["file explorer", "explorer", "explorador"], "explorer"),
}
OPEN_VERBS = {"open", "launch", "start", "run", "abre", "abrir", "abri",
              "abra", "abrime", "ejecuta", "inicia", "lanza"}
STRONG_OPEN_VERBS = {"open", "launch", "abre", "abrir", "abri", "abra", "abrime"}
SEARCH_STARTS = {"search", "google", "busca", "buscar", "buscame",
                 "googlea", "googlear"}
TIMER_WORDS = {"timer", "countdown", "remind", "reminder",
               "temporizador", "recuerdame", "avisame"}
CALC_WORDS = {"calculate", "compute", "calcula", "calcular"}

NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5,
    "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "quince": 15,
    "veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
}
UNIT_CANON = {"second": "second", "segundo": "second",
              "minute": "minute", "minuto": "minute",
              "hour": "hour", "hora": "hour"}
UNIT_SECONDS = {"second": 1, "minute": 60, "hour": 3600}
_NUMBER = "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))
_TIME_RE = re.compile(
    rf"\b(\d+|{_NUMBER}) (second|minute|hour|segundo|minuto|hora)s?\b")
_NOTE_RE = re.compile(
    r"^\W*(?:take a note|make a note|write down|note|anota\w*|apunta\w*)"
    r"\b[\s:,]*(?:that\s+|que\s+)?(.*)$",
    re.IGNORECASE,
)

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.USub: operator.neg}
SPOKEN_OPERATORS = (
    ("divided by", "/"), ("multiplied by", "*"),
    ("dividido entre", "/"), ("dividido por", "/"),
    ("multiplicado por", "*"), ("dividido", "/"),
    (" times ", " * "), (" por ", " * "),
    (" over ", " / "), (" entre ", " / "),
    (" plus ", " + "), (" mas ", " + "),
    (" minus ", " - "), (" menos ", " - "),
)


def normalize(text, keep_math=False):
    """Lowercase and strip accents and punctuation so phrases are easy to match."""
    text = text.lower()
    text = re.sub(r"(?<=\d),(?=\d)", ".", text)          # 15,5 -> 15.5
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    if keep_math:
        text = re.sub(r"[^a-z0-9 +\-*/.]", " ", text)
        text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)
    else:
        text = re.sub(r"[^a-z0-9 ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _launch(target):
    """Open a URL or program: via Windows when on WSL, via xdg-open on Linux."""
    is_url = target.startswith("http")
    if shutil.which("cmd.exe"):
        cmd = (["explorer.exe", target] if is_url
               else ["cmd.exe", "/c", "start", "", target])
        cwd = "/mnt/c"
    elif is_url:
        cmd, cwd = ["xdg-open", target], None
    else:
        cmd, cwd = [target], None
    try:
        subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError as error:
        print(f"Could not open {target}: {error}")


def _find_app(t):
    for name, (aliases, target) in APPS.items():
        if any(re.search(rf"\b{re.escape(a)}\b", t) for a in aliases):
            return name, target
    return None


# ---------- Time ----------
def _time_reply():
    stamp = now().strftime(PROFILE["time_format"])
    return SAY["time"].format(time=re.sub(r"^0(?=\d)", "", stamp))


# ---------- Timers and reminders ----------
def _alert(seconds, message, speak):
    time.sleep(seconds)
    print(f"\n⏰ {message}")
    speak(message)


def _timer(raw, t, speak):
    match = _TIME_RE.search(t)
    if not match:
        return SAY["timer_bad"]
    value = match.group(1)
    amount = int(value) if value.isdigit() else NUMBER_WORDS[value]
    unit = UNIT_CANON[match.group(2)]
    seconds = amount * UNIT_SECONDS[unit]
    if not 0 < seconds <= 86400:
        return SAY["timer_range"]
    reminder = re.search(
        r"\b(?:second|minute|hour|segundo|minuto|hora)s?\W+(?:to|that|que)\s+(.+)$",
        raw, re.IGNORECASE)
    message = (SAY["reminder"].format(text=reminder.group(1).strip(" .!?¿¡"))
               if reminder else SAY["timer_done"])
    threading.Thread(target=_alert, args=(seconds, message, speak),
                     daemon=True).start()
    singular, plural = PROFILE["units"][unit]
    return SAY["timer_set"].format(amount=amount,
                                   unit=singular if amount == 1 else plural)


# ---------- Notes ----------
def _save_note(raw):
    match = _NOTE_RE.match(raw.strip())
    note = match.group(1).strip(" .!?¿¡") if match else ""
    if not note:
        return SAY["note_empty"]
    with open(NOTES_FILE, "a", encoding="utf-8") as f:
        f.write(f"{now().strftime('%Y-%m-%d %H:%M')} | {note}\n")
    return SAY["note_saved"]


def _read_notes():
    if not os.path.exists(NOTES_FILE):
        return SAY["notes_none"]
    with open(NOTES_FILE, encoding="utf-8") as f:
        lines = f.read().splitlines()[-5:]
    if not lines:
        return SAY["notes_none"]
    notes = ". ".join(line.split(" | ", 1)[-1] for line in lines)
    return SAY["notes_read"].format(notes=notes)


# ---------- Calculator ----------
def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](_eval(node.operand))
    raise ValueError("unsupported expression")


def _calculate(t):
    expr = t
    for spoken, symbol in SPOKEN_OPERATORS:
        expr = expr.replace(spoken, symbol)
    expr = re.sub(r"(?<=\d) x (?=\d)", " * ", expr)
    match = re.search(r"\d+(?:\.\d+)?(?:\s*[+\-*/]\s*\d+(?:\.\d+)?)+", expr)
    if not match:
        return None
    try:
        value = _eval(ast.parse(match.group(0), mode="eval").body)
    except ZeroDivisionError:
        return SAY["calc_zero"]
    except (ValueError, SyntaxError):
        return None
    result = int(value) if float(value).is_integer() else round(value, 4)
    return SAY["calc"].format(result=result)


# ---------- Web search ----------
def _search(t, words):
    query = re.sub(r"^(?:search|google|busca\w*|googlea\w*)\s+", "", t)
    query = re.sub(
        r"^(?:(?:on|in|en)\s+)?(?:(?:google|youtube|internet)\s+)?"
        r"(?:for\s+|about\s+|sobre\s+|acerca de\s+)?", "", query)
    query = re.sub(r"\s+(?:on|in|en)\s+(?:google|youtube|internet)$", "", query).strip()
    if not query:
        return SAY["search_empty"]
    base = ("https://www.youtube.com/results?search_query="
            if "youtube" in words else "https://www.google.com/search?q=")
    _launch(base + quote_plus(query))
    return SAY["search"].format(query=query)


# ---------- Entry point ----------
def run_task(text, speak):
    """Return the reply if `text` is a known task, otherwise None."""
    t = normalize(text, keep_math=True)
    words = t.split()
    if not words:
        return None
    word_set = set(words)

    if TIMER_WORDS & word_set:
        return _timer(text, t, speak)
    if any(re.search(p, t) for p in PROFILE["time_patterns"]):
        return _time_reply()
    if _NOTE_RE.match(text.strip()):
        return _save_note(text)
    if {"notes", "notas"} & word_set and \
            {"my", "read", "latest", "mis", "lee", "leer", "ultimas"} & word_set:
        return _read_notes()
    if words[0] in SEARCH_STARTS:
        return _search(t, words)
    if CALC_WORDS & word_set or re.match(
            r"(what is|what s|how much is|how much are|cuanto es|cuanto son) \d", t):
        result = _calculate(t)
        if result:
            return result

    app = _find_app(t)
    if app and (OPEN_VERBS & set(words[:3]) or len(words) <= 2):
        _launch(app[1])
        return SAY["opening"].format(app=app[0])
    if words[0] in STRONG_OPEN_VERBS:
        return SAY["unknown_app"]
    return None
