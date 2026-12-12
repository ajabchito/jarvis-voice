"""Tareas que Jarvis puede hacer por voz. Todas son acciones fijas y seguras."""
import ast
import operator
import os
import re
import subprocess
import threading
import time
import unicodedata
from datetime import datetime
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Guatemala")
ARCHIVO_NOTAS = os.path.expanduser("~/jarvis-notas.txt")

NUMEROS = {
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4,
    "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10,
    "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40,
    "cincuenta": 50, "sesenta": 60,
}
UNIDADES = {"segundo": 1, "minuto": 60, "hora": 3600}
OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub,
    ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.USub: operator.neg,
}


def norm(t):
    """Minúsculas, sin tildes ni signos, para comparar frases."""
    t = t.lower()
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    t = unicodedata.normalize("NFD", t)
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^a-z0-9 +\-*/.]", " ", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _abrir_url(url):
    subprocess.Popen(
        ["explorer.exe", url], cwd="/mnt/c",
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


# ---------- Temporizador / recordatorio ----------
def _avisar(segundos, mensaje, hablar):
    time.sleep(segundos)
    print(f"\n⏰ {mensaje}")
    hablar(mensaje)


def _temporizador(texto, t, hablar):
    patron = r"\b(\d+|" + "|".join(NUMEROS) + r") (segundo|minuto|hora)s?\b"
    m = re.search(patron, t)
    if not m:
        return "No entendí el tiempo. Dime, por ejemplo: temporizador de cinco minutos."
    n = int(m.group(1)) if m.group(1).isdigit() else NUMEROS[m.group(1)]
    unidad = m.group(2)
    segundos = n * UNIDADES[unidad]
    if segundos <= 0 or segundos > 86400:
        return "Ese tiempo no es válido."
    mm = re.search(r"\bque (.+)", texto, flags=re.I)
    if mm:
        mensaje = "Recordatorio: " + mm.group(1).strip(" .!?¿¡")
    else:
        mensaje = "Se acabó el tiempo."
    threading.Thread(
        target=_avisar, args=(segundos, mensaje, hablar), daemon=True
    ).start()
    return f"Listo, te aviso en {n} {unidad}{'' if n == 1 else 's'}."


# ---------- Notas ----------
def _guardar_nota(texto):
    nota = re.sub(
        r"^\W*(?:an[oó]t|ap[uú]nt)\w*[\s:,]+(?:que[\s:,]+|la nota[\s:,]+|una nota[\s:,]+)?",
        "", texto, flags=re.I,
    ).strip(" .!?¿¡")
    if not nota:
        return "¿Qué quieres que anote?"
    ahora = datetime.now(ZONA).strftime("%Y-%m-%d %H:%M")
    with open(ARCHIVO_NOTAS, "a", encoding="utf-8") as f:
        f.write(f"{ahora} | {nota}\n")
    return "Anotado."


def _leer_notas():
    if not os.path.exists(ARCHIVO_NOTAS):
        return "Aún no tienes notas."
    with open(ARCHIVO_NOTAS, encoding="utf-8") as f:
        lineas = f.read().splitlines()[-5:]
    if not lineas:
        return "Aún no tienes notas."
    notas = [l.split(" | ", 1)[-1] for l in lineas]
    return "Tus últimas notas: " + ". ".join(notas) + "."


# ---------- Cálculos ----------
def _eval(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in OPS:
        return OPS[type(n.op)](_eval(n.left), _eval(n.right))
    if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
        return OPS[type(n.op)](_eval(n.operand))
    raise ValueError("expresión no permitida")


def _calcular(t):
    e = t
    for a, b in (("dividido entre", "/"), ("dividido por", "/"),
                 ("multiplicado por", "*"), ("dividido", "/"),
                 (" por ", " * "), (" entre ", " / "),
                 (" mas ", " + "), (" menos ", " - ")):
        e = e.replace(a, b)
    e = re.sub(r"(?<=\d) x (?=\d)", " * ", e)
    m = re.search(r"\d+(?:\.\d+)?(?:\s*[+\-*/]\s*\d+(?:\.\d+)?)+", e)
    if not m:
        return None
    try:
        r = _eval(ast.parse(m.group(0), mode="eval").body)
    except ZeroDivisionError:
        return "No se puede dividir entre cero."
    except (ValueError, SyntaxError):
        return None
    r = int(r) if float(r).is_integer() else round(r, 4)
    return f"El resultado es {r}."


# ---------- Búsquedas ----------
def _buscar(t):
    en_youtube = "youtube" in t.split()
    q = re.sub(r"^(?:busca|buscar|buscame|googlea|googlear)\s+", "", t)
    q = re.sub(r"^(?:en\s+(?:internet|google|youtube)\s+)?(?:sobre\s+|acerca de\s+)?", "", q)
    q = re.sub(r"\s+en\s+(?:google|youtube|internet)$", "", q).strip()
    if not q:
        return "¿Qué quieres que busque?"
    base = ("https://www.youtube.com/results?search_query="
            if en_youtube else "https://www.google.com/search?q=")
    _abrir_url(base + quote_plus(q))
    return f"Buscando {q}."


# ---------- Punto de entrada ----------
def ejecutar_tarea(texto, hablar):
    """Devuelve la respuesta si era una tarea conocida, o None si no."""
    t = norm(texto)
    p = t.split()
    if not p:
        return None
    if "temporizador" in p or "recuerdame" in p or "avisame" in p:
        return _temporizador(texto, t, hablar)
    if p[0] in ("anota", "anotame", "apunta", "apuntame"):
        return _guardar_nota(texto)
    if "notas" in p and ("mis" in p or "lee" in p or "leer" in p):
        return _leer_notas()
    if p[0] in ("busca", "buscar", "buscame", "googlea", "googlear"):
        return _buscar(t)
    if "calcula" in p or "calcular" in p or ("cuanto" in p and ("es" in p or "son" in p)):
        return _calcular(t)
    return None
