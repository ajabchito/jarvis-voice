# Jarvis Voz: asistente de voz local en español

Asistente de voz que corre en tu propia computadora. Lo activas diciendo
"Jarvis", transcribe lo que dices con Whisper, responde con un modelo de
lenguaje local (Ollama) y te contesta hablando.

## Características

- Escucha continua con palabra de activación ("Jarvis"), o modo pulsar Enter para hablar.
- Transcripción local con faster-whisper.
- Respuestas generadas por un modelo local vía Ollama (por defecto `qwen3.5:2b`).
- Voz en español colombiano con edge-tts, con respaldo local en espeak-ng.
- Tareas resueltas sin pasar por el modelo: hora, abrir apps de una lista permitida,
  temporizadores y recordatorios, notas, cálculos y búsquedas web.
- Filtros contra el eco de su propia voz y contra transcripciones inventadas.

## Cómo funciona

Micrófono -> faster-whisper (voz a texto) -> tareas locales o Ollama -> edge-tts (texto a voz) -> altavoces

## Requisitos

- Ubuntu (probado en WSL2 sobre Windows) y Python 3.10 o superior
- [Ollama](https://ollama.com) con un modelo descargado
- Paquetes del sistema: `espeak-ng`, `mpg123`, `portaudio19-dev`

## Instalación

```bash
sudo apt install espeak-ng mpg123 portaudio19-dev python3-venv -y
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen3.5:2b

git clone https://github.com/TU_USUARIO/jarvis-voz.git
cd jarvis-voz
python3 -m venv ~/jarvis-voz
source ~/jarvis-voz/bin/activate
pip install -r requirements.txt
```

## Uso

```bash
python3 jarvis_escucha.py   # modo "Jarvis": di la palabra de activación y luego tu orden
python3 voz.py              # modo pulsar Enter para hablar
```

Ejemplos: "Jarvis, ¿qué hora es?", "Jarvis, pon un temporizador de cinco minutos",
"Jarvis, anota comprar leche", "Jarvis, abre la calculadora".

## Estructura

- `voz.py`: transcripción, conexión con Ollama y síntesis de voz.
- `jarvis_escucha.py`: escucha continua y detección de la palabra de activación.
- `tareas.py`: tareas que se ejecutan sin pasar por el modelo.
- `jarvisescucha.sh`: script de arranque.

## Privacidad

- El audio se transcribe localmente y no se guarda.
- La voz colombiana usa edge-tts, que envía el texto de las respuestas a un servicio
  de Microsoft. Para funcionar 100 % sin internet, usa solo espeak-ng.

## Limitaciones

- Con modelos pequeños (2B) las respuestas son básicas.
- Sin GPU hay varios segundos de espera por respuesta.
- La palabra de activación se detecta transcribiendo cada frase, no con un detector dedicado.
- Probado solo en Ubuntu sobre WSL2.

## Tecnologías

Python, faster-whisper, Ollama, edge-tts, sounddevice, espeak-ng.

## Créditos

Proyecto personal inspirado en [OpenJarvis](https://open-jarvis.github.io/OpenJarvis/).
No usa su código; solo comparte el motor Ollama.

## Autor

Tu Nombre: https://github.com/TU_USUARIO
