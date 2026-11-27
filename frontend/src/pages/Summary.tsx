import React, { useEffect, useState } from "react";
import { ErrorMessage } from "../components/ErrorMessage";
import { AppLanguage, UIStrings } from "../i18n";
import {
  ApiRequestError,
  DailySummaryResponse,
  fetchDailySummary,
} from "../services/api";
import { speakText } from "../services/voice";

interface SummaryProps {
  language: AppLanguage;
  strings: UIStrings;
}

export const Summary: React.FC<SummaryProps> = ({ language, strings }) => {
  const [summary, setSummary] = useState<DailySummaryResponse | null>(null);
  const [selectedDate, setSelectedDate] = useState<string>("");
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function loadSummary(dateArg?: string) {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await fetchDailySummary(language, dateArg || undefined);
      setSummary(data);
      if (!dateArg) {
        setSelectedDate(data.date);
      }
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage(strings.networkError);
      }
    } finally {
      setIsLoading(false);
    }
  }

  useEffect(() => {
    void loadSummary(selectedDate || undefined);
  }, [language]);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-2xl font-extrabold text-slate-950">
          {strings.summaryTitle}
        </h2>
        <button
          type="button"
          onClick={() => void loadSummary(selectedDate || undefined)}
          disabled={isLoading}
          className="min-h-[40px] rounded-xl border-2 border-slate-900 bg-white px-3 py-1 text-sm font-extrabold text-slate-950 hover:bg-amber-100 disabled:opacity-50"
        >
          ↻ {strings.refreshLabel}
        </button>
      </div>

      <div className="flex items-center justify-between gap-2 rounded-2xl border-2 border-slate-900 bg-white px-4 py-2">
        <input
          type="date"
          value={selectedDate}
          onChange={(e) => {
            const nextDate = e.target.value;
            setSelectedDate(nextDate);
            void loadSummary(nextDate);
          }}
          className="min-h-[40px] bg-transparent text-base font-bold text-slate-950 focus:outline-none"
          aria-label={strings.summaryTitle}
        />
        {summary && (
          <button
            type="button"
            onClick={() => speakText(summary.spoken_summary, language)}
            className="min-h-[44px] rounded-xl bg-emerald-700 px-4 py-2 text-sm font-extrabold text-white hover:bg-emerald-800 active:scale-95"
          >
            🔊 {strings.speakSummaryLabel}
          </button>
        )}
      </div>

      {isLoading && (
        <div className="rounded-2xl border-2 border-slate-300 bg-white p-6 text-center text-lg font-bold text-slate-700">
          {strings.loadingLabel}
        </div>
      )}

      {errorMessage && (
        <ErrorMessage
          message={errorMessage}
          retryLabel={strings.tryAgain}
          onRetry={() => void loadSummary(selectedDate || undefined)}
        />
      )}

      {!isLoading && !errorMessage && summary && (
        <>
          <div className="grid grid-cols-2 gap-3">
            <div className="rounded-2xl border-2 border-slate-900 bg-white p-4 shadow-sm">
              <p className="text-sm font-bold text-slate-700">
                {strings.creditGiven}
              </p>
              <p className="mt-1 text-3xl font-black text-red-700">
                {summary.formatted_credit_given_today}
              </p>
            </div>

            <div className="rounded-2xl border-2 border-slate-900 bg-white p-4 shadow-sm">
              <p className="text-sm font-bold text-slate-700">
                {strings.cashCollected}
              </p>
              <p className="mt-1 text-3xl font-black text-emerald-700">
                {summary.formatted_payments_received_today}
              </p>
            </div>

            <div className="rounded-2xl border-2 border-slate-900 bg-white p-4 shadow-sm">
              <p className="text-sm font-bold text-slate-700">
                {strings.transactionsTodayLabel}
              </p>
              <p className="mt-1 text-3xl font-black text-slate-950">
                {summary.transaction_count_today}
              </p>
            </div>

            <div className="rounded-2xl border-2 border-slate-900 bg-white p-4 shadow-sm">
              <p className="text-sm font-bold text-slate-700">
                {strings.activeCustomersLabel}
              </p>
              <p className="mt-1 text-3xl font-black text-slate-950">
                {summary.active_customers_count}
              </p>
            </div>
          </div>

          <div className="rounded-2xl border-2 border-slate-900 bg-slate-900 p-5 text-white shadow-md">
            <p className="text-sm font-bold uppercase tracking-wide text-amber-300">
              {strings.totalPending}
            </p>
            <p className="mt-1 text-4xl font-black text-white">
              {summary.formatted_total_outstanding}
            </p>
          </div>

          {summary.transaction_count_today === 0 && (
            <div className="rounded-2xl border-2 border-dashed border-slate-400 bg-white p-4 text-center text-base font-semibold text-slate-700">
              {strings.summaryEmpty}
            </div>
          )}

          <div className="rounded-2xl border border-amber-400 bg-amber-100 p-4 text-base font-semibold text-slate-950">
            {summary.spoken_summary}
          </div>
        </>
      )}
    </div>
  );
};
