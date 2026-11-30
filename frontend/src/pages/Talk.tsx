import React, { useEffect, useRef, useState } from "react";
import { DraftCard } from "../components/DraftCard";
import { ErrorMessage } from "../components/ErrorMessage";
import { MicButton } from "../components/MicButton";
import { MicCalibration } from "../components/MicCalibration";
import { AppLanguage, UIStrings } from "../i18n";
import {
  ApiRequestError,
  ClarificationContext,
  confirmTransaction,
  ConfirmTransactionPayload,
  ConfirmTransactionResponse,
  CustomerCandidate,
  parseVoiceTranscript,
  TargetTransactionPreview,
  VoiceDraftResponse,
} from "../services/api";
import {
  DEMO_FALLBACK_UTTERANCES,
  interpretVoiceConfirmation,
  isBrowserSpeechSupported,
  speakText,
  SpeechRecognitionErrorCode,
  SpeechSessionHandle,
  startBrowserSpeechRecognition,
  stopSpeaking,
} from "../services/voice";

const MIC_CHECK_STORAGE_KEY = "bolta_mic_check_done";

interface TalkProps {
  language: AppLanguage;
  strings: UIStrings;
}

function buildLocalizedConfirmReadback(
  lang: AppLanguage,
  name: string,
  formattedAmount: string,
  txType: string | null,
  intent: string
): string {
  if (intent === "UNDO") {
    if (lang === "en") return `Remove ${name}'s transaction. Is this right?`;
    if (lang === "mr") return `${name} yanchi nond radda karaychi aahe. Barobar aahe ka?`;
    return `${name} ka transaction hatana hai. Sahi hai?`;
  }
  if (intent === "CORRECTION") {
    if (lang === "en") return `Update ${name}'s entry to ${formattedAmount}. Is this right?`;
    if (lang === "mr") return `${name} chi nond badlun ${formattedAmount} karaychi. Barobar aahe ka?`;
    return `${name} ki entry badal kar ${formattedAmount} karna hai. Sahi hai?`;
  }
  if (txType === "PAYMENT_RECEIVED") {
    if (lang === "en") return `${name}, ${formattedAmount} payment received. Is this right?`;
    if (lang === "mr") return `${name}, ${formattedAmount} jama. Barobar aahe ka?`;
    return `${name}, ${formattedAmount} jama. Sahi hai?`;
  }
  if (lang === "en") return `${name}, ${formattedAmount} credit. Is this right?`;
  if (lang === "mr") return `${name}, ${formattedAmount} udhar. Barobar aahe ka?`;
  return `${name}, ${formattedAmount} udhaar. Sahi hai?`;
}

