"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

interface SpeechAlternative {
  transcript: string;
}

interface SpeechResult {
  isFinal: boolean;
  0: SpeechAlternative;
}

interface SpeechEvent {
  resultIndex: number;
  results: ArrayLike<SpeechResult>;
}

export interface SpeechRecognizer {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechEvent) => void) | null;
  onend: (() => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  start(): void;
  stop(): void;
}

type RecognizerClass = new () => SpeechRecognizer;

const DICTATION_LANGUAGE = "en-US";

export type DictationProblem = "blocked" | "silent" | "no_microphone" | "stopped";

const PROBLEMS: Record<string, DictationProblem> = {
  "not-allowed": "blocked",
  "service-not-allowed": "blocked",
  "no-speech": "silent",
  "audio-capture": "no_microphone",
};

export function recognizerClass(): RecognizerClass | null {
  if (typeof window === "undefined") return null;
  const found = window as unknown as { SpeechRecognition?: RecognizerClass; webkitSpeechRecognition?: RecognizerClass };
  return found.SpeechRecognition ?? found.webkitSpeechRecognition ?? null;
}

const noChange = () => () => undefined;

export interface Dictation {
  supported: boolean;
  listening: boolean;
  problem: DictationProblem | null;
  toggle: () => void;
}

function heard(event: SpeechEvent): string {
  const words: string[] = [];
  for (let index = event.resultIndex; index < event.results.length; index += 1) {
    const result = event.results[index];
    const first = result?.[0];
    if (result?.isFinal && first) words.push(first.transcript.trim());
  }
  return words.filter(Boolean).join(" ");
}

export function useDictation(onWords: (words: string) => void): Dictation {
  const supported = useSyncExternalStore(noChange, () => recognizerClass() !== null, () => false);
  const [listening, setListening] = useState(false);
  const [problem, setProblem] = useState<DictationProblem | null>(null);
  const recognizer = useRef<SpeechRecognizer | null>(null);

  useEffect(() => () => recognizer.current?.stop(), []);

  function start(): void {
    const Recognizer = recognizerClass();
    if (!Recognizer) return;
    const next = new Recognizer();
    next.continuous = true;
    next.interimResults = false;
    next.lang = DICTATION_LANGUAGE;
    next.onresult = (event) => {
      const words = heard(event);
      if (words) onWords(words);
    };
    next.onend = () => setListening(false);
    next.onerror = (event) => {
      setListening(false);
      if (event.error !== "aborted") setProblem(PROBLEMS[event.error] ?? "stopped");
    };
    recognizer.current = next;
    setProblem(null);
    next.start();
    setListening(true);
  }

  function toggle(): void {
    if (listening) {
      recognizer.current?.stop();
      setListening(false);
      return;
    }
    start();
  }

  return { supported, listening, problem, toggle };
}
