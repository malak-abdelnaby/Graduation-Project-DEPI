"use client";

/**
 * Voice building blocks for live interviews and the companion (ADR-0010).
 *
 * useRecorder: records one spoken turn with MediaRecorder (Opus/WebM where supported),
 *   measures the input level for the avatar, and stops automatically after a stretch of
 *   silence once the user has spoken. Audio never leaves the browser until it is uploaded
 *   for transcription; nothing is stored on the device.
 * useSpeaker: speaks text with the browser's speech synthesis (OS voices, offline on most
 *   systems) and exposes a "mouth level" driven by word-boundary events for lip-sync.
 */
import { useCallback, useEffect, useRef, useState } from "react";

export type RecorderState = "idle" | "requesting" | "recording" | "stopping" | "denied" | "unsupported" | "error";

const SILENCE_RMS = 0.015; // below this the input counts as silence
const SILENCE_MS = 2600; // stop after this much silence once speech started
const MAX_MS = 5 * 60 * 1000;

function pickMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined") return undefined;
  for (const type of ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"]) {
    if (MediaRecorder.isTypeSupported?.(type)) return type;
  }
  return undefined;
}

export function voiceInputSupported(): boolean {
  return typeof window !== "undefined" && !!navigator.mediaDevices?.getUserMedia && typeof MediaRecorder !== "undefined";
}

export function useRecorder({ autoStop = true, onComplete }: { autoStop?: boolean; onComplete: (audio: Blob, durationMs: number) => void }) {
  const [state, setState] = useState<RecorderState>(() => (voiceInputSupported() ? "idle" : "unsupported"));
  const [level, setLevel] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const refs = useRef<{
    recorder?: MediaRecorder;
    stream?: MediaStream;
    context?: AudioContext;
    frame?: number;
    chunks: Blob[];
    started: number;
    lastVoice: number;
    spoke: boolean;
  }>({ chunks: [], started: 0, lastVoice: 0, spoke: false });
  const completeRef = useRef(onComplete);
  useEffect(() => {
    completeRef.current = onComplete;
  });

  const cleanup = useCallback(() => {
    const r = refs.current;
    if (r.frame) cancelAnimationFrame(r.frame);
    r.stream?.getTracks().forEach((t) => t.stop());
    r.context?.close().catch(() => undefined);
    r.frame = undefined;
    r.stream = undefined;
    r.context = undefined;
    setLevel(0);
  }, []);

  const stop = useCallback(() => {
    const r = refs.current;
    if (r.recorder && r.recorder.state === "recording") {
      setState("stopping");
      r.recorder.stop();
    }
  }, []);

  const start = useCallback(async () => {
    if (!voiceInputSupported()) {
      setState("unsupported");
      return;
    }
    setState("requesting");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    } catch (error) {
      setState(error instanceof DOMException && error.name === "NotAllowedError" ? "denied" : "error");
      return;
    }
    const r = refs.current;
    r.stream = stream;
    r.chunks = [];
    r.started = performance.now();
    r.lastVoice = r.started;
    r.spoke = false;
    const mimeType = pickMimeType();
    const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    r.recorder = recorder;
    recorder.ondataavailable = (e) => e.data.size && r.chunks.push(e.data);
    recorder.onstop = () => {
      const duration = performance.now() - r.started;
      const blob = new Blob(r.chunks, { type: recorder.mimeType || "audio/webm" });
      cleanup();
      setState("idle");
      if (blob.size > 0) completeRef.current(blob, duration);
    };
    // Level meter + silence detection
    try {
      const context = new AudioContext();
      r.context = context;
      const analyser = context.createAnalyser();
      analyser.fftSize = 1024;
      context.createMediaStreamSource(stream).connect(analyser);
      const data = new Float32Array(analyser.fftSize);
      const tick = () => {
        analyser.getFloatTimeDomainData(data);
        let sum = 0;
        for (const v of data) sum += v * v;
        const rms = Math.sqrt(sum / data.length);
        const now = performance.now();
        setLevel(Math.min(1, rms * 8));
        setElapsed(now - r.started);
        if (rms > SILENCE_RMS) {
          r.lastVoice = now;
          r.spoke = true;
        }
        if ((autoStop && r.spoke && now - r.lastVoice > SILENCE_MS) || now - r.started > MAX_MS) {
          stop();
          return;
        }
        r.frame = requestAnimationFrame(tick);
      };
      r.frame = requestAnimationFrame(tick);
    } catch {
      // No level meter (e.g. AudioContext blocked); recording still works with the Stop button.
    }
    recorder.start(250);
    setState("recording");
  }, [autoStop, cleanup, stop]);

  useEffect(() => {
    const r = refs.current;
    return () => {
      if (r.recorder?.state === "recording") r.recorder.stop();
      cleanup();
    };
  }, [cleanup]);

  return { state, level, elapsed, start, stop };
}

// ---------- speech synthesis ----------

const LANG_TAGS: Record<string, string[]> = { en: ["en-US", "en-GB", "en"], ar: ["ar-SA", "ar-EG", "ar"], "ar-EG": ["ar-EG", "ar-SA", "ar"] };

export function voicesFor(language: string, voices: SpeechSynthesisVoice[]): SpeechSynthesisVoice[] {
  const tags = LANG_TAGS[language] ?? [language];
  const lower = tags.map((t) => t.toLowerCase());
  return voices.filter((v) => lower.some((t) => v.lang.toLowerCase().startsWith(t)));
}

export function useVoices(): SpeechSynthesisVoice[] {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  useEffect(() => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return;
    const load = () => setVoices(window.speechSynthesis.getVoices());
    load();
    window.speechSynthesis.addEventListener?.("voiceschanged", load);
    return () => window.speechSynthesis.removeEventListener?.("voiceschanged", load);
  }, []);
  return voices;
}

export function useSpeaker() {
  const [speaking, setSpeaking] = useState(false);
  const [level, setLevel] = useState(0);
  const decay = useRef<number | undefined>(undefined);

  const cancel = useCallback(() => {
    if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.cancel();
    setSpeaking(false);
    setLevel(0);
  }, []);

  const speak = useCallback(
    (text: string, opts: { language: string; voiceURI?: string; rate?: number; onEnd?: () => void }) => {
      if (typeof window === "undefined" || !("speechSynthesis" in window) || !text.trim()) {
        opts.onEnd?.();
        return false;
      }
      const synth = window.speechSynthesis;
      synth.cancel();
      const utterance = new SpeechSynthesisUtterance(text);
      const candidates = voicesFor(opts.language, synth.getVoices());
      const voice = candidates.find((v) => v.voiceURI === opts.voiceURI) ?? candidates[0];
      if (voice) utterance.voice = voice;
      utterance.lang = voice?.lang ?? (LANG_TAGS[opts.language]?.[0] || opts.language);
      utterance.rate = opts.rate ?? 1;
      utterance.onstart = () => setSpeaking(true);
      utterance.onboundary = () => {
        // Word boundaries drive the avatar's mouth (no access to the audio stream itself).
        setLevel(0.55 + Math.random() * 0.45);
        window.clearTimeout(decay.current);
        decay.current = window.setTimeout(() => setLevel(0.15), 140);
      };
      const done = () => {
        setSpeaking(false);
        setLevel(0);
        opts.onEnd?.();
      };
      utterance.onend = done;
      utterance.onerror = done;
      synth.speak(utterance);
      return true;
    },
    [],
  );

  useEffect(() => () => cancel(), [cancel]);
  return { speak, cancel, speaking, level };
}