export const Talk: React.FC<TalkProps> = ({ language, strings }) => {
  const [isListening, setIsListening] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isVoiceConfirmListening, setIsVoiceConfirmListening] = useState(false);

  const [transcript, setTranscript] = useState("");
  const [draft, setDraft] = useState<VoiceDraftResponse | null>(null);
  const [pendingClarification, setPendingClarification] =
    useState<ClarificationContext | null>(null);
  const [selectedCustomer, setSelectedCustomer] = useState<CustomerCandidate | null>(null);
  const [selectedTarget, setSelectedTarget] = useState<TargetTransactionPreview | null>(null);
  const [savedResult, setSavedResult] = useState<ConfirmTransactionResponse | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isMicPermissionError, setIsMicPermissionError] = useState(false);
  const [showMicCheck, setShowMicCheck] = useState<boolean>(() => {
    try {
      return (
        typeof window !== "undefined" &&
        window.localStorage.getItem(MIC_CHECK_STORAGE_KEY) !== "1"
      );
    } catch {
      return false;
    }
  });

  const mainSessionRef = useRef<SpeechSessionHandle | null>(null);
  const confirmSessionRef = useRef<SpeechSessionHandle | null>(null);
  const parseGenerationRef = useRef(0);
  const lastSpokenRef = useRef<{ text: string; at: number } | null>(null);
  const micSupported = isBrowserSpeechSupported();

  useEffect(() => {
    return () => {
      parseGenerationRef.current += 1;
      mainSessionRef.current?.stop();
      confirmSessionRef.current?.stop();
      stopSpeaking();
    };
  }, []);

  // Stop any active microphone session or TTS readback cleanly on language switch
  useEffect(() => {
    parseGenerationRef.current += 1;
    mainSessionRef.current?.stop();
    confirmSessionRef.current?.stop();
    stopSpeaking();
    setIsListening(false);
    setIsVoiceConfirmListening(false);
  }, [language]);

  function applySpeechError(code: SpeechRecognitionErrorCode) {
    if (code === "not-allowed") {
      setIsMicPermissionError(true);
      setErrorMessage(strings.micPermissionDenied);
    } else if (code === "unsupported") {
      setIsMicPermissionError(false);
      setErrorMessage(strings.micUnsupported);
    } else if (code === "speech-network") {
      setIsMicPermissionError(false);
      setErrorMessage(strings.speechNetworkError);
    } else if (code === "timeout") {
      setIsMicPermissionError(false);
      setErrorMessage(strings.recognitionTimeoutError);
    } else {
      setIsMicPermissionError(false);
      setErrorMessage(strings.noSpeechError);
    }
  }

  function dismissMicCheck() {
    try {
      window.localStorage.setItem(MIC_CHECK_STORAGE_KEY, "1");
    } catch {
      // ignore storage failures
    }
    setShowMicCheck(false);
  }

  function isDuplicateSpokenFinal(text: string): boolean {
    const normalized = text.trim().toLowerCase();
    if (!normalized) return true;
    const now = Date.now();
    const prev = lastSpokenRef.current;
    if (prev && prev.text === normalized && now - prev.at < 1500) {
      return true;
    }
    lastSpokenRef.current = { text: normalized, at: now };
    return false;
  }

  function stopConfirmListener() {
    confirmSessionRef.current?.stop();
    confirmSessionRef.current = null;
    setIsVoiceConfirmListening(false);
  }

  function startVoiceConfirmListener(
    activeDraft: VoiceDraftResponse,
    activeRawTranscript: string,
    chosenCustomer: CustomerCandidate | null,
    chosenTarget: TargetTransactionPreview | null,
    expectedGen: number
  ) {
    if (!micSupported || parseGenerationRef.current !== expectedGen) return;
    stopConfirmListener();
    setIsVoiceConfirmListening(true);

    confirmSessionRef.current = startBrowserSpeechRecognition({
      language,
      onInterim: () => {},
      onFinal: (spokenReply) => {
        setIsVoiceConfirmListening(false);
        if (parseGenerationRef.current !== expectedGen) return;
        const decision = interpretVoiceConfirmation(spokenReply);
        if (decision === "confirm") {
          void handleConfirm(activeDraft, activeRawTranscript, chosenCustomer, chosenTarget);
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

  function startClarificationAnswerListener(
    ctx: ClarificationContext,
    expectedGen: number
  ) {
    if (!micSupported || parseGenerationRef.current !== expectedGen) return;
    mainSessionRef.current?.stop();
    setIsListening(true);

    mainSessionRef.current = startBrowserSpeechRecognition({
      language,
      onInterim: (interim) => setTranscript(interim),
      onFinal: (replyText) => {
        setIsListening(false);
        if (parseGenerationRef.current !== expectedGen) return;
        if (isDuplicateSpokenFinal(replyText)) return;
        const decision = interpretVoiceConfirmation(replyText);
        if (decision === "reject") {
          handleReject();
          return;
        }
        void submitTranscript(replyText, null, ctx);
      },
      onError: (code) => {
        setIsListening(false);
        if (parseGenerationRef.current !== expectedGen) return;
        applySpeechError(code);
      },
      onEnd: () => {
        setIsListening(false);
      },
    });
  }

  async function submitTranscript(
    text: string,
    chosenCustomerId?: string | null,
    activeClarification: ClarificationContext | null = pendingClarification
  ) {
    const cleaned = text.trim();
    if (!cleaned) return;

    const gen = ++parseGenerationRef.current;
    stopConfirmListener();
    stopSpeaking();
    setTranscript(cleaned);
    setErrorMessage(null);
    setIsMicPermissionError(false);
    setStatusMessage(null);
    setSavedResult(null);
    if (!chosenCustomerId) {
      setSelectedCustomer(null);
    }
    setSelectedTarget(null);
    setIsProcessing(true);

    try {
      const result = await parseVoiceTranscript(
        cleaned,
        language,
        chosenCustomerId,
        chosenCustomerId ? null : activeClarification
      );
      if (parseGenerationRef.current !== gen) return;

      setDraft(result);
      setPendingClarification(result.pending_clarification);
      if (result.resolved_transcript) {
        setTranscript(result.resolved_transcript);
      }

      const canListenConfirm =
        result.requires_confirmation &&
        !result.disambiguation_required &&
        !result.target_disambiguation_required &&
        micSupported;

      const effectiveCustomer = result.matched_customer || selectedCustomer;
      speakText(result.readback_text, result.extraction.language_detected, () => {
        if (parseGenerationRef.current !== gen) return;
        if (result.pending_clarification && micSupported) {
          startClarificationAnswerListener(result.pending_clarification, gen);
        } else if (canListenConfirm) {
          startVoiceConfirmListener(
            result,
            result.resolved_transcript || cleaned,
            effectiveCustomer,
            result.target_transaction,
            gen
          );
        }
      });
    } catch (err) {
      if (parseGenerationRef.current !== gen) return;
      if (err instanceof ApiRequestError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage(strings.networkError);
      }
    } finally {
      if (parseGenerationRef.current === gen) {
        setIsProcessing(false);
      }
    }
  }

  async function handleConfirm(
    activeDraft: VoiceDraftResponse | null = draft,
    rawText: string = transcript,
    chosenCustomer: CustomerCandidate | null = selectedCustomer,
    chosenTarget: TargetTransactionPreview | null = selectedTarget
  ) {
    if (!activeDraft || isSaving) return;

    parseGenerationRef.current += 1;
    stopConfirmListener();
    stopSpeaking();

    const intent = activeDraft.extraction.intent;
    if (
      intent !== "CREDIT_GIVEN" &&
      intent !== "PAYMENT_RECEIVED" &&
      intent !== "CASH_SALE" &&
      intent !== "MIXED_TRANSACTION" &&
      intent !== "CORRECTION" &&
      intent !== "UNDO"
    ) {
      return;
    }

    const effectiveCustomer = chosenCustomer || activeDraft.matched_customer;
    const effectiveTarget = chosenTarget || activeDraft.target_transaction;

    const payload: ConfirmTransactionPayload = {
      intent,
      raw_transcript: activeDraft.resolved_transcript || rawText,
      customer_name:
        effectiveCustomer?.name || activeDraft.extraction.customer_name,
      selected_customer_id: effectiveCustomer?.id || null,
      amount: activeDraft.extraction.amount,
      mixed_actions:
        intent === "MIXED_TRANSACTION" && activeDraft.mixed_actions.length > 0
          ? activeDraft.mixed_actions.map((m) => ({
              transaction_type: m.transaction_type,
              amount: m.amount_paise / 100,
            }))
          : null,
      target_transaction_id: effectiveTarget?.id || null,
      idempotency_key: activeDraft.draft_id,
      language,
    };

    setIsSaving(true);
    setErrorMessage(null);

    try {
      const res = await confirmTransaction(payload);
      setDraft(null);
      setPendingClarification(null);
      setSelectedCustomer(null);
      setSelectedTarget(null);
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
      } else if (
        err instanceof ApiRequestError &&
        err.status === 409 &&
        err.targetCandidates?.length
      ) {
        setDraft({
          ...activeDraft,
          target_disambiguation_required: true,
          target_candidates: err.targetCandidates,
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
    parseGenerationRef.current += 1;
    stopConfirmListener();
    stopSpeaking();
    setDraft(null);
    setPendingClarification(null);
    setSelectedCustomer(null);
    setSelectedTarget(null);
    setStatusMessage(strings.draftCleared);
  }

  function handleSelectCandidate(candidate: CustomerCandidate) {
    if (!draft) return;
    setSelectedCustomer(candidate);

    if (draft.extraction.intent === "CORRECTION" || draft.extraction.intent === "UNDO") {
      void submitTranscript(draft.resolved_transcript || transcript, candidate.id, null);
      return;
    }

    const gen = ++parseGenerationRef.current;
    const updatedReadback = buildLocalizedConfirmReadback(
      language,
      candidate.name,
      draft.formatted_amount || "",
      draft.extraction.transaction_type,
      draft.extraction.intent
    );
    const updatedDraft: VoiceDraftResponse = {
      ...draft,
      disambiguation_required: false,
      requires_confirmation: true,
      readback_text: updatedReadback,
    };
    setDraft(updatedDraft);

    speakText(updatedReadback, language, () => {
      if (micSupported && parseGenerationRef.current === gen) {
        startVoiceConfirmListener(
          updatedDraft,
          draft.resolved_transcript || transcript,
          candidate,
          selectedTarget,
          gen
        );
      }
    });
  }

  function handleSelectTarget(target: TargetTransactionPreview) {
    if (!draft) return;
    const gen = ++parseGenerationRef.current;
    setSelectedTarget(target);
    const updatedReadback = buildLocalizedConfirmReadback(
      language,
      target.customer_name || selectedCustomer?.name || "",
      draft.formatted_amount || target.formatted_amount,
      draft.extraction.transaction_type,
      draft.extraction.intent
    );
    const updatedDraft: VoiceDraftResponse = {
      ...draft,
      target_disambiguation_required: false,
      target_transaction: target,
      requires_confirmation: true,
      readback_text: updatedReadback,
    };
    setDraft(updatedDraft);

    speakText(updatedReadback, language, () => {
      if (micSupported && parseGenerationRef.current === gen) {
        startVoiceConfirmListener(
          updatedDraft,
          draft.resolved_transcript || transcript,
          selectedCustomer,
          target,
          gen
        );
      }
    });
  }

  function handleSelectDirection(txType: "CREDIT_GIVEN" | "PAYMENT_RECEIVED") {
    const ctx = pendingClarification || draft?.pending_clarification || null;
    if (!ctx) return;
    const replyPhrase =
      txType === "CREDIT_GIVEN" ? "Udhar diya" : "Payment mila";
    void submitTranscript(replyPhrase, null, ctx);
  }

  function handleMicClick() {
    parseGenerationRef.current += 1;
    stopConfirmListener();
    stopSpeaking();

    if (isListening) {
      mainSessionRef.current?.stop();
      setIsListening(false);
      return;
    }

    if (!micSupported) {
      setIsMicPermissionError(false);
      setErrorMessage(strings.micUnsupported);
      return;
    }

    const clarificationForTurn = pendingClarification;

    setErrorMessage(null);
    setIsMicPermissionError(false);
    setStatusMessage(null);
    setSavedResult(null);
    if (!clarificationForTurn) {
      setDraft(null);
    }
    setSelectedCustomer(null);
    setSelectedTarget(null);
    setIsListening(true);

    mainSessionRef.current = startBrowserSpeechRecognition({
      language,
      onInterim: (interim) => {
        setTranscript(interim);
      },
      onFinal: (finalText) => {
        setIsListening(false);
        if (isDuplicateSpokenFinal(finalText)) return;
        void submitTranscript(finalText, null, clarificationForTurn);
      },
      onError: (code) => {
        setIsListening(false);
        applySpeechError(code);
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
      {showMicCheck ? (
        <div className="w-full">
          <MicCalibration
            language={language}
            strings={strings}
            onComplete={dismissMicCheck}
            onSkip={dismissMicCheck}
          />
        </div>
      ) : (
        <div className="flex w-full justify-end">
          <button
            type="button"
            onClick={() => {
              parseGenerationRef.current += 1;
              mainSessionRef.current?.stop();
              confirmSessionRef.current?.stop();
              stopSpeaking();
              setIsListening(false);
              setIsVoiceConfirmListening(false);
              setShowMicCheck(true);
            }}
            className="min-h-[36px] rounded-xl border border-amber-700 bg-amber-50 px-3 py-1 text-xs font-extrabold text-amber-900 hover:bg-amber-100"
          >
            🎙️ {strings.micCheckBtn}
          </button>
        </div>
      )}

      <div className="pt-1">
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
        <div className="flex w-full flex-col gap-2">
          <ErrorMessage
            message={errorMessage}
            retryLabel={transcript && !pendingClarification ? strings.tryAgain : undefined}
            onRetry={
              transcript && !pendingClarification
                ? () => void submitTranscript(transcript, null, null)
                : undefined
            }
          />
          {isMicPermissionError && (
            <div className="rounded-xl border border-red-300 bg-white p-3 text-xs text-slate-900 shadow-sm">
              <p className="font-extrabold">{strings.micChromeHelpTitle}</p>
              <p className="mt-0.5 font-semibold text-slate-700">
                {strings.micChromeHelpSteps}
              </p>
            </div>
          )}
        </div>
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
          selectedTarget={selectedTarget}
          onSelectCandidate={handleSelectCandidate}
          onSelectTarget={handleSelectTarget}
          onSelectDirection={handleSelectDirection}
          onStartVoiceConfirm={() =>
            startVoiceConfirmListener(
              draft,
              draft.resolved_transcript || transcript,
              selectedCustomer,
              selectedTarget,
              parseGenerationRef.current
            )
          }
          onConfirm={() => void handleConfirm()}
          onReject={handleReject}
        />
      )}

      <details
        open={!micSupported}
        className="mt-2 w-full rounded-2xl border border-slate-300 bg-white/80 p-4"
      >
        <summary className="cursor-pointer select-none text-sm font-bold text-slate-700">
          {strings.fallbackHeader}
        </summary>
        <div className="mt-3 flex flex-col gap-2">
          {DEMO_FALLBACK_UTTERANCES.map((phrase) => (
            <button
              key={phrase}
              type="button"
              disabled={isProcessing || isListening || isSaving}
              onClick={() => void submitTranscript(phrase, null, pendingClarification)}
              className="min-h-[44px] rounded-xl border border-slate-400 bg-amber-50 px-3 py-2 text-left text-base font-semibold text-slate-900 hover:bg-amber-100 disabled:opacity-50"
            >
              “{phrase}”
            </button>
          ))}
        </div>
      </details>
    </div>
  );
};
