# Bad Apple CLI

![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Player dependencies: none](https://img.shields.io/badge/player_dependencies-none-brightgreen?style=flat)
[![GitHub stars](https://img.shields.io/github/stars/Tedsani-Adinata/bad-apple-cli?style=flat&logo=github)](https://github.com/Tedsani-Adinata/bad-apple-cli/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/Tedsani-Adinata/bad-apple-cli?style=flat)](https://github.com/Tedsani-Adinata/bad-apple-cli/commits/main)

Turn any video into a single Python script that plays in your terminal. The generated script needs no dependencies, only Python.

<p align="center">
  <img src="assets/demo.gif" alt="Bad Apple playing in a terminal with the braille renderer" width="640">
</p>

Built for [Bad Apple!!](https://en.wikipedia.org/wiki/Bad_Apple!!) (sample video included), but it works with any video OpenCV can open.

## Install

Requires Python 3.10+ to encode. Playing the result only needs Python 3 and a UTF-8 terminal.

```bash
git clone https://github.com/Tedsani-Adinata/bad-apple-cli.git
cd bad-apple-cli
python -m venv .venv
```

Activate the environment, then install:

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# Windows (cmd)
.venv\Scripts\activate.bat
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

## Run

```bash
python src/encode.py                  # encodes assets/badapple.mp4
python output/badapple_player.py      # plays it
```

The file in `output/` is standalone. Copy it anywhere and run it without the virtual environment.

## Options

```bash
# Your own video, bigger grid, different renderer
python src/encode.py my_video.mp4 --size-preset xlarge --renderer half-block

# Playback: loop with color, or switch renderer without re-encoding
python output/badapple_player.py --color cyan --loop
python output/badapple_player.py --renderer ascii
```

| Renderer | Look |
| --- | --- |
| `braille` (default) | Most detailed, 2x4 pixels per character |
| `half-block` | Solid pixels using `â–€` |
| `ascii` | Wide blocks using `â–ˆâ–ˆ` |
| `source-code` | Brackets using `[]` |

Run `python src/encode.py -h` or `python output/badapple_player.py -h` for all flags.
