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

export function startBrowserSpeechRecognition(opts: {
  language: AppLanguage;
  onInterim: (text: string) => void;
  onFinal: (text: string) => void;
  onError: (code: "not-allowed" | "unsupported" | "audio" | "unknown") => void;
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

  recognition.onresult = (event) => {
    let interim = "";
    let finalText = "";
    for (let i = 0; i < event.results.length; i += 1) {
      const result = event.results[i];
      const text = result[0]?.transcript || "";
      if (result.isFinal) {
        finalText += text;
      } else {
        interim += text;
      }
    }
    if (interim.trim()) {
      opts.onInterim(interim.trim());
    }
    if (finalText.trim()) {
      finalized = true;
      opts.onFinal(finalText.trim());
    }
  };

  recognition.onerror = (event) => {
    if (event.error === "not-allowed" || event.error === "service-not-allowed") {
      opts.onError("not-allowed");
    } else if (event.error === "no-speech" || event.error === "audio-capture") {
      opts.onError("audio");
    } else {
      opts.onError("unknown");
    }
  };

  recognition.onend = () => {
    if (!finalized) {
      opts.onEnd();
    }
  };

  recognition.start();
  return {
    stop: () => {
      try {
        recognition.stop();
      } catch {
        // ignore stop errors when already stopped
      }
    },
  };
}

export function speakText(text: string, lang: "hi" | "mr" | "en" | "mixed"): void {
  if (typeof window === "undefined" || !("speechSynthesis" in window) || !text.trim()) {
    return;
  }
  try {
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    const targetLang = lang === "mixed" ? "hi-IN" : speechLangTag(lang);
    utterance.lang = targetLang;
    const voices = window.speechSynthesis.getVoices();
    const matched = voices.find((v) => v.lang.toLowerCase().startsWith(targetLang.slice(0, 2).toLowerCase()));
    if (matched) {
      utterance.voice = matched;
    }
    utterance.rate = 0.95;
    window.speechSynthesis.speak(utterance);
  } catch {
    // Visual draft card and readback banner always remain visible as fallback
  }
}

export const DEMO_FALLBACK_UTTERANCES = [
  "Sharma ji ne 500 udhaar liye.",
  "Gupta ji ne 300 rupaye diye.",
  "Verma ji ko derh sau ka samaan udhaar diya.",
  "Sharma ji ka kitna baaki hai?",
];
