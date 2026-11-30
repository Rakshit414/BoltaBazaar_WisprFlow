import { AppLanguage } from "../i18n";

interface SpeechRecognitionEventLike extends Event {
  results: SpeechRecognitionResultList;
}

interface SpeechRecognitionErrorEventLike extends Event {
  error: string;
}

interface SpeechRecognitionInstance extends EventTarget {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
}

type SpeechRecognitionConstructor = new () => SpeechRecognitionInstance;

let activeUtterance: SpeechSynthesisUtterance | null = null;

function getSpeechRecognitionCtor(): SpeechRecognitionConstructor | null {
  const w = window as unknown as {
    SpeechRecognition?: SpeechRecognitionConstructor;
    webkitSpeechRecognition?: SpeechRecognitionConstructor;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

export function isBrowserSpeechSupported(): boolean {
  return getSpeechRecognitionCtor() !== null;
}

export function speechLangTag(lang: AppLanguage): string {
  if (lang === "mr") return "mr-IN";
  if (lang === "en") return "en-IN";
  return "hi-IN";
}

export interface SpeechSessionHandle {
  stop: () => void;
}

export type SpeechRecognitionErrorCode =
  | "not-allowed"
  | "unsupported"
  | "audio"
  | "speech-network"
  | "timeout"
  | "unknown";

export function startBrowserSpeechRecognition(opts: {
  language: AppLanguage;
  timeoutMs?: number;
  onInterim: (text: string) => void;
  onFinal: (text: string) => void;
  onError: (code: SpeechRecognitionErrorCode) => void;
  onEnd: () => void;
}): SpeechSessionHandle {
  const Ctor = getSpeechRecognitionCtor();
  if (!Ctor) {
    opts.onError("unsupported");
    return { stop: () => {} };
  }

  const recognition = new Ctor();
  recognition.lang = speechLangTag(opts.language);
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.maxAlternatives = 1;

  let finalized = false;
  let cancelled = false;
  let timedOut = false;

  const timeoutHandle = window.setTimeout(() => {
    if (finalized || cancelled) return;
    timedOut = true;
    try {
      recognition.abort();
    } catch {
      // ignore abort errors
    }
    opts.onError("timeout");
  }, opts.timeoutMs ?? 10000);

  const clearSafetyTimer = () => {
    window.clearTimeout(timeoutHandle);
  };

  recognition.onresult = (event) => {
    if (cancelled || timedOut || finalized) return;
    let interim = "";
    let finalText = "";
    for (let i = 0; i < event.results.length; i += 1) {
      const result = event.results[i];
      const text = result[0]?.transcript || "";
      if (result.isFinal) {
        finalText = `${finalText} ${text}`.trim();
      } else {
        interim = `${interim} ${text}`.trim();
      }
    }
    if (interim) {
      opts.onInterim(interim);
    }
    if (finalText) {
      finalized = true;
      clearSafetyTimer();
      opts.onFinal(finalText);
    }
  };

  recognition.onerror = (event) => {
    clearSafetyTimer();
    if (cancelled || timedOut || event.error === "aborted") {
      return;
    }
    if (event.error === "not-allowed" || event.error === "service-not-allowed") {
      opts.onError("not-allowed");
    } else if (event.error === "no-speech" || event.error === "audio-capture") {
      opts.onError("audio");
    } else if (event.error === "network") {
      opts.onError("speech-network");
    } else {
      opts.onError("unknown");
    }
  };

  recognition.onend = () => {
    clearSafetyTimer();
    if (!finalized && !cancelled && !timedOut) {
      opts.onEnd();
    }
  };

  try {
    recognition.start();
  } catch {
    clearSafetyTimer();
    opts.onError("audio");
    return { stop: () => {} };
  }

  return {
    stop: () => {
      cancelled = true;
      clearSafetyTimer();
      try {
        recognition.stop();
      } catch {
        // ignore stop errors when already stopped
      }
    },
  };
}

export function stopSpeaking(): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window)) {
    return;
  }
  if (activeUtterance) {
    activeUtterance.onend = null;
    activeUtterance.onerror = null;
    activeUtterance = null;
  }
  try {
    window.speechSynthesis.cancel();
  } catch {
    // ignore speech cancel errors
  }
}

export function speakText(
  text: string,
  lang: "hi" | "mr" | "en" | "mixed",
  onEnd?: () => void
): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window) || !text.trim()) {
    onEnd?.();
    return;
  }
  try {
    stopSpeaking();
    const utterance = new SpeechSynthesisUtterance(text);
    const targetLang = lang === "mixed" ? "hi-IN" : speechLangTag(lang);
    utterance.lang = targetLang;
    const voices = window.speechSynthesis.getVoices();
    const matched = voices.find((v) =>
      v.lang.toLowerCase().startsWith(targetLang.slice(0, 2).toLowerCase())
    );
    if (matched) {
      utterance.voice = matched;
    }
    utterance.rate = 0.95;
    activeUtterance = utterance;
    if (onEnd) {
      let called = false;
      const done = () => {
        if (activeUtterance === utterance) {
          activeUtterance = null;
        }
        if (!called) {
          called = true;
          onEnd();
        }
      };
      utterance.onend = done;
      utterance.onerror = done;
    }
    window.speechSynthesis.speak(utterance);
  } catch {
    onEnd?.();
  }
}

export function interpretVoiceConfirmation(text: string): "confirm" | "reject" | "unknown" {
  const cleaned = text.trim().toLowerCase().replace(/[.,!?;:"'()]/g, " ");
  if (!cleaned.trim()) return "unknown";

  const tokens = cleaned.split(/\s+/).filter(Boolean);
  const normalized = tokens.join(" ");

  const rejectPhrases = new Set([
    "nahi",
    "na",
    "nai",
    "no",
    "galat",
    "galat hai",
    "cancel",
    "radd",
    "chook",
    "nako",
    "नहीं",
    "नाही",
    "गलत",
    "चूक",
  ]);
  const confirmPhrases = new Set([
    "haan",
    "ha",
    "han",
    "hanji",
    "haanji",
    "yes",
    "sahi",
    "sahi hai",
    "theek",
    "theek hai",
    "thik",
    "thik hai",
    "barobar",
    "ho",
    "ok",
    "okay",
    "हाँ",
    "हां",
    "सही",
    "सही है",
    "हो",
    "बरोबर",
  ]);

  if (rejectPhrases.has(normalized) || tokens.some((t) => rejectPhrases.has(t))) {
    return "reject";
  }
  if (confirmPhrases.has(normalized) || tokens.some((t) => confirmPhrases.has(t))) {
    return "confirm";
  }
  return "unknown";
}

export const DEMO_FALLBACK_UTTERANCES = [
  "Sharma ji ne 500 rupaye udhaar liye.",
  "Gupta ji ne 300 rupaye diye.",
  "Gupta ji ko 500 ka maal diya aur unhone 200 diye.",
  "Verma ji ko derh sau ka samaan udhaar diya.",
  "Sharma ji ka kitna baaki hai?",
  "500 nahi, 50 rupaye the.",
  "Ruko, pichla transaction hata do.",
  "Aaj ka hisaab batao",
];
