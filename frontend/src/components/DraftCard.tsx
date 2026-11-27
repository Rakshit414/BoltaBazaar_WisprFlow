import React from "react";
import { UIStrings } from "../i18n";
import { VoiceDraftResponse } from "../services/api";

interface DraftCardProps {
  draft: VoiceDraftResponse;
  strings: UIStrings;
  onConfirm: () => void;
  onReject: () => void;
}

export const DraftCard: React.FC<DraftCardProps> = ({
  draft,
  strings,
  onConfirm,
  onReject,
}) => {
  const { extraction, formatted_amount, readback_text } = draft;

  const typeLabel =
    extraction.transaction_type === "CREDIT_GIVEN"
      ? strings.creditLabel
      : extraction.transaction_type === "PAYMENT_RECEIVED"
        ? strings.paymentLabel
        : extraction.transaction_type === "CASH_SALE"
          ? strings.cashSaleLabel
          : extraction.intent;

  const isCredit = extraction.transaction_type === "CREDIT_GIVEN";

  return (
    <section
      aria-label={strings.draftTitle}
      className="w-full rounded-2xl border-2 border-slate-900 bg-white p-5 shadow-md"
    >
      <div className="mb-3 flex items-center justify-between gap-2">
        <span className="text-sm font-bold uppercase tracking-wide text-slate-700">
          {strings.draftTitle}
        </span>
        <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-800">
          {draft.parser_mode === "local_fallback"
            ? strings.parserLocalBadge
            : strings.parserLlmBadge}
        </span>
      </div>

      {extraction.customer_name && (
        <p className="text-2xl font-extrabold text-slate-950">
          {extraction.customer_name}
        </p>
      )}

      {formatted_amount && (
        <p
          className={`mt-1 text-4xl font-black ${
            isCredit ? "text-red-700" : "text-emerald-700"
          }`}
        >
          {formatted_amount}
        </p>
      )}

      <p className="mt-1 text-lg font-bold text-slate-800">{typeLabel}</p>

      <p className="mt-3 rounded-xl bg-amber-100 px-4 py-3 text-lg font-semibold text-slate-950">
        {readback_text}
      </p>

      {draft.requires_confirmation && (
        <div className="mt-4 grid grid-cols-2 gap-3">
          <button
            type="button"
            onClick={onConfirm}
            className="min-h-[56px] rounded-xl bg-emerald-700 px-4 py-3 text-xl font-extrabold text-white shadow hover:bg-emerald-800 active:scale-95"
          >
            {strings.sahiHai}
          </button>
          <button
            type="button"
            onClick={onReject}
            className="min-h-[56px] rounded-xl border-2 border-red-700 bg-red-50 px-4 py-3 text-xl font-extrabold text-red-800 hover:bg-red-100 active:scale-95"
          >
            {strings.galatHai}
          </button>
        </div>
      )}
    </section>
  );
};
