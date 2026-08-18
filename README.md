# Rule86.py — Bad Apple Terminal Player

Turn any video into a self-contained Python script that plays as ASCII/Braille/half-block animation right in your terminal. No dependencies needed to *play* it — just plain Python.

Yes, it's built for [that video](https://en.wikipedia.org/wiki/Bad_Apple!!), but it works with anything.

## How it works

The encoder takes a video file, converts each frame to 1-bit black-and-white, and compresses the sequence using XOR deltas + zlib. That data gets embedded straight into a player template, producing one standalone `.py` file with everything baked in — video data and renderer included.

OpenCV and NumPy are only needed while *encoding*. The output file itself runs on pure standard library.

## Installation

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
```

## Usage

### 1. Encode a video

```bash
# Default settings (Braille renderer, auto-fit, ~160x120 target)
python src/encode.py

# Encode your own video
python src/encode.py path/to/your_video.mp4

# Custom size and renderer
python src/encode.py --cols 192 --renderer half-block
```

Run `python src/encode.py -h` to see everything you can tweak — framerate, contrast threshold, presets, etc.

### 2. Play it

```bash
# The output file is named after your video (e.g., badapple.mp4 -> badapple_player.py)
python output/badapple_player.py
```

It auto-scales to your terminal size. Run with `-h` for playback options (loop, color, scaling...).

## License

MIT — do whatever you want with it.
