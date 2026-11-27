import React, { useEffect, useState } from "react";
import { ErrorMessage } from "../components/ErrorMessage";
import { AppLanguage, UIStrings } from "../i18n";
import {
  ApiRequestError,
  CustomerHistoryResponse,
  CustomerSummary,
  fetchCustomerHistory,
  fetchCustomers,
} from "../services/api";
import {
  isBrowserSpeechSupported,
  startBrowserSpeechRecognition,
} from "../services/voice";

interface CustomersProps {
  language: AppLanguage;
  strings: UIStrings;
}

export const Customers: React.FC<CustomersProps> = ({ language, strings }) => {
  const [customers, setCustomers] = useState<CustomerSummary[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [isVoiceSearching, setIsVoiceSearching] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [selectedHistory, setSelectedHistory] = useState<CustomerHistoryResponse | null>(
    null
  );

  async function loadCustomers(q?: string) {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const data = await fetchCustomers(q);
      setCustomers(data);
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
    void loadCustomers();
  }, []);

  async function openHistory(customerId: string) {
    setErrorMessage(null);
    try {
      const history = await fetchCustomerHistory(customerId);
      setSelectedHistory(history);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage(strings.networkError);
      }
    }
  }

  function handleVoiceSearch() {
    if (!isBrowserSpeechSupported()) {
      setErrorMessage(strings.micUnsupported);
      return;
    }
    setIsVoiceSearching(true);
    startBrowserSpeechRecognition({
      language,
      onInterim: (text) => setSearchQuery(text),
      onFinal: (finalText) => {
        setIsVoiceSearching(false);
        setSearchQuery(finalText);
        void loadCustomers(finalText);
      },
      onError: () => setIsVoiceSearching(false),
      onEnd: () => setIsVoiceSearching(false),
    });
  }

  function formatTxType(type: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE"): string {
    if (type === "CREDIT_GIVEN") return strings.creditLabel;
    if (type === "PAYMENT_RECEIVED") return strings.paymentLabel;
    return strings.cashSaleLabel;
  }

  if (selectedHistory) {
    const { customer, transactions } = selectedHistory;
    return (
      <div className="flex flex-col gap-4">
        <button
          type="button"
          onClick={() => setSelectedHistory(null)}
          className="min-h-[44px] self-start rounded-xl border-2 border-slate-900 bg-white px-4 py-2 text-base font-extrabold text-slate-950 hover:bg-amber-100"
        >
          {strings.backToCustomers}
        </button>

        <div className="rounded-2xl border-2 border-slate-900 bg-white p-5 shadow-sm">
          <h2 className="text-2xl font-black text-slate-950">{customer.name}</h2>
          <p className="mt-1 text-3xl font-black text-red-700">
            {customer.formatted_balance}
          </p>
        </div>

        <h3 className="text-xl font-extrabold text-slate-950">
          {strings.historyTitle}
        </h3>

        {transactions.length === 0 ? (
          <div className="rounded-2xl border border-slate-300 bg-white p-5 text-center text-base font-semibold text-slate-700">
            {strings.noHistoryYet}
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            {transactions.map((tx) => {
              const isVoided = tx.status !== "active";
              const badgeText =
                tx.status === "corrected"
                  ? strings.correctedBadge
                  : tx.status === "voided"
                    ? strings.voidedBadge
                    : strings.activeBadge;

              return (
                <div
                  key={tx.id}
                  className={`rounded-2xl border-2 p-4 ${
                    isVoided
                      ? "border-slate-300 bg-slate-100 opacity-75"
                      : "border-slate-900 bg-white"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-base font-extrabold text-slate-900">
                      {formatTxType(tx.type)}
                    </span>
                    <span
                      className={`rounded-full px-3 py-0.5 text-xs font-extrabold ${
                        tx.status === "active"
                          ? "bg-emerald-100 text-emerald-900"
                          : "bg-amber-200 text-slate-900"
                      }`}
                    >
                      {badgeText}
                    </span>
                  </div>

                  <p
                    className={`mt-1 text-2xl font-black ${
                      isVoided
                        ? "line-through text-slate-600"
                        : tx.type === "CREDIT_GIVEN"
                          ? "text-red-700"
                          : "text-emerald-700"
                    }`}
                  >
                    {tx.formatted_amount}
                  </p>

                  <p className="mt-1 text-xs font-semibold text-slate-600">
                    {new Date(tx.created_at).toLocaleString()}
                  </p>

                  <p className="mt-2 rounded-lg bg-amber-50 px-3 py-1.5 text-sm font-semibold text-slate-800">
                    {strings.transcriptLabel} “{tx.raw_transcript}”
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-2xl font-extrabold text-slate-950">
        {strings.customersTitle}
      </h2>

      <div className="flex gap-2">
        <input
          type="search"
          value={searchQuery}
          onChange={(e) => {
            const val = e.target.value;
            setSearchQuery(val);
            void loadCustomers(val);
          }}
          placeholder={strings.searchPlaceholder}
          className="min-h-[48px] flex-1 rounded-xl border-2 border-slate-900 bg-white px-4 text-lg font-semibold text-slate-950 placeholder:text-slate-500"
        />
        <button
          type="button"
          onClick={handleVoiceSearch}
          aria-label={strings.voiceSearch}
          className={`min-h-[48px] rounded-xl border-2 border-slate-900 px-4 text-base font-extrabold ${
            isVoiceSearching
              ? "animate-pulse bg-red-600 text-white"
              : "bg-amber-200 text-slate-950 hover:bg-amber-300"
          }`}
        >
          🎙️
        </button>
      </div>

      {errorMessage && (
        <ErrorMessage
          message={errorMessage}
          retryLabel={strings.tryAgain}
          onRetry={() => void loadCustomers(searchQuery)}
        />
      )}

      {!isLoading && !errorMessage && customers.length === 0 && (
        <div className="rounded-2xl border-2 border-dashed border-slate-400 bg-white p-6 text-center">
          <p className="text-lg font-semibold text-slate-800">
            {strings.customersEmpty}
          </p>
        </div>
      )}

      <div className="flex flex-col gap-3">
        {customers.map((c) => (
          <button
            key={c.id}
            type="button"
            onClick={() => void openHistory(c.id)}
            className="flex min-h-[76px] w-full items-center justify-between gap-3 rounded-2xl border-2 border-slate-900 bg-white p-4 text-left shadow-sm hover:bg-amber-50 active:scale-[0.99]"
          >
            <div>
              <p className="text-xl font-extrabold text-slate-950">{c.name}</p>
              {c.last_transaction_type && c.last_transaction_formatted_amount && (
                <p className="mt-0.5 text-sm font-semibold text-slate-700">
                  {formatTxType(c.last_transaction_type)} •{" "}
                  {c.last_transaction_formatted_amount}
                </p>
              )}
            </div>
            <p
              className={`text-2xl font-black ${
                c.balance_paise > 0 ? "text-red-700" : "text-emerald-700"
              }`}
            >
              {c.formatted_balance}
            </p>
          </button>
        ))}
      </div>
    </div>
  );
};
