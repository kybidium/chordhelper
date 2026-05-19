#!/usr/bin/env python3
"""Local web server for converting a video URL to a MIDI download."""

from __future__ import annotations

import html
import errno
import mimetypes
import json
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from scripts.youtube_to_midi import DEFAULT_OUTPUTS, slugify, url_to_midi


HOST = "127.0.0.1"
DEFAULT_PORT = 8000
MAX_BODY_BYTES = 16_384


PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Chordhelper</title>
  <style>
    :root {
      color-scheme: light;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #f7f7f2;
      color: #1d2528;
    }
    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
    }
    main {
      width: min(720px, calc(100vw - 32px));
    }
    h1 {
      margin: 0 0 10px;
      font-size: clamp(2rem, 6vw, 4.5rem);
      line-height: 0.95;
      letter-spacing: 0;
    }
    p {
      margin: 0 0 28px;
      color: #566064;
      font-size: 1rem;
      line-height: 1.5;
    }
    nav {
      display: flex;
      gap: 14px;
      margin-bottom: 28px;
    }
    a {
      color: #146b5f;
      font-weight: 800;
      text-decoration: none;
    }
    form {
      display: grid;
      gap: 12px;
    }
    label {
      font-weight: 700;
      font-size: 0.92rem;
    }
    .row {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 10px;
    }
    input {
      min-width: 0;
      height: 48px;
      border: 1px solid #c8cfcc;
      border-radius: 8px;
      padding: 0 14px;
      font: inherit;
      background: #fff;
      color: #1d2528;
    }
    .settings {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 10px;
    }
    .settings input {
      height: 42px;
    }
    .settings label {
      display: grid;
      gap: 6px;
      color: #566064;
      font-weight: 700;
      font-size: 0.78rem;
    }
    button {
      height: 48px;
      border: 0;
      border-radius: 8px;
      padding: 0 18px;
      font: inherit;
      font-weight: 800;
      background: #146b5f;
      color: #fff;
      cursor: pointer;
      white-space: nowrap;
    }
    button:disabled {
      cursor: wait;
      opacity: 0.72;
    }
    .status {
      min-height: 24px;
      margin-top: 16px;
      color: #566064;
    }
    .actions {
      display: none;
      gap: 10px;
      margin-top: 16px;
      flex-wrap: wrap;
    }
    .actions a {
      height: 44px;
      display: inline-grid;
      place-items: center;
      border-radius: 8px;
      padding: 0 14px;
      background: #146b5f;
      color: #fff;
    }
    .actions a.secondary {
      background: #263235;
    }
    .error {
      color: #9f2d20;
      white-space: pre-wrap;
    }
    @media (max-width: 560px) {
      .row {
        grid-template-columns: 1fr;
      }
      .settings {
        grid-template-columns: 1fr 1fr;
      }
      button {
        width: 100%;
      }
    }
  </style>
