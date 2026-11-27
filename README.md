# Rule86.py: Bad Apple Terminal Player

Turn any video into a single, standalone Python script that plays right in your terminal. Once encoded, the output script runs with zero external dependencies, just plain Python.

Yes, it was built for [that video](https://en.wikipedia.org/wiki/Bad_Apple!!), and a copy (`assets/badapple.mp4`) is already in the repo so you can run it straight away. It also works with any other video OpenCV can open.

## Requirements

- Encoding requires Python 3.10+ with `opencv-python` and `numpy` (installed below).
- Playing a generated script requires only Python 3.6+ (standard library, no `pip install` needed) and a UTF-8 terminal with Unicode font support.

## Quick Start

### 1. Clone the repository

```bash
git clone https://github.com/Tedsani-Adinata/bad-apple-cli.git
cd bad-apple-cli
```

### 2. Set up a virtual environment and install dependencies

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

**Windows (Command Prompt):**

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. Encode and play

```bash
# Encodes assets/badapple.mp4 into output/badapple_player.py
python src/encode.py

# Plays the generated standalone script
python output/badapple_player.py
```

The generated file (`output/badapple_player.py`) is completely self-contained. You can copy it anywhere and run it with `python badapple_player.py` without activating `.venv` or installing OpenCV.

## How It Works

1. `src/encode.py` reads frames with OpenCV, scales them to the target grid, converts each frame to 1-bit black-and-white, and packs the bits.
2. Using `xor-zlib` (the default), it stores only pixel changes between consecutive frames, compresses the stream with `zlib` (level 9), and encodes the result as Base85.
3. The encoder embeds the metadata and Base85 payload into `src/player_runtime.py`, writing one standalone `.py` script into `output/`.

## Renderers

You can pick a default renderer during encoding or switch renderers at playback time without re-encoding.

| Renderer | Pixel packing | Output style |
| --- | --- | --- |
| `braille` (default) | 2x4 pixels per char | Highest detail using Unicode Braille (`U+2800` to `U+28FF`) |
| `half-block` | 1x2 pixels per char | Solid pixel look using `▀` with ANSI foreground/background |
| `ascii` | 1x1 pixel per cell | Wide full-block look using `██` and spaces |
| `source-code` | 1x1 pixel per cell | Monochrome bracket look using `[]` and spaces |

## Common Usage

### Encoding options

```bash
# Encode your own video
python src/encode.py path/to/your_video.mp4

# Use a resolution preset: small (96), medium (128), large (160), xlarge (192)
python src/encode.py --size-preset xlarge

# Set custom horizontal resolution and renderer
python src/encode.py --cols 192 --renderer half-block

# Encode a 15-second clip starting at 10s without the OpenCV preview window
python src/encode.py --start 10 --duration 15 --no-preview
```

Run `python src/encode.py -h` for the full list of encoder flags (`--fps`, `--threshold`, `--invert`, `--compression`, `--output`, and default player settings).

### Playback options

```bash
# Loop playback with a color tint (mono, cyan, red, green, amber, magenta)
python output/badapple_player.py --color cyan --loop

# Override renderer without re-encoding
python output/badapple_player.py --renderer half-block

# Inspect embedded video info or benchmark render speed
python output/badapple_player.py --stats
python output/badapple_player.py --benchmark
```

Playback auto-scales and centers to fit your terminal window. Run `python output/badapple_player.py -h` to see all playback flags (`--scale`, `--fit`, `--fit-width`, `--center`, `--no-center`, `--render-mode`, `--fps`, `--invert`).

## Project Structure

```text
bad-apple-cli/
├── assets/
│   └── badapple.mp4       # Bundled sample video
├── output/                # Generated standalone player scripts go here
├── src/
│   ├── encode.py          # Video-to-Python compiler
│   └── player_runtime.py  # Zero-dependency terminal player template
└── requirements.txt       # Encoder dependencies (opencv-python, numpy)
```
