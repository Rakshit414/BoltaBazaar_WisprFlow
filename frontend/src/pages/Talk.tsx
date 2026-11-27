import React, { useRef, useState } from "react";
import { DraftCard } from "../components/DraftCard";
import { ErrorMessage } from "../components/ErrorMessage";
import { MicButton } from "../components/MicButton";
import { AppLanguage, UIStrings } from "../i18n";
import { parseVoiceTranscript, VoiceDraftResponse } from "../services/api";
import {
  DEMO_FALLBACK_UTTERANCES,
  isBrowserSpeechSupported,
  speakText,
  SpeechSessionHandle,
  startBrowserSpeechRecognition,
} from "../services/voice";

interface TalkProps {
  language: AppLanguage;
  strings: UIStrings;
}

export const Talk: React.FC<TalkProps> = ({ language, strings }) => {
  const [isListening, setIsListening] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [draft, setDraft] = useState<VoiceDraftResponse | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const sessionRef = useRef<SpeechSessionHandle | null>(null);
  const micSupported = isBrowserSpeechSupported();

  async function submitTranscript(text: string) {
    const cleaned = text.trim();
    if (!cleaned) return;

    setTranscript(cleaned);
    setErrorMessage(null);
    setStatusMessage(null);
    setIsProcessing(true);

    try {
      const result = await parseVoiceTranscript(cleaned, language);
      setDraft(result);
      speakText(result.readback_text, result.extraction.language_detected);
    } catch {
      setErrorMessage(strings.networkError);
    } finally {
      setIsProcessing(false);
    }
  }

  function handleMicClick() {
    if (isListening) {
      sessionRef.current?.stop();
      setIsListening(false);
      return;
    }

    if (!micSupported) {
      setErrorMessage(strings.micUnsupported);
      return;
    }

    setErrorMessage(null);
    setStatusMessage(null);
    setDraft(null);
    setIsListening(true);

    sessionRef.current = startBrowserSpeechRecognition({
      language,
      onInterim: (interim) => {
        setTranscript(interim);
      },
      onFinal: (finalText) => {
        setIsListening(false);
        void submitTranscript(finalText);
      },
      onError: (code) => {
        setIsListening(false);
        if (code === "not-allowed") {
          setErrorMessage(strings.micPermissionDenied);
        } else if (code === "unsupported") {
          setErrorMessage(strings.micUnsupported);
        } else {
          setErrorMessage(strings.networkError);
        }
      },
      onEnd: () => {
        setIsListening(false);
      },
    });
  }

  const micLabel = isListening
    ? strings.tapToStop
    : isProcessing
      ? strings.processing
      : strings.tapToSpeak;

  return (
    <div className="flex flex-col items-center gap-5">
      <div className="pt-2">
        <MicButton
          isListening={isListening}
          isProcessing={isProcessing}
          label={micLabel}
          onClick={handleMicClick}
        />
      </div>

      {isListening && (
        <p className="rounded-full bg-red-100 px-4 py-1 text-base font-bold text-red-900">
          {strings.listening}
        </p>
      )}

      {transcript && (
        <div className="w-full rounded-2xl border-2 border-slate-300 bg-white p-4 shadow-sm">
          <p className="text-xs font-bold uppercase tracking-wide text-slate-600">
            {strings.youSaid}
          </p>
          <p className="mt-1 text-xl font-bold text-slate-950">{transcript}</p>
        </div>
      )}

      {errorMessage && (
        <ErrorMessage
          message={errorMessage}
          retryLabel={transcript ? strings.tryAgain : undefined}
          onRetry={transcript ? () => void submitTranscript(transcript) : undefined}
        />
      )}

      {statusMessage && (
        <div className="w-full rounded-2xl border-2 border-emerald-700 bg-emerald-50 p-4 text-lg font-bold text-emerald-950">
          {statusMessage}
        </div>
      )}

      {draft && (
        <DraftCard
          draft={draft}
          strings={strings}
          onConfirm={() => {
            setStatusMessage(strings.day1ConfirmNote);
          }}
          onReject={() => {
            setDraft(null);
            setStatusMessage(strings.draftCleared);
          }}
        />
      )}

      <section
        aria-label={strings.fallbackHeader}
        className="mt-2 w-full rounded-2xl border border-slate-300 bg-white/80 p-4"
      >
        <p className="mb-2 text-sm font-bold text-slate-700">
          {strings.fallbackHeader}
        </p>
        <div className="flex flex-col gap-2">
          {DEMO_FALLBACK_UTTERANCES.map((phrase) => (
            <button
              key={phrase}
              type="button"
              disabled={isProcessing || isListening}
              onClick={() => void submitTranscript(phrase)}
              className="min-h-[44px] rounded-xl border border-slate-400 bg-amber-50 px-3 py-2 text-left text-base font-semibold text-slate-900 hover:bg-amber-100 disabled:opacity-50"
            >
              “{phrase}”
            </button>
          ))}
        </div>
      </section>
    </div>
  );
};
