import React, { useCallback, useEffect, useRef, useState } from "react";
import { AppLanguage, UIStrings } from "../i18n";
import {
  isBrowserSpeechSupported,
  SpeechSessionHandle,
  startBrowserSpeechRecognition,
} from "../services/voice";

export type CalibrationPhase =
  | "idle"
  | "measuring_noise"
  | "listening_sample"
  | "done"
  | "error";

export type MicCheckStatus = "working" | "quiet" | "noisy";

interface MicCalibrationProps {
  language: AppLanguage;
  strings: UIStrings;
  onComplete: () => void;
  onSkip: () => void;
}

const NOISE_MEASURE_MS = 1600;
const HIGH_NOISE_RMS = 0.085;
const QUIET_SPEECH_RMS = 0.022;

export const MicCalibration: React.FC<MicCalibrationProps> = ({
  language,
  strings,
  onComplete,
  onSkip,
}) => {
  const [phase, setPhase] = useState<CalibrationPhase>("idle");
  const [levelPct, setLevelPct] = useState<number>(0);
  const [ambientRms, setAmbientRms] = useState<number | null>(null);
  const [peakRms, setPeakRms] = useState<number>(0);
  const [heardText, setHeardText] = useState<string>("");
  const [status, setStatus] = useState<MicCheckStatus | null>(null);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [isPermissionDenied, setIsPermissionDenied] = useState<boolean>(false);

  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const rafRef = useRef<number | null>(null);
  const timerRef = useRef<number | null>(null);
  const recognitionRef = useRef<SpeechSessionHandle | null>(null);
  const phaseRef = useRef<CalibrationPhase>("idle");
  const ambientSamplesRef = useRef<number[]>([]);
  const peakSpeechRmsRef = useRef<number>(0);
  const mountedRef = useRef<boolean>(true);

  const setPhaseSync = useCallback((next: CalibrationPhase) => {
    phaseRef.current = next;
    if (mountedRef.current) {
      setPhase(next);
    }
  }, []);

  const cleanupMediaAndSpeech = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (recognitionRef.current) {
      recognitionRef.current.stop();
      recognitionRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch {
          // Ignore track cleanup failures
        }
      });
      streamRef.current = null;
    }
    if (audioCtxRef.current) {
      const ctx = audioCtxRef.current;
      audioCtxRef.current = null;
      ctx.close().catch(() => {
        // Ignore AudioContext close failures
      });
    }
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cleanupMediaAndSpeech();
    };
  }, [cleanupMediaAndSpeech]);

  // Stop active calibration cleanly if the user switches app language mid-check
  useEffect(() => {
    if (phaseRef.current === "measuring_noise" || phaseRef.current === "listening_sample") {
      cleanupMediaAndSpeech();
      setPhaseSync("idle");
      setLevelPct(0);
    }
  }, [language, cleanupMediaAndSpeech, setPhaseSync]);

  const finishCalibration = useCallback(
    (transcriptText: string, ambientAvg: number, speechPeak: number) => {
      cleanupMediaAndSpeech();
      if (!mountedRef.current) return;

      let computedStatus: MicCheckStatus = "working";
      if (ambientAvg >= HIGH_NOISE_RMS && speechPeak < ambientAvg * 1.45) {
        computedStatus = "noisy";
      } else if (speechPeak < QUIET_SPEECH_RMS && !transcriptText.trim()) {
        computedStatus = "quiet";
      } else if (ambientAvg >= HIGH_NOISE_RMS) {
        computedStatus = "noisy";
      } else if (speechPeak < QUIET_SPEECH_RMS) {
        computedStatus = "quiet";
      }

      setHeardText(transcriptText.trim());
      setAmbientRms(ambientAvg);
      setPeakRms(speechPeak);
      setStatus(computedStatus);
      setLevelPct(0);
      setPhaseSync("done");
    },
    [cleanupMediaAndSpeech, setPhaseSync]
  );

  const startCalibration = useCallback(async () => {
    cleanupMediaAndSpeech();
    setErrorMsg("");
    setIsPermissionDenied(false);
    setHeardText("");
    setStatus(null);
    setAmbientRms(null);
    setPeakRms(0);
    setLevelPct(0);
    ambientSamplesRef.current = [];
    peakSpeechRmsRef.current = 0;

    if (
      typeof navigator === "undefined" ||
      !navigator.mediaDevices ||
      !navigator.mediaDevices.getUserMedia
    ) {
      setErrorMsg(strings.micUnsupported);
      setPhaseSync("error");
      return;
    }

    const AudioContextCtor =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext })
        .webkitAudioContext;

    if (!AudioContextCtor) {
      setErrorMsg(strings.micUnsupported);
      setPhaseSync("error");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (!mountedRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }

      streamRef.current = stream;
      const audioCtx = new AudioContextCtor();
      audioCtxRef.current = audioCtx;
      if (audioCtx.state === "suspended") {
        await audioCtx.resume();
      }

      const source = audioCtx.createMediaStreamSource(stream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 1024;
      source.connect(analyser);

      const buffer = new Uint8Array(analyser.fftSize);
      setPhaseSync("measuring_noise");

      const sampleFrame = () => {
        if (!mountedRef.current || !audioCtxRef.current) return;
        analyser.getByteTimeDomainData(buffer);
        let sumSquares = 0;
        for (let i = 0; i < buffer.length; i += 1) {
          const normalized = (buffer[i] - 128) / 128;
          sumSquares += normalized * normalized;
        }
        const rms = Math.sqrt(sumSquares / buffer.length);
        const pct = Math.min(100, Math.round(rms * 320));
        setLevelPct(pct);

        if (phaseRef.current === "measuring_noise") {
          ambientSamplesRef.current.push(rms);
        } else if (phaseRef.current === "listening_sample") {
          if (rms > peakSpeechRmsRef.current) {
            peakSpeechRmsRef.current = rms;
            setPeakRms(rms);
          }
        }

        if (
          phaseRef.current === "measuring_noise" ||
          phaseRef.current === "listening_sample"
        ) {
          rafRef.current = window.requestAnimationFrame(sampleFrame);
        }
      };

      rafRef.current = window.requestAnimationFrame(sampleFrame);

      timerRef.current = window.setTimeout(() => {
        if (!mountedRef.current || phaseRef.current !== "measuring_noise") {
          return;
        }
        const samples = ambientSamplesRef.current;
        const ambientAvg =
          samples.length > 0
            ? samples.reduce((acc, value) => acc + value, 0) / samples.length
            : 0;
        setAmbientRms(ambientAvg);
        setPhaseSync("listening_sample");

        let latestTranscript = "";
        let resolved = false;
        const completeOnce = (text: string) => {
          if (resolved) return;
          resolved = true;
          finishCalibration(text, ambientAvg, peakSpeechRmsRef.current);
        };

        if (!isBrowserSpeechSupported()) {
          // If browser has no SpeechRecognition (e.g. Firefox), finish RMS listening after 4s
          timerRef.current = window.setTimeout(() => {
            completeOnce("");
          }, 4000);
          return;
        }

        recognitionRef.current = startBrowserSpeechRecognition({
          language,
          timeoutMs: 6500,
          onInterim: (interim) => {
            latestTranscript = interim;
            if (mountedRef.current) {
              setHeardText(interim);
            }
          },
          onFinal: (finalText) => {
            latestTranscript = finalText || latestTranscript;
            completeOnce(latestTranscript);
          },
          onError: (code) => {
            if (code === "not-allowed") {
              cleanupMediaAndSpeech();
              if (!mountedRef.current) return;
              setIsPermissionDenied(true);
              setErrorMsg(strings.micPermissionDenied);
              setPhaseSync("error");
              return;
            }
            if (code === "speech-network") {
              // Microphone hardware & AudioContext check still succeeds even if browser cloud STT is unreachable
              completeOnce(latestTranscript);
              return;
            }
            completeOnce(latestTranscript);
          },
          onEnd: () => {
            if (!resolved && phaseRef.current === "listening_sample") {
              completeOnce(latestTranscript);
            }
          },
        });
      }, NOISE_MEASURE_MS);
    } catch (err) {
      cleanupMediaAndSpeech();
      if (!mountedRef.current) return;
      const errName =
        err && typeof err === "object" && "name" in err
          ? String((err as { name: string }).name)
          : "";
      if (
        errName === "NotAllowedError" ||
        errName === "PermissionDeniedError" ||
        errName === "SecurityError"
      ) {
        setIsPermissionDenied(true);
        setErrorMsg(strings.micPermissionDenied);
      } else if (errName === "NotFoundError" || errName === "DevicesNotFoundError") {
        setErrorMsg(strings.micUnsupported);
      } else {
        setErrorMsg(strings.noSpeechError);
      }
      setPhaseSync("error");
    }
  }, [
    cleanupMediaAndSpeech,
    finishCalibration,
    language,
    setPhaseSync,
    strings,
  ]);

  const handleSkipOrClose = () => {
    cleanupMediaAndSpeech();
    onSkip();
  };

  const handleContinue = () => {
    cleanupMediaAndSpeech();
    onComplete();
  };

  const statusText =
    status === "working"
      ? strings.micStatusWorking
      : status === "noisy"
        ? strings.micStatusNoisy
        : status === "quiet"
          ? strings.micStatusQuiet
          : "";

  const statusCardClass =
    status === "working"
      ? "border-emerald-700 bg-emerald-50 text-emerald-950"
      : status === "noisy" || status === "quiet"
        ? "border-amber-700 bg-amber-50 text-amber-950"
        : "border-slate-300 bg-slate-50 text-slate-900";

  return (
    <section
      aria-label={strings.micCheckTitle}
      className="flex flex-col gap-3 rounded-2xl border-2 border-amber-700 bg-white p-4 shadow-md"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-extrabold text-slate-950">
            {strings.micCheckTitle}
          </h2>
          <p className="mt-0.5 text-sm font-semibold text-slate-700">
            {strings.micCheckSubtitle}
          </p>
        </div>
        <button
          type="button"
          onClick={handleSkipOrClose}
          className="min-h-[40px] rounded-xl border border-slate-400 bg-slate-100 px-3 py-1.5 text-sm font-bold text-slate-900 hover:bg-slate-200"
        >
          {phase === "done" ? strings.micCheckCloseBtn : strings.micCheckSkipBtn}
        </button>
      </div>

      <p className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700">
        {strings.micCheckDisclaimer}
      </p>

      {(phase === "measuring_noise" || phase === "listening_sample") && (
        <div className="flex flex-col gap-2 rounded-xl border border-amber-400 bg-amber-50 p-3">
          <div className="flex items-center justify-between text-xs font-bold text-slate-800">
            <span>{strings.micCheckLevelLabel}</span>
            <span>{levelPct}%</span>
          </div>
          <div className="h-3 w-full overflow-hidden rounded-full bg-slate-200">
            <div
              className={`h-full transition-all duration-75 ${
                levelPct > 70
                  ? "bg-amber-600"
                  : levelPct > 15
                    ? "bg-emerald-600"
                    : "bg-slate-500"
              }`}
              style={{ width: `${Math.max(4, levelPct)}%` }}
            />
          </div>

          {phase === "measuring_noise" ? (
            <p className="text-sm font-bold text-amber-900">
              {strings.micCheckMeasuringNoise}
            </p>
          ) : (
            <div className="flex flex-col gap-1">
              <p className="text-xs font-bold uppercase tracking-wide text-emerald-900">
                {strings.micCheckListeningSample}
              </p>
              <p className="text-sm font-semibold text-slate-900">
                {strings.micCheckSamplePrompt}{" "}
                <span className="font-extrabold text-amber-900">
                  “{strings.micCheckSampleSentence}”
                </span>
              </p>
              {heardText && (
                <p className="text-xs font-bold text-slate-800">
                  {strings.micCheckHeardLabel}: {heardText}
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {phase === "done" && status && (
        <div className={`flex flex-col gap-2 rounded-xl border-2 p-3 ${statusCardClass}`}>
          <p className="text-base font-extrabold">{statusText}</p>
          {heardText && (
            <p className="text-sm font-bold">
              {strings.micCheckHeardLabel}: “{heardText}”
            </p>
          )}
          {ambientRms !== null && (
            <p className="text-xs font-semibold opacity-80">
              Ambient: {Math.round(ambientRms * 100)}% • Peak:{" "}
              {Math.round(peakRms * 100)}%
            </p>
          )}
          <div className="mt-1 grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => void startCalibration()}
              className="min-h-[44px] rounded-xl border border-slate-400 bg-white px-3 py-2 text-sm font-extrabold text-slate-900 hover:bg-slate-100"
            >
              {strings.micCheckRetryBtn}
            </button>
            <button
              type="button"
              onClick={handleContinue}
              className="min-h-[44px] rounded-xl bg-emerald-700 px-3 py-2 text-sm font-extrabold text-white hover:bg-emerald-800"
            >
              {strings.micCheckCloseBtn}
            </button>
          </div>
        </div>
      )}

      {phase === "error" && (
        <div className="flex flex-col gap-2 rounded-xl border-2 border-red-700 bg-red-50 p-3 text-red-950">
          <p className="text-sm font-extrabold">{errorMsg}</p>
          {isPermissionDenied && (
            <div className="rounded-lg border border-red-300 bg-white p-2.5 text-xs text-slate-900">
              <p className="font-extrabold">{strings.micChromeHelpTitle}</p>
              <p className="mt-0.5 font-semibold text-slate-700">
                {strings.micChromeHelpSteps}
              </p>
            </div>
          )}
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              onClick={() => void startCalibration()}
              className="min-h-[44px] rounded-xl bg-amber-700 px-3 py-2 text-sm font-extrabold text-white hover:bg-amber-800"
            >
              {strings.micCheckRetryBtn}
            </button>
            <button
              type="button"
              onClick={handleSkipOrClose}
              className="min-h-[44px] rounded-xl border border-slate-400 bg-white px-3 py-2 text-sm font-extrabold text-slate-900 hover:bg-slate-100"
            >
              {strings.micCheckSkipBtn}
            </button>
          </div>
        </div>
      )}

      {phase === "idle" && (
        <button
          type="button"
          onClick={() => void startCalibration()}
          className="min-h-[48px] w-full rounded-xl bg-amber-700 px-4 py-2.5 text-base font-extrabold text-white shadow hover:bg-amber-800 active:scale-95"
        >
          {strings.micCheckStartBtn}
        </button>
      )}
    </section>
  );
};
