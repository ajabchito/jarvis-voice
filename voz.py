import re
import subprocess
import sys
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import requests
import sounddevice as sd
from faster_whisper import WhisperModel
from tareas import ejecutar_tarea

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODELO = "qwen3.5:2b"
SAMPLE_RATE = 16000
VOZ = "es-CO-SalomeNeural"   # o "es-CO-GonzaloNeural"
ZONA = ZoneInfo("America/Guatemala")

print("Cargando modelo de voz...")
stt = WhisperModel("base", device="cpu", compute_type="int8")

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

SISTEMA = {
    "role": "system",
    "content": "Eres un asistente por voz. Responde siempre en español, "
               "en 1 a 3 frases cortas, sin markdown, listas ni emojis. No hagas preguntas ni ofrezcas más ayuda al final.",
}
historial = []

# Solo estas apps se pueden abrir por voz (lista permitida)
APPS = {
    "spotify": "https://open.spotify.com",
    "whatsapp": "https://web.whatsapp.com",
    "youtube": "https://www.youtube.com",
    "chrome": "chrome",
    "calculadora": "calc",
    "bloc de notas": "notepad",
    "explorador": "explorer",
}
VERBOS = ("abre", "abrir", "abri", "abra", "abrime", "ejecuta", "inicia", "lanza")


def ahora_texto():
    n = datetime.now(ZONA)
    return (f"{DIAS[n.weekday()]} {n.day} de {MESES[n.month - 1]} "
            f"de {n.year}, {n.strftime('%H:%M')}")


def normalizar(t):
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]", " ", t)


def intentar_abrir(texto):
    t = normalizar(texto)
    if not any(v in t.split() for v in VERBOS):
        return None
    for nombre, destino in APPS.items():
        if nombre in t:
            subprocess.Popen(
                ["cmd.exe", "/c", "start", "", destino],
                cwd="/mnt/c",
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return f"Abriendo {nombre}."
    return "No tengo esa aplicación en mi lista."


def grabar():
    input("\nPresiona Enter para hablar...")
    trozos = []

    def callback(indata, frames, tiempo, estado):
        trozos.append(indata.copy())

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                        dtype="float32", callback=callback):
        input("🎙️  Escuchando... presiona Enter para terminar.")
    if not trozos:
        return None
    return np.concatenate(trozos).flatten()


def transcribir(audio):
    segmentos, _ = stt.transcribe(audio, language="es")
    return " ".join(s.text for s in segmentos).strip()


def preguntar(texto):
    tarea = ejecutar_tarea(texto, hablar)
    if tarea:
        return tarea

    abrir = intentar_abrir(texto)
    if abrir:
        return abrir

    t = normalizar(texto).split()
    if "hora" in t or "horas" in t:
        return f"Son las {datetime.now(ZONA).strftime('%H:%M')} en Guatemala."

    historial.append({"role": "user", "content": texto})
    sistema = {
        "role": "system",
        "content": SISTEMA["content"]
        + f" Fecha y hora actuales en Guatemala: {ahora_texto()}. "
          "Usa ese dato si te preguntan la hora o la fecha.",
    }
    r = requests.post(
        OLLAMA_URL,
        json={"model": MODELO, "messages": [sistema] + historial[-12:],
              "stream": False, "think": False},
        timeout=300,
    )
    r.raise_for_status()
    respuesta = r.json()["message"]["content"].strip()
    historial.append({"role": "assistant", "content": respuesta})
    return respuesta


def hablar(texto):
    try:
        subprocess.run(
            [sys.executable, "-m", "edge_tts", "--voice", VOZ,
             "--text", texto, "--write-media", "/tmp/respuesta.mp3"],
            check=True, timeout=30,
        )
        subprocess.run(["mpg123", "-q", "-o", "pulse", "/tmp/respuesta.mp3"],
                       check=True)
    except (subprocess.SubprocessError, FileNotFoundError):
        subprocess.run(["espeak-ng", "-v", "es-419", "-s", "160", texto])


def main():
    print("Asistente de voz listo. Ctrl+C para salir.")
    while True:
        audio = grabar()
        if audio is None or len(audio) < SAMPLE_RATE // 2:
            print("No escuché nada, prueba de nuevo.")
            continue
        texto = transcribir(audio)
        if not texto:
            print("No entendí, prueba de nuevo.")
            continue
        print(f"Tú: {texto}")
        if texto.lower().strip(" .!¡?¿") in ("salir", "adiós", "adios"):
            break
        try:
            respuesta = preguntar(texto)
        except requests.exceptions.RequestException as e:
            print(f"No pude hablar con Ollama: {e}")
            continue
        print(f"🤖 {respuesta}")
        hablar(respuesta)


if __name__ == "__main__":
    main()
