# chordhelper

Quick local pipeline for downloading audio with `yt-dlp` and extracting MIDI with Spotify Basic Pitch.

## Setup

Use Python 3.11 for Basic Pitch on macOS:

```bash
/Users/luisojeda/.pyenv/versions/3.11.9/bin/python -m venv .venv
.venv/bin/pip install -r requirements.txt
```

`yt-dlp` and `ffmpeg` must also be available on `PATH`.

## Run

Start the local web server:

```bash
.venv/bin/python server.py
```

Open `http://127.0.0.1:8000`, paste a video URL, and the browser will download the generated MIDI when conversion finishes.
If port `8000` is busy, the server prints the actual port it selected.

After conversion, use:

- `Download MIDI` to save the generated `.mid` file.
- `Open in Player` to launch the falling piano-roll visualizer in a separate tab.

You can also open `http://127.0.0.1:8000/player` directly and drop in any `.mid` or `.midi` file.

You can also run the CLI directly:

```bash
.venv/bin/python scripts/youtube_to_midi.py "https://www.youtube.com/watch?v=VIDEO_ID" --name song-name
```

The script writes generated files under `outputs/song-name/`:

- `audio/` contains the downloaded MP3.
- `midi/` contains Basic Pitch MIDI and note event outputs.
