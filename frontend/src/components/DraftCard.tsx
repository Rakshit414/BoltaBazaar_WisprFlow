import React from "react";
import { UIStrings } from "../i18n";
import {
  CustomerCandidate,
  TargetTransactionPreview,
  VoiceDraftResponse,
} from "../services/api";

interface DraftCardProps {
  draft: VoiceDraftResponse;
  strings: UIStrings;
  isSaving: boolean;
  isVoiceConfirmListening: boolean;
  selectedCustomer: CustomerCandidate | null;
  selectedTarget: TargetTransactionPreview | null;
  onSelectCandidate: (candidate: CustomerCandidate) => void;
  onSelectTarget: (target: TargetTransactionPreview) => void;
  onSelectDirection?: (txType: "CREDIT_GIVEN" | "PAYMENT_RECEIVED") => void;
  onStartVoiceConfirm: () => void;
  onConfirm: () => void;
  onReject: () => void;
}

export const DraftCard: React.FC<DraftCardProps> = ({
  draft,
  strings,
  isSaving,
  isVoiceConfirmListening,
  selectedCustomer,
  selectedTarget,
  onSelectCandidate,
  onSelectTarget,
  onSelectDirection,
  onStartVoiceConfirm,
  onConfirm,
  onReject,
}) => {
  const { extraction, formatted_amount, readback_text } = draft;

  const formatTxType = (type: string | null) => {
    if (type === "CREDIT_GIVEN") return strings.creditLabel;
    if (type === "PAYMENT_RECEIVED") return strings.paymentLabel;
    if (type === "CASH_SALE") return strings.cashSaleLabel;
    return type || "";
  };

  const typeLabel =
    extraction.intent === "CORRECTION"
      ? strings.correctionLabel
      : extraction.intent === "UNDO"
        ? strings.undoLabel
        : extraction.intent === "BALANCE_QUERY"
          ? strings.balanceQueryLabel
          : extraction.intent === "MIXED_TRANSACTION"
            ? strings.mixedLabel
            : formatTxType(extraction.transaction_type) || extraction.intent;

  const isCredit = extraction.transaction_type === "CREDIT_GIVEN";
  const activeTarget = selectedTarget || draft.target_transaction;
  const displayName =
    selectedCustomer?.name ||
    draft.matched_customer?.name ||
    activeTarget?.customer_name ||
    draft.balance_query_result?.name ||
    extraction.customer_name;

  const needsCustomerSelection =
    draft.disambiguation_required &&
    draft.customer_candidates.length > 0 &&
    selectedCustomer === null;

  const needsTargetSelection =
    !needsCustomerSelection &&
    draft.target_disambiguation_required &&
    draft.target_candidates.length > 0 &&
    selectedTarget === null;

  const showConfirmationButtons =
    !needsCustomerSelection &&
    !needsTargetSelection &&
    (draft.requires_confirmation || selectedCustomer !== null || selectedTarget !== null);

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

      {displayName && (
        <p className="text-2xl font-extrabold text-slate-950">{displayName}</p>
      )}

      {draft.balance_query_result && (
        <p className="mt-1 text-4xl font-black text-slate-950">
          {draft.balance_query_result.formatted_balance}
        </p>
      )}

      {draft.daily_summary && (
        <div className="mt-2 grid grid-cols-2 gap-2 text-sm font-bold">
          <div className="rounded-xl bg-red-50 p-2 text-red-900">
            {strings.creditGiven}: {draft.daily_summary.formatted_credit_given_today}
          </div>
          <div className="rounded-xl bg-emerald-50 p-2 text-emerald-900">
            {strings.cashCollected}: {draft.daily_summary.formatted_payments_received_today}
          </div>
          <div className="rounded-xl bg-slate-100 p-2 text-slate-900">
            {strings.transactionsTodayLabel}: {draft.daily_summary.transaction_count_today}
          </div>
          <div className="rounded-xl bg-slate-100 p-2 text-slate-900">
            {strings.totalPending}: {draft.daily_summary.formatted_total_outstanding}
          </div>
        </div>
      )}

      {draft.reminder_draft && (
        <div className="mt-3 flex flex-col gap-2 rounded-xl border border-emerald-700 bg-emerald-50 p-3">
          <p className="text-xs font-extrabold uppercase text-emerald-900">
            {strings.reminderPreviewTitle}
          </p>
          <p className="text-base font-semibold text-slate-950">
            {draft.reminder_draft.message}
          </p>
          {draft.reminder_draft.status_reason && (
            <p className="text-sm font-bold text-amber-900">
              {draft.reminder_draft.status_reason}
            </p>
          )}
          {draft.reminder_draft.whatsapp_url && (
            <a
              href={draft.reminder_draft.whatsapp_url}
              target="_blank"
              rel="noopener noreferrer"
              className="flex min-h-[48px] items-center justify-center rounded-xl bg-emerald-700 px-4 py-2 text-base font-extrabold text-white hover:bg-emerald-800"
            >
              📩 {strings.openWhatsAppLabel}
            </a>
          )}
        </div>
      )}

      {formatted_amount && !draft.balance_query_result && draft.mixed_actions.length === 0 && (
        <p
          className={`mt-1 text-4xl font-black ${
            isCredit ? "text-red-700" : "text-emerald-700"
          }`}
        >
          {formatted_amount}
        </p>
      )}

      {draft.mixed_actions.length > 0 && (
        <div className="mt-3 flex flex-col gap-2">
          {draft.mixed_actions.map((item, idx) => (
            <div
              key={`${item.transaction_type}-${idx}`}
              className="flex items-center justify-between rounded-xl border border-slate-300 bg-slate-50 px-4 py-2.5"
            >
              <span className="text-base font-extrabold text-slate-900">
                {formatTxType(item.transaction_type)}
              </span>
              <span
                className={`text-2xl font-black ${
                  item.transaction_type === "CREDIT_GIVEN"
                    ? "text-red-700"
                    : "text-emerald-700"
                }`}
              >
                {item.formatted_amount}
              </span>
            </div>
          ))}
        </div>
      )}

      <p className="mt-1 text-lg font-bold text-slate-800">{typeLabel}</p>

      {activeTarget && (
        <div className="mt-3 rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-sm font-semibold text-slate-800">
          <span>{strings.replacingEntryLabel} </span>
          <span>
            {activeTarget.customer_name ? `${activeTarget.customer_name} • ` : ""}
            {activeTarget.formatted_amount} ({formatTxType(activeTarget.type)})
          </span>
        </div>
      )}

      <p className="mt-3 rounded-xl bg-amber-100 px-4 py-3 text-lg font-semibold text-slate-950">
        {readback_text}
      </p>

      {needsCustomerSelection && (
        <div className="mt-4 flex flex-col gap-2">
          <p className="text-sm font-bold text-slate-700">
            {strings.chooseCustomerTitle}
          </p>
          {draft.customer_candidates.map((cand) => (
            <button
              key={cand.id}
              type="button"
              onClick={() => onSelectCandidate(cand)}
              className="flex min-h-[54px] items-center justify-between rounded-xl border-2 border-slate-900 bg-amber-50 px-4 py-3 text-left text-lg font-extrabold text-slate-950 hover:bg-amber-200 active:scale-95"
            >
              <span>{cand.name}</span>
              <span className="text-slate-800">{cand.formatted_balance}</span>
            </button>
          ))}
          <button
            type="button"
            onClick={onReject}
            className="mt-1 min-h-[48px] rounded-xl border-2 border-red-700 bg-red-50 px-4 py-2 text-lg font-extrabold text-red-800 hover:bg-red-100"
          >
            {strings.galatHai}
          </button>
        </div>
      )}

      {needsTargetSelection && (
        <div className="mt-4 flex flex-col gap-2">
          <p className="text-sm font-bold text-slate-700">
            {strings.chooseTargetTitle}
          </p>
          {draft.target_candidates.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectTarget(item)}
              className="flex min-h-[56px] items-center justify-between gap-2 rounded-xl border-2 border-slate-900 bg-amber-50 px-4 py-3 text-left hover:bg-amber-200 active:scale-95"
            >
              <div>
                <p className="text-base font-extrabold text-slate-950">
                  {item.customer_name || formatTxType(item.type)}
                </p>
                <p className="text-xs font-semibold text-slate-700">
                  {formatTxType(item.type)} •{" "}
                  {new Date(item.created_at).toLocaleString()}
                </p>
              </div>
              <span className="text-xl font-black text-slate-950">
                {item.formatted_amount}
              </span>
            </button>
          ))}
          <button
            type="button"
            onClick={onReject}
            className="mt-1 min-h-[48px] rounded-xl border-2 border-red-700 bg-red-50 px-4 py-2 text-lg font-extrabold text-red-800 hover:bg-red-100"
          >
            {strings.galatHai}
          </button>
        </div>
      )}

      {draft.pending_clarification && (
        <div className="mt-3 flex flex-col gap-2 rounded-xl border border-amber-600 bg-amber-50 p-3">
          {(draft.clarification_reason === "ambiguous_direction" ||
            draft.pending_clarification.missing_field === "direction") &&
            onSelectDirection && (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <button
                  type="button"
                  disabled={isSaving}
                  onClick={() => onSelectDirection("CREDIT_GIVEN")}
                  className="min-h-[52px] rounded-xl bg-amber-700 px-4 py-2.5 text-base font-extrabold text-white shadow hover:bg-amber-800 active:scale-95 disabled:opacity-60"
                >
                  {strings.directionCreditBtn}
                </button>
                <button
                  type="button"
                  disabled={isSaving}
                  onClick={() => onSelectDirection("PAYMENT_RECEIVED")}
                  className="min-h-[52px] rounded-xl bg-emerald-700 px-4 py-2.5 text-base font-extrabold text-white shadow hover:bg-emerald-800 active:scale-95 disabled:opacity-60"
                >
                  {strings.directionPaymentBtn}
                </button>
              </div>
            )}
          <p className="text-sm font-bold text-slate-900">
            {strings.clarificationHint}
          </p>
          <button
            type="button"
            disabled={isSaving}
            onClick={onReject}
            className="min-h-[44px] rounded-xl border-2 border-red-700 bg-red-50 px-4 py-2 text-base font-extrabold text-red-800 hover:bg-red-100"
          >
            {strings.galatHai}
          </button>
        </div>
      )}

      {showConfirmationButtons && (
        <div className="mt-4 flex flex-col gap-3">
          <button
            type="button"
            disabled={isSaving}
            onClick={onStartVoiceConfirm}
            className={`min-h-[44px] w-full rounded-xl border px-4 py-2 text-base font-bold ${
              isVoiceConfirmListening
                ? "animate-pulse border-red-700 bg-red-100 text-red-900"
                : "border-slate-400 bg-slate-100 text-slate-900 hover:bg-slate-200"
            }`}
          >
            🎙️{" "}
            {isVoiceConfirmListening
              ? strings.voiceConfirmListening
              : strings.voiceConfirmPrompt}
          </button>

          <div className="grid grid-cols-2 gap-3">
            <button
              type="button"
              disabled={isSaving}
              onClick={onConfirm}
              className="min-h-[56px] rounded-xl bg-emerald-700 px-4 py-3 text-xl font-extrabold text-white shadow hover:bg-emerald-800 active:scale-95 disabled:opacity-60"
            >
              {isSaving ? strings.saving : strings.sahiHai}
            </button>
            <button
              type="button"
              disabled={isSaving}
              onClick={onReject}
              className="min-h-[56px] rounded-xl border-2 border-red-700 bg-red-50 px-4 py-3 text-xl font-extrabold text-red-800 hover:bg-red-100 active:scale-95 disabled:opacity-60"
            >
              {strings.galatHai}
            </button>
          </div>
        </div>
      )}
    </section>
  );
};