</head>
<body>
  <main>
    <nav><a href="/">Convert</a><a href="/player">Player</a></nav>
    <h1>Chordhelper</h1>
    <p>Paste a video URL. The server downloads the audio, runs Basic Pitch, and returns a MIDI file.</p>
    <form id="convert-form">
      <label for="url">Video URL</label>
      <div class="row">
        <input id="url" name="url" type="url" placeholder="https://www.youtube.com/watch?v=..." required>
        <button id="submit" type="submit">Create MIDI</button>
      </div>
      <div class="settings">
        <label>Onset
          <input name="onset_threshold" type="number" min="0" max="1" step="0.05" value="0.5">
        </label>
        <label>Frame
          <input name="frame_threshold" type="number" min="0" max="1" step="0.05" value="0.3">
        </label>
        <label>Min Hz
          <input name="minimum_frequency" type="number" min="0" step="1" placeholder="auto">
        </label>
        <label>Max Hz
          <input name="maximum_frequency" type="number" min="0" step="1" placeholder="auto">
        </label>
      </div>
    </form>
    <div id="status" class="status" aria-live="polite"></div>
    <div id="actions" class="actions">
      <a id="download" href="#">Download MIDI</a>
      <a id="player" class="secondary" href="#" target="_blank" rel="noreferrer">Open in Player</a>
    </div>
  </main>
  <script>
    const form = document.querySelector("#convert-form");
    const status = document.querySelector("#status");
    const button = document.querySelector("#submit");
    const actions = document.querySelector("#actions");
    const download = document.querySelector("#download");
    const player = document.querySelector("#player");

    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      status.className = "status";
      status.textContent = "Working. This can take a few minutes.";
      actions.style.display = "none";
      button.disabled = true;

      try {
        const response = await fetch("/convert", {
          method: "POST",
          headers: {
            "Content-Type": "application/x-www-form-urlencoded"
          },
          body: new URLSearchParams(new FormData(form))
        });

        if (!response.ok) {
          const message = await response.text();
          throw new Error(message || "Conversion failed.");
        }

        const result = await response.json();
        download.href = result.download_url;
        player.href = result.player_url;
        actions.style.display = "flex";
        status.textContent = "Done. MIDI is ready.";
      } catch (error) {
        status.className = "status error";
        status.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    });
  </script>
