import collections
import difflib
import queue
import re
import time
import unicodedata

import numpy as np
import requests
import sounddevice as sd

from voz import SAMPLE_RATE, hablar, preguntar, stt

BLOQUE = 480            # 30 ms a 16 kHz
FACTOR = 3.0            # cuánto más fuerte que el ruido de fondo debe ser tu voz
UMBRAL_MIN = 0.008      # súbelo si se activa con ruidos
SILENCIO_BLOQUES = 25   # ~0,75 s de silencio = fin de la frase
MAX_BLOQUES = 500       # ~15 s máximo por frase
SEGUIMIENTO = 0         # segundos para seguir sin decir "Jarvis" (0 = desactivar)
DEPURAR = True          # muestra lo que oye
SALIR = ("salir", "adios", "apagate", "apagar", "hasta luego")
PROMPT = None


def normalizar(t):
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t)).strip()


ultima = {"texto": ""}


def es_eco(texto):
    """True si lo oído se parece a lo último que dijo Jarvis (su propia voz)."""
    a, b = normalizar(texto), normalizar(ultima["texto"])
    if not a or not b:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= 0.75


def vaciar(q):
    while True:
        try:
            q.get_nowait()
        except queue.Empty:
            return


def calibrar(q, segundos=1.0):
    vaciar(q)
    niveles = []
    fin = time.time() + segundos
    while time.time() < fin:
        try:
            b = q.get(timeout=0.2)
        except queue.Empty:
            continue
        niveles.append(float(np.sqrt(np.mean(b ** 2))))
    return float(np.median(niveles)) if niveles else 0.003


def capturar(q, umbral, espera_max=None):
    """Espera una frase y devuelve su audio, o None si nadie habló a tiempo."""
    previo = collections.deque(maxlen=8)   # ~0,25 s antes de que empieces
    frase, hablando, silencio = [], False, 0
    t0 = time.time()
    while True:
        try:
            b = q.get(timeout=0.2)
        except queue.Empty:
            if not hablando and espera_max and time.time() - t0 > espera_max:
                return None
            continue
        fuerte = np.sqrt(np.mean(b ** 2)) > umbral
        if not hablando:
            previo.append(b)
            if fuerte:
                hablando, frase, silencio = True, list(previo), 0
            elif espera_max and time.time() - t0 > espera_max:
                return None
        else:
            frase.append(b)
            silencio = 0 if fuerte else silencio + 1
            if silencio > SILENCIO_BLOQUES or len(frase) > MAX_BLOQUES:
                break
    audio = np.concatenate(frase)
    return audio if len(audio) > SAMPLE_RATE * 0.4 else None


NO_VOZ_MAX = 0.6        # sube = más permisivo
CONFIANZA_MIN = -1.2    # baja = más permisivo
ALUCINACIONES = ("gracias por ver", "suscribete", "subtitulos", "amara org",
                 "no olvides suscribirte")


def transcribir(audio):
    segmentos, _ = stt.transcribe(
        audio, language="es", beam_size=1, vad_filter=True,
        initial_prompt=PROMPT, condition_on_previous_text=False,
    )
    textos = [seg.text for seg in segmentos
              if seg.no_speech_prob <= NO_VOZ_MAX
              and seg.avg_logprob >= CONFIANZA_MIN]
    texto = " ".join(textos).strip()
    n = normalizar(texto)
    if any(a in n for a in ALUCINACIONES):
        return ""
    return texto


def buscar_activacion(texto):
    """Devuelve (dijo_jarvis, resto_de_la_frase)."""
    palabras = texto.split()
    for i, p in enumerate(palabras[:3]):
        limpia = normalizar(p)
        if len(limpia) >= 4 and difflib.SequenceMatcher(None, limpia, "jarvis").ratio() >= 0.7:
            resto = " ".join(palabras[:i] + palabras[i + 1:])
            return True, resto.strip(" ,.;:!?¡¿")
    return False, ""


def main():
    q = queue.Queue()

    def callback(indata, frames, tiempo, estado):
        q.put(indata[:, 0].copy())

    def decir(texto):
        ultima["texto"] = texto
        hablar(texto)
        time.sleep(1.0)
        vaciar(q)          # descarta lo que el micrófono oyó de la propia voz

    def procesar(comando):
        """Atiende una orden. Devuelve False si hay que apagar el asistente."""
        print(f"Tú: {comando}")
        if normalizar(comando) in SALIR:
            decir("Hasta luego.")
            return False
        try:
            respuesta = preguntar(comando)
        except requests.exceptions.RequestException as e:
            print(f"No pude hablar con Ollama: {e}")
            respuesta = "No pude conectar con el modelo."
        print(f"🤖 {respuesta}")
        decir(respuesta)
        return True

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                        blocksize=BLOQUE, callback=callback):
        print("Calibrando el ruido de fondo (1 segundo, no hables)...")
        ambiente = calibrar(q)
        umbral = max(ambiente * FACTOR, UMBRAL_MIN)
        print(f"Ruido de fondo: {ambiente:.4f} | umbral: {umbral:.4f}")
        print("Listo. Di 'Jarvis' para activarme. Ctrl+C para salir.")

        while True:
            audio = capturar(q, umbral)
            if audio is None:
                continue
            texto = transcribir(audio)
            if DEPURAR and texto:
                print(f"  (oí: {texto})")
            activado, comando = buscar_activacion(texto)
            if not activado:
                continue

            if not comando:
                decir("Dime.")
                audio = capturar(q, umbral, espera_max=8)
                if audio is None:
                    print("No te escuché, vuelvo a esperar.")
                    continue
                comando = transcribir(audio)
                if not comando or es_eco(comando):
                    continue

            if not procesar(comando):
                return
            while SEGUIMIENTO:
                audio = capturar(q, umbral, espera_max=SEGUIMIENTO)
                if audio is None:
                    break
                comando = transcribir(audio)
                if not comando or es_eco(comando):
                    break
                if not procesar(comando):
                    return
            print("Esperando que digas 'Jarvis'...")


try:
    main()
except KeyboardInterrupt:
    print("\nHasta luego.")
