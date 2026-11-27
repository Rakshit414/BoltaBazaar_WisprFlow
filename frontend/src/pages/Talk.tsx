import React, { useEffect, useRef, useState } from "react";
import { DraftCard } from "../components/DraftCard";
import { ErrorMessage } from "../components/ErrorMessage";
import { MicButton } from "../components/MicButton";
import { AppLanguage, UIStrings } from "../i18n";
import {
  ApiRequestError,
  confirmTransaction,
  ConfirmTransactionPayload,
  ConfirmTransactionResponse,
  CustomerCandidate,
  parseVoiceTranscript,
  VoiceDraftResponse,
} from "../services/api";
import {
  DEMO_FALLBACK_UTTERANCES,
  interpretVoiceConfirmation,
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
  const [isSaving, setIsSaving] = useState(false);
  const [isVoiceConfirmListening, setIsVoiceConfirmListening] = useState(false);

  const [transcript, setTranscript] = useState("");
  const [draft, setDraft] = useState<VoiceDraftResponse | null>(null);
  const [selectedCustomer, setSelectedCustomer] = useState<CustomerCandidate | null>(null);
  const [savedResult, setSavedResult] = useState<ConfirmTransactionResponse | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const mainSessionRef = useRef<SpeechSessionHandle | null>(null);
  const confirmSessionRef = useRef<SpeechSessionHandle | null>(null);
  const micSupported = isBrowserSpeechSupported();

  useEffect(() => {
    return () => {
      mainSessionRef.current?.stop();
      confirmSessionRef.current?.stop();
    };
  }, []);

  function stopConfirmListener() {
    confirmSessionRef.current?.stop();
    confirmSessionRef.current = null;
    setIsVoiceConfirmListening(false);
  }

  function startVoiceConfirmListener(
    activeDraft: VoiceDraftResponse,
    activeRawTranscript: string,
    chosenCustomer: CustomerCandidate | null
  ) {
    if (!micSupported) return;
    stopConfirmListener();
    setIsVoiceConfirmListening(true);

    confirmSessionRef.current = startBrowserSpeechRecognition({
      language,
      onInterim: () => {},
      onFinal: (spokenReply) => {
        setIsVoiceConfirmListening(false);
        const decision = interpretVoiceConfirmation(spokenReply);
        if (decision === "confirm") {
          void handleConfirm(activeDraft, activeRawTranscript, chosenCustomer);
        } else if (decision === "reject") {
          handleReject();
        }
      },
      onError: () => {
        setIsVoiceConfirmListening(false);
      },
      onEnd: () => {
        setIsVoiceConfirmListening(false);
      },
    });
  }

  async function submitTranscript(text: string) {
    const cleaned = text.trim();
    if (!cleaned) return;

    stopConfirmListener();
    setTranscript(cleaned);
    setErrorMessage(null);
    setStatusMessage(null);
    setSavedResult(null);
    setSelectedCustomer(null);
    setIsProcessing(true);

    try {
      const result = await parseVoiceTranscript(cleaned, language);
      setDraft(result);

      const canListenConfirm =
        result.requires_confirmation && !result.disambiguation_required && micSupported;

      speakText(result.readback_text, result.extraction.language_detected, () => {
        if (canListenConfirm) {
          startVoiceConfirmListener(result, cleaned, null);
        }
      });
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage(strings.networkError);
      }
    } finally {
      setIsProcessing(false);
    }
  }

  async function handleConfirm(
    activeDraft: VoiceDraftResponse | null = draft,
    rawText: string = transcript,
    chosenCustomer: CustomerCandidate | null = selectedCustomer
  ) {
    if (!activeDraft || isSaving) return;

    stopConfirmListener();
    const intent = activeDraft.extraction.intent;
    if (
      intent !== "CREDIT_GIVEN" &&
      intent !== "PAYMENT_RECEIVED" &&
      intent !== "CASH_SALE" &&
      intent !== "CORRECTION" &&
      intent !== "UNDO"
    ) {
      return;
    }

    const payload: ConfirmTransactionPayload = {
      intent,
      raw_transcript: rawText,
      customer_name:
        chosenCustomer?.name ||
        activeDraft.matched_customer?.name ||
        activeDraft.extraction.customer_name,
      selected_customer_id:
        chosenCustomer?.id || activeDraft.matched_customer?.id || null,
      amount: activeDraft.extraction.amount,
      target_transaction_id: activeDraft.target_transaction?.id || null,
      idempotency_key: activeDraft.draft_id,
      language,
    };

    setIsSaving(true);
    setErrorMessage(null);

    try {
      const res = await confirmTransaction(payload);
      setDraft(null);
      setSelectedCustomer(null);
      setSavedResult(res);
      speakText(res.spoken_confirmation, language);
    } catch (err) {
      if (err instanceof ApiRequestError && err.status === 409 && err.candidates?.length) {
        setDraft({
          ...activeDraft,
          disambiguation_required: true,
          customer_candidates: err.candidates,
          requires_confirmation: false,
          readback_text: err.message,
        });
        setErrorMessage(null);
      } else if (err instanceof ApiRequestError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage(strings.networkError);
      }
    } finally {
      setIsSaving(false);
    }
  }

  function handleReject() {
    stopConfirmListener();
    setDraft(null);
    setSelectedCustomer(null);
    setStatusMessage(strings.draftCleared);
  }

  function handleSelectCandidate(candidate: CustomerCandidate) {
    if (!draft) return;
    setSelectedCustomer(candidate);
    const updatedReadback = `${candidate.name}, ${draft.formatted_amount || ""} ${
      draft.extraction.transaction_type === "PAYMENT_RECEIVED" ? "jama" : "udhaar"
    }. Sahi hai?`;
    const updatedDraft: VoiceDraftResponse = {
      ...draft,
      disambiguation_required: false,
      requires_confirmation: true,
      readback_text: updatedReadback,
    };
    setDraft(updatedDraft);

    speakText(updatedReadback, draft.extraction.language_detected, () => {
      if (micSupported) {
        startVoiceConfirmListener(updatedDraft, transcript, candidate);
      }
    });
  }

  function handleMicClick() {
    stopConfirmListener();
    if (isListening) {
      mainSessionRef.current?.stop();
      setIsListening(false);
      return;
    }

    if (!micSupported) {
      setErrorMessage(strings.micUnsupported);
      return;
    }

    setErrorMessage(null);
    setStatusMessage(null);
    setSavedResult(null);
    setDraft(null);
    setSelectedCustomer(null);
    setIsListening(true);

    mainSessionRef.current = startBrowserSpeechRecognition({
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
          isProcessing={isProcessing || isSaving}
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
        <div className="w-full rounded-2xl border-2 border-amber-700 bg-amber-100 p-4 text-lg font-bold text-slate-950">
          {statusMessage}
        </div>
      )}

      {savedResult && (
        <section
          aria-label={strings.savedTitle}
          className="w-full rounded-2xl border-2 border-emerald-800 bg-emerald-50 p-5 shadow-md"
        >
          <p className="text-sm font-extrabold uppercase tracking-wide text-emerald-900">
            ✓ {strings.savedTitle}
          </p>
          {savedResult.customer_name && (
            <p className="mt-1 text-2xl font-black text-slate-950">
              {savedResult.customer_name}
            </p>
          )}
          <p className="mt-1 text-3xl font-black text-emerald-800">
            {savedResult.formatted_amount}
          </p>
          {savedResult.formatted_balance && (
            <p className="mt-2 rounded-xl bg-white px-4 py-2 text-xl font-extrabold text-slate-950">
              {strings.updatedBalanceLabel} {savedResult.formatted_balance}
            </p>
          )}
          <p className="mt-2 text-base font-semibold text-emerald-950">
            {savedResult.spoken_confirmation}
          </p>
        </section>
      )}

      {draft && (
        <DraftCard
          draft={draft}
          strings={strings}
          isSaving={isSaving}
          isVoiceConfirmListening={isVoiceConfirmListening}
          selectedCustomer={selectedCustomer}
          onSelectCandidate={handleSelectCandidate}
          onStartVoiceConfirm={() =>
            startVoiceConfirmListener(draft, transcript, selectedCustomer)
          }
          onConfirm={() => void handleConfirm()}
          onReject={handleReject}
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
              disabled={isProcessing || isListening || isSaving}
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