</body>
</html>
"""


PLAYER_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Chordhelper Player</title>
  <style>
    :root {
      color-scheme: dark;
      font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      background: #101514;
      color: #ecf2ef;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      min-height: 100vh;
      display: grid;
      grid-template-rows: auto 1fr;
    }
    header {
      display: grid;
      grid-template-columns: 1fr auto;
      gap: 18px;
      align-items: center;
      padding: 18px 22px;
      border-bottom: 1px solid #273331;
      background: #151d1b;
    }
    nav {
      display: flex;
      gap: 14px;
      margin-bottom: 8px;
    }
    a {
      color: #84d5c6;
      font-weight: 800;
      text-decoration: none;
    }
    h1 {
      margin: 0;
      font-size: 1.25rem;
      letter-spacing: 0;
    }
    .controls {
      display: flex;
      gap: 10px;
      align-items: center;
      flex-wrap: wrap;
      justify-content: flex-end;
    }
    button, label.file {
      height: 40px;
      border: 0;
      border-radius: 8px;
      padding: 0 13px;
      display: inline-grid;
      place-items: center;
      font: inherit;
      font-weight: 800;
      background: #1f7a6c;
      color: #fff;
      cursor: pointer;
    }
    button.secondary, label.file {
      background: #2d3a3d;
    }
    input[type="file"] {
      position: absolute;
      inline-size: 1px;
      block-size: 1px;
      opacity: 0;
      pointer-events: none;
    }
    .stage {
      position: relative;
      min-height: 0;
      overflow: hidden;
      background: #101514;
    }
    canvas {
      display: block;
      width: 100%;
      height: 100%;
    }
    .drop {
      position: absolute;
      inset: 18px;
      border: 1px dashed #58706b;
      border-radius: 8px;
      display: grid;
      place-items: center;
      color: #9eb2ad;
      pointer-events: none;
    }
    .drop.hidden {
      display: none;
    }
    .meta {
      color: #9eb2ad;
      font-size: 0.92rem;
    }
    @media (max-width: 680px) {
      header {
        grid-template-columns: 1fr;
      }
      .controls {
        justify-content: flex-start;
      }
    }
  </style>
</head>
<body>
  <header>
    <div>
      <nav><a href="/">Convert</a><a href="/player">Player</a></nav>
      <h1>Falling MIDI Piano</h1>
      <div id="meta" class="meta">Drop a MIDI file or open one from the converter.</div>
    </div>
    <div class="controls">
      <button id="file-label" class="secondary" type="button">Open MIDI</button>
      <input id="file" type="file" accept=".mid,.midi,audio/midi,audio/x-midi,audio/mid,audio/x-mid">
      <button id="play" disabled>Play</button>
      <button id="stop" class="secondary" disabled>Stop</button>
    </div>
  </header>
  <main id="stage" class="stage">
    <canvas id="canvas"></canvas>
    <div id="drop" class="drop">Drop MIDI here</div>
  </main>
  <script>
    const canvas = document.querySelector("#canvas");
    const ctx = canvas.getContext("2d");
    const stage = document.querySelector("#stage");
    const fileInput = document.querySelector("#file");
    const fileLabel = document.querySelector("#file-label");
    const playButton = document.querySelector("#play");
    const stopButton = document.querySelector("#stop");
    const meta = document.querySelector("#meta");
    const drop = document.querySelector("#drop");

    let notes = [];
    let noteRange = { min: 48, max: 72 };
    let duration = 0;
    let playing = false;
    let startTime = 0;
    let currentTime = 0;
    let audioContext = null;
    let triggered = new Set();
    const sampleCache = new Map();
    const sampleMisses = new Set();
    const soundfontBase = "https://gleitz.github.io/midi-js-soundfonts/MusyngKite/acoustic_grand_piano-mp3";

    function resize() {
      const rect = stage.getBoundingClientRect();
      const scale = window.devicePixelRatio || 1;
      canvas.width = Math.max(320, Math.floor(rect.width * scale));
      canvas.height = Math.max(320, Math.floor(rect.height * scale));
      canvas.style.width = `${rect.width}px`;
      canvas.style.height = `${rect.height}px`;
      ctx.setTransform(scale, 0, 0, scale, 0, 0);
      draw();
    }

    function readVar(data, state) {
      let value = 0;
      while (state.pos < data.length) {
        const byte = data[state.pos++];
        value = (value << 7) | (byte & 0x7f);
        if ((byte & 0x80) === 0) break;
      }
      return value;
    }

    function readText(data, state, length) {
      const value = String.fromCharCode(...data.slice(state.pos, state.pos + length));
      state.pos += length;
      return value;
    }

    function readU16(data, state) {
      const value = (data[state.pos] << 8) | data[state.pos + 1];
      state.pos += 2;
      return value;
    }

    function readU32(data, state) {
      const value = (
        (data[state.pos] << 24) |
        (data[state.pos + 1] << 16) |
        (data[state.pos + 2] << 8) |
        data[state.pos + 3]
      ) >>> 0;
      state.pos += 4;
      return value;
    }

    function parseMidi(buffer) {
      const data = new Uint8Array(buffer);
      const state = { pos: 0 };
      if (data.length < 14) throw new Error("That file is too small to be a MIDI file.");
      if (readText(data, state, 4) !== "MThd") throw new Error("Not a MIDI file.");
      const headerLength = readU32(data, state);
      const headerEnd = state.pos + headerLength;
      readU16(data, state);
      const trackCount = readU16(data, state);
      const division = readU16(data, state);
      state.pos = headerEnd;
      if (division & 0x8000) throw new Error("SMPTE time division is not supported yet.");

      const events = [];
      const tempos = [{ tick: 0, usPerQuarter: 500000 }];

      for (let track = 0; track < trackCount; track++) {
        if (readText(data, state, 4) !== "MTrk") throw new Error("Invalid MIDI track.");
        const length = readU32(data, state);
        const end = state.pos + length;
        let tick = 0;
        let running = 0;

        while (state.pos < end) {
          tick += readVar(data, state);
          let status = data[state.pos++];
          if (status < 0x80) {
            if (!running) throw new Error("Invalid MIDI running status.");
            state.pos--;
            status = running;
          } else {
            if (status < 0xf0) running = status;
          }

          if (status === 0xff) {
            const type = data[state.pos++];
            const length = readVar(data, state);
            if (type === 0x51 && length === 3) {
              const usPerQuarter = (data[state.pos] << 16) | (data[state.pos + 1] << 8) | data[state.pos + 2];
              tempos.push({ tick, usPerQuarter });
            }
            state.pos += length;
            continue;
          }

          if (status === 0xf0 || status === 0xf7) {
            state.pos += readVar(data, state);
            continue;
          }

          if (status >= 0xf1 && status <= 0xfe) {
            if (status === 0xf2) state.pos += 2;
            else if (status === 0xf1 || status === 0xf3) state.pos += 1;
            continue;
          }

          const command = status & 0xf0;
          const channel = status & 0x0f;
          const dataLength = command === 0xc0 || command === 0xd0 ? 1 : 2;
          if (command < 0x80 || command > 0xe0 || state.pos + dataLength > end) {
            throw new Error("Unsupported or malformed MIDI event.");
          }

          const note = data[state.pos++];
          const value = dataLength === 2 ? data[state.pos++] : 0;

          if (command === 0x90 && value > 0) {
            events.push({ tick, type: "on", channel, note, velocity: value });
          } else if (command === 0x80 || command === 0x90) {
            events.push({ tick, type: "off", channel, note, velocity: 0 });
          }
        }
        state.pos = end;
      }

      tempos.sort((a, b) => a.tick - b.tick);
      const segments = [];
      let seconds = 0;
      for (let i = 0; i < tempos.length; i++) {
        const tempo = tempos[i];
        if (i > 0) {
          const prev = tempos[i - 1];
          seconds += ((tempo.tick - prev.tick) * prev.usPerQuarter) / division / 1000000;
        }
        segments.push({ tick: tempo.tick, seconds, usPerQuarter: tempo.usPerQuarter });
      }

      function tickToSeconds(tick) {
        let segment = segments[0];
        for (const candidate of segments) {
          if (candidate.tick > tick) break;
          segment = candidate;
        }
        return segment.seconds + ((tick - segment.tick) * segment.usPerQuarter) / division / 1000000;
      }

      events.sort((a, b) => a.tick - b.tick);
      const active = new Map();
      const parsed = [];
      for (const event of events) {
        const key = `${event.channel}:${event.note}`;
        if (event.type === "on") {
          if (!active.has(key)) active.set(key, []);
          active.get(key).push(event);
        } else {
          const stack = active.get(key);
          if (!stack || stack.length === 0) continue;
          const start = stack.shift();
          const startSeconds = tickToSeconds(start.tick);
          const endSeconds = tickToSeconds(event.tick);
          if (endSeconds > startSeconds) {
            parsed.push({
              note: event.note,
              channel: event.channel,
              velocity: start.velocity,
              start: startSeconds,
              end: endSeconds
            });
          }
        }
      }

      return parsed;
    }

    function midiName(note) {
      const names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
      return names[note % 12] + (Math.floor(note / 12) - 1);
    }

    function soundfontName(note) {
      return midiName(note).replace("#", "s");
    }

    function nearestSampleNotes(noteNumber) {
      const candidates = [noteNumber];
      for (let distance = 1; distance <= 12; distance++) {
        candidates.push(noteNumber - distance, noteNumber + distance);
      }
      return candidates.filter((note) => note >= 21 && note <= 108);
    }

    function setNotes(nextNotes, name) {
      notes = nextNotes.sort((a, b) => a.start - b.start);
      if (!notes.length) throw new Error("No note events found in this MIDI.");
      const min = Math.min(...notes.map((note) => note.note));
      const max = Math.max(...notes.map((note) => note.note));
      noteRange = { min: Math.max(0, min - 3), max: Math.min(127, max + 3) };
      duration = Math.max(...notes.map((note) => note.end));
      currentTime = 0;
      playing = false;
      triggered = new Set();
      playButton.disabled = false;
      stopButton.disabled = false;
      drop.classList.add("hidden");
      meta.textContent = `${name} · ${notes.length} notes · ${duration.toFixed(1)}s · ${midiName(min)}-${midiName(max)}`;
      preloadSamples([...new Set(notes.slice(0, 160).map((note) => note.note))]);
      draw();
    }

    async function loadBuffer(buffer, name) {
      setNotes(parseMidi(buffer), name);
    }

    async function openFile(file) {
      if (!file) return;
      const lowerName = file.name.toLowerCase();
      const isMidi = lowerName.endsWith(".mid") || lowerName.endsWith(".midi") || file.type.includes("midi");
      if (!isMidi) {
        throw new Error("Please choose a .mid or .midi file.");
      }
      await loadBuffer(await file.arrayBuffer(), file.name);
    }

    async function loadFromUrl(url) {
      const response = await fetch(url);
      if (!response.ok) throw new Error("Could not load MIDI.");
      const buffer = await response.arrayBuffer();
      const name = decodeURIComponent(url.split("/").pop() || "generated.mid");
      await loadBuffer(buffer, name);
    }

    async function fetchSample(sourceNote) {
      const cached = sampleCache.get(sourceNote);
      if (cached) return cached;
      if (sampleMisses.has(sourceNote)) return null;
      if (!audioContext) return null;

      const promise = fetch(`${soundfontBase}/${soundfontName(sourceNote)}.mp3`)
        .then((response) => {
          if (!response.ok) throw new Error("Sample unavailable.");
          return response.arrayBuffer();
        })
        .then((buffer) => audioContext.decodeAudioData(buffer))
        .then((buffer) => {
          sampleCache.set(sourceNote, buffer);
          return buffer;
        });

      sampleCache.set(sourceNote, promise);
      try {
        return await promise;
      } catch {
        sampleCache.delete(sourceNote);
        sampleMisses.add(sourceNote);
        return null;
      }
    }

    async function loadPlayableSample(noteNumber) {
      const playable = sampleCache.get(`play:${noteNumber}`);
      if (playable) return playable;

      for (const sourceNote of nearestSampleNotes(noteNumber)) {
        const buffer = await fetchSample(sourceNote);
        if (!buffer) continue;
        const result = {
          buffer,
          playbackRate: Math.pow(2, (noteNumber - sourceNote) / 12)
        };
        sampleCache.set(`play:${noteNumber}`, result);
        return result;
      }

      return null;
    }

    async function preloadSamples(noteNumbers) {
      if (!audioContext) return;
      await Promise.all([...new Set(noteNumbers)].map((noteNumber) => loadPlayableSample(noteNumber)));
    }

    function trigger(note) {
      const sample = sampleCache.get(`play:${note.note}`);
      if (!sample || !(sample.buffer instanceof AudioBuffer)) return;

      const source = audioContext.createBufferSource();
      const gain = audioContext.createGain();
      const now = audioContext.currentTime;
      source.buffer = sample.buffer;
      source.playbackRate.value = sample.playbackRate;
      gain.gain.setValueAtTime(Math.max(0.04, note.velocity / 220), now);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + Math.min(2.4, Math.max(0.16, note.end - note.start + 0.25)));
      source.connect(gain);
      gain.connect(audioContext.destination);
      source.start(now);
      source.stop(now + Math.min(3, Math.max(0.2, note.end - note.start + 0.35)));
    }

    async function play() {
      if (!notes.length) return;
      audioContext ||= new AudioContext();
      await audioContext.resume();
      const label = meta.textContent;
      meta.textContent = `${label} · loading piano samples`;
      await preloadSamples(notes.map((note) => note.note));
      meta.textContent = label;
      playing = true;
      startTime = performance.now() / 1000 - currentTime;
      triggered = new Set();
    }

    function stop() {
      playing = false;
      currentTime = 0;
      triggered = new Set();
      draw();
    }

    function drawKeyboard(width, height, pianoY, pianoHeight, keyWidth) {
      ctx.fillStyle = "#f1f4ef";
      ctx.fillRect(0, pianoY, width, pianoHeight);
      const black = new Set([1, 3, 6, 8, 10]);
      for (let note = noteRange.min; note <= noteRange.max; note++) {
        const x = (note - noteRange.min) * keyWidth;
        const isBlack = black.has(note % 12);
        ctx.fillStyle = isBlack ? "#17201f" : "#f1f4ef";
        ctx.fillRect(x, pianoY, Math.max(1, keyWidth - 1), isBlack ? pianoHeight * 0.62 : pianoHeight);
        if (!isBlack) {
          ctx.strokeStyle = "#cad2cc";
          ctx.strokeRect(x, pianoY, keyWidth, pianoHeight);
        }
      }
    }

    function draw() {
      const width = canvas.clientWidth || 1;
      const height = canvas.clientHeight || 1;
      const pianoHeight = 92;
      const pianoY = height - pianoHeight;
      const count = noteRange.max - noteRange.min + 1;
      const keyWidth = width / count;
      const pxPerSecond = Math.max(92, (height - pianoHeight) / 4.5);

      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = "#101514";
      ctx.fillRect(0, 0, width, height);

      ctx.strokeStyle = "#1f2a28";
      ctx.lineWidth = 1;
      for (let note = noteRange.min; note <= noteRange.max; note++) {
        const x = Math.floor((note - noteRange.min) * keyWidth);
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, pianoY);
        ctx.stroke();
      }

      const time = playing ? performance.now() / 1000 - startTime : currentTime;
      currentTime = Math.min(time, duration);

      if (playing) {
        for (let i = 0; i < notes.length; i++) {
          const note = notes[i];
          if (note.start <= currentTime && note.end >= currentTime && !triggered.has(i)) {
            triggered.add(i);
            trigger(note);
          }
        }
      }

      for (const note of notes) {
        const x = (note.note - noteRange.min) * keyWidth + 1;
        const bottom = pianoY - (note.start - currentTime) * pxPerSecond;
        const top = bottom - Math.max(7, (note.end - note.start) * pxPerSecond);
        if (bottom < 0 || top > pianoY) continue;
        ctx.fillStyle = note.channel === 9 ? "#f2a65a" : "#58d3bd";
        ctx.fillRect(x, top, Math.max(2, keyWidth - 2), bottom - top);
      }

      drawKeyboard(width, height, pianoY, pianoHeight, keyWidth);

      ctx.fillStyle = "#ecf2ef";
      ctx.font = "13px ui-sans-serif, system-ui";
      ctx.fillText(`${currentTime.toFixed(1)} / ${duration.toFixed(1)}s`, 14, 24);

      if (playing && currentTime >= duration) {
        playing = false;
      }
      requestAnimationFrame(draw);
    }

    fileInput.addEventListener("change", async () => {
      try {
        await openFile(fileInput.files[0]);
      } catch (error) {
        meta.textContent = error.message;
      } finally {
        fileInput.value = "";
      }
    });

    fileLabel.addEventListener("click", () => {
      fileInput.click();
    });

    stage.addEventListener("dragover", (event) => {
      event.preventDefault();
    });

    stage.addEventListener("drop", async (event) => {
      event.preventDefault();
      const file = event.dataTransfer.files[0];
      try {
        await openFile(file);
      } catch (error) {
        meta.textContent = error.message;
      }
    });

    playButton.addEventListener("click", play);
    stopButton.addEventListener("click", stop);
    window.addEventListener("resize", resize);

    resize();
    const src = new URLSearchParams(location.search).get("src");
    if (src) {
      loadFromUrl(src).catch((error) => {
        meta.textContent = error.message;
      });
    } else {
      draw();
    }
  </script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def do_HEAD(self) -> None:
        path = urlparse(self.path).path
        if path not in {"/", "/player"}:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PAGE.encode("utf-8"))
            return

        if path == "/player":
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(PLAYER_PAGE.encode("utf-8"))
            return

        if path.startswith("/midi/"):
            midi_path = self.midi_path_from_url(path)
            if midi_path is None:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_file(midi_path)
            return

        if path == "/favicon.ico":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/convert":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        content_length = int(self.headers.get("Content-Length", "0"))
        if content_length <= 0 or content_length > MAX_BODY_BYTES:
            self.send_error(HTTPStatus.BAD_REQUEST, "Invalid request body.")
            return

        body = self.rfile.read(content_length).decode("utf-8", errors="replace")
        data = parse_qs(body)
        url = data.get("url", [""])[0].strip()
        if not url:
            self.send_error(HTTPStatus.BAD_REQUEST, "URL is required.")
            return

        try:
            onset_threshold = self.float_field(data, "onset_threshold", 0.5)
            frame_threshold = self.float_field(data, "frame_threshold", 0.3)
            minimum_frequency = self.optional_float_field(data, "minimum_frequency")
            maximum_frequency = self.optional_float_field(data, "maximum_frequency")
        except ValueError as exc:
            self.send_error(HTTPStatus.BAD_REQUEST, str(exc))
            return

        try:
            midi_path = url_to_midi(
                url,
                outputs_dir=DEFAULT_OUTPUTS,
                onset_threshold=onset_threshold,
                frame_threshold=frame_threshold,
                minimum_frequency=minimum_frequency,
                maximum_frequency=maximum_frequency,
            )
        except Exception as exc:
            traceback.print_exc()
            self.send_response(HTTPStatus.INTERNAL_SERVER_ERROR)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(str(exc).encode("utf-8", errors="replace"))
            return

        download_url = self.midi_url(midi_path)
        self.send_json(
            {
                "filename": midi_path.name,
                "download_url": download_url,
                "player_url": f"/player?src={quote(download_url, safe='')}",
            }
        )

    def float_field(self, data: dict[str, list[str]], name: str, default: float) -> float:
        raw = data.get(name, [""])[0].strip()
        if not raw:
            return default
        value = float(raw)
        if name.endswith("threshold") and not 0 <= value <= 1:
            raise ValueError(f"{name.replace('_', ' ')} must be between 0 and 1.")
        return value

    def optional_float_field(self, data: dict[str, list[str]], name: str) -> float | None:
        raw = data.get(name, [""])[0].strip()
        if not raw:
            return None
        value = float(raw)
        if value <= 0:
            raise ValueError(f"{name.replace('_', ' ')} must be positive.")
        return value

    def midi_path_from_url(self, path: str) -> Path | None:
        raw_relative = unquote(path.removeprefix("/midi/"))
        candidate = (DEFAULT_OUTPUTS / raw_relative).resolve()
        outputs_root = DEFAULT_OUTPUTS.resolve()

        try:
            candidate.relative_to(outputs_root)
        except ValueError:
            return None

        if candidate.suffix.lower() not in {".mid", ".midi"}:
            return None

        return candidate if candidate.is_file() else None

    def midi_url(self, path: Path) -> str:
        relative = path.resolve().relative_to(DEFAULT_OUTPUTS.resolve())
        return "/midi/" + "/".join(quote(part) for part in relative.parts)

    def send_json(self, payload: dict[str, str]) -> None:
        content = json.dumps(payload).encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def send_file(self, path: Path) -> None:
        content = path.read_bytes()
        content_type = mimetypes.guess_type(path.name)[0] or "audio/midi"

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Content-Disposition", f'attachment; filename="{html.escape(path.name)}"')
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}", flush=True)


def create_server() -> ThreadingHTTPServer:
    for port in range(DEFAULT_PORT, DEFAULT_PORT + 20):
        try:
            return ThreadingHTTPServer((HOST, port), Handler)
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE:
                raise

    raise SystemExit(f"No available local port found from {DEFAULT_PORT} to {DEFAULT_PORT + 19}.")


def main() -> int:
    server = create_server()
    host, port = server.server_address
    print(f"Serving on http://{host}:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
