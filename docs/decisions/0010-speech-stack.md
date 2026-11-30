# 0010. Speech: faster-whisper for STT, pluggable TTS (browser voices or Piper), turn-based transport

- **Status:** Accepted
- **Date:** 2026-11-22

## Context
Voice interviews and the voice companion need speech-to-text in English, Modern Standard Arabic and Egyptian Arabic (often mixed with English technical terms), and an interviewer voice. Everything should be open-source and self-hostable, and must work through the existing Next.js proxy and cookie auth.

## Options considered
- **STT:** Vosk (light, weak Arabic, no code-switching); whisper.cpp (fast, a C++ binary to manage); OpenAI Whisper (PyTorch, slow on CPU); **faster-whisper** (MIT, CTranslate2, int8 on CPU, same Whisper weights, segment timestamps for pause metrics).
- **TTS:** Coqui XTTS (CPML licence, non-commercial); Piper (fast, offline; its maintained fork is GPL-3.0); **browser Web Speech synthesis** (OS voices, zero install, Arabic voices on Windows/macOS/Android).
- **Transport:** WebRTC (complex, needs TURN in real deployments); WebSockets with streaming partials (more infrastructure, proxy changes); **turn-based HTTP** (record a turn, upload, transcribe).

## Decision
- STT: faster-whisper behind a `SpeechToText` interface; multilingual `small` model (MIT, pinned revision) baked into the image. `STT_MODEL` selects `base` (faster) or larger models (better Egyptian Arabic, slower). The interview language is passed as a hint, and an initial prompt with technical vocabulary keeps English terms in Latin script during Arabic answers. Audio is decoded in memory and **discarded after transcription**; it is never written to disk or the database (only the transcript the user submits, and the measured audio observations, are kept).
- TTS: `TTS_PROVIDER=browser` (default: the client speaks with `speechSynthesis`) or `piper` (the backend runs a separately installed Piper binary as a subprocess, so no GPL code is linked into Intervo).
- Transport: turn-based HTTP with client-side silence detection; the transcript is shown and editable before it is submitted.

## Consequences
- Latency per turn ≈ transcription (CPU `small`: a few seconds for a 30 s answer) + interviewer turn (≈4 s warm LLM) + speech start. Acceptable for an interview cadence; streaming is a documented future improvement.
- Egyptian Arabic accuracy with `small` is moderate; the editable transcript mitigates it.
- Browser TTS quality depends on the installed OS voices; the UI says when no voice exists for the chosen language.
