import { AppLanguage } from "../i18n";

const API_BASE = (
  import.meta.env.VITE_API_URL ||
  (import.meta.env.DEV ? "http://localhost:8000" : "")
).replace(/\/+$/, "");

function apiUrl(path: string): string {
  if (!API_BASE && import.meta.env.PROD) {
    throw new ApiRequestError("Backend API URL is not configured (VITE_API_URL).", 0);
  }
  return `${API_BASE}${path}`;
}

export interface LLMExtraction {
  intent: string;
  customer_name: string | null;
  amount: number | null;
  transaction_type: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE" | null;
  language_detected: "hi" | "mr" | "en" | "mixed";
  confidence: number;
  needs_clarification: boolean;
  clarification_question: string | null;
}

export interface CustomerCandidate {
  id: string;
  name: string;
  balance_paise: number;
  formatted_balance: string;
}

export interface TargetTransactionPreview {
  id: string;
  customer_id: string | null;
  customer_name: string | null;
  type: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE";
  amount_paise: number;
  formatted_amount: string;
  created_at: string;
}

export interface DailySummaryResponse {
  date: string;
  timezone: string;
  credit_given_today_paise: number;
  formatted_credit_given_today: string;
  payments_received_today_paise: number;
  formatted_payments_received_today: string;
  cash_sales_today_paise: number;
  formatted_cash_sales_today: string;
  transaction_count_today: number;
  active_customers_count: number;
  total_outstanding_paise: number;
  formatted_total_outstanding: string;
  spoken_summary: string;
}

export interface MixedActionPreview {
  transaction_type: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE";
  amount_paise: number;
  formatted_amount: string;
}

export interface MixedActionConfirmInput {
  transaction_type: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE";
  amount: number;
}

export interface ReminderDraftResponse {
  customer_id: string;
  customer_name: string;
  balance_paise: number;
  formatted_balance: string;
  phone: string | null;
  phone_valid: boolean;
  has_pending_balance: boolean;
  message: string;
  whatsapp_url: string | null;
  status_reason: string | null;
}

export type ClarificationReason =
  | "ambiguous_direction"
  | "missing_customer"
  | "missing_amount"
  | "incomplete_sentence"
  | "unrecognized_speech";

export interface ClarificationContext {
  pending_intent: string;
  pending_transaction_type: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE" | null;
  pending_customer_name: string | null;
  pending_amount_paise: number | null;
  missing_field: "customer" | "amount" | "direction";
  original_transcript: string;
}

export interface VoiceDraftResponse {
  draft_id: string;
  parser_mode: "gemini" | "groq" | "local_fallback";
  extraction: LLMExtraction;
  amount_paise: number | null;
  formatted_amount: string | null;
  normalized_customer_name: string | null;
  requires_confirmation: boolean;
  disambiguation_required: boolean;
  customer_candidates: CustomerCandidate[];
  matched_customer: CustomerCandidate | null;
  target_disambiguation_required: boolean;
  target_candidates: TargetTransactionPreview[];
  target_transaction: TargetTransactionPreview | null;
  balance_query_result: CustomerCandidate | null;
  daily_summary: DailySummaryResponse | null;
  mixed_actions: MixedActionPreview[];
  reminder_draft: ReminderDraftResponse | null;
  pending_clarification: ClarificationContext | null;
  clarification_reason: ClarificationReason | null;
  resolved_transcript: string | null;
  readback_text: string;
  db_mutated: false;
}

export interface ConfirmTransactionPayload {
  intent: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE" | "MIXED_TRANSACTION" | "CORRECTION" | "UNDO";
  raw_transcript: string;
  customer_name?: string | null;
  selected_customer_id?: string | null;
  amount?: number | null;
  mixed_actions?: MixedActionConfirmInput[] | null;
  target_transaction_id?: string | null;
  idempotency_key?: string;
  language: AppLanguage;
}

export interface ConfirmTransactionResponse {
  status: "saved" | "duplicate_ignored";
  action: "CREATE" | "CORRECT" | "UNDO";
  transaction_id: string | null;
  voided_transaction_id: string | null;
  customer_id: string | null;
  customer_name: string | null;
  customer_created: boolean;
  transaction_type: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE" | null;
  amount_paise: number;
  formatted_amount: string;
  balance_paise: number | null;
  formatted_balance: string | null;
  batch_id?: string | null;
  saved_transaction_ids?: string[];
  spoken_confirmation: string;
}

export interface CustomerSummary {
  id: string;
  name: string;
  phone?: string | null;
  balance_paise: number;
  formatted_balance: string;
  transaction_count: number;
  last_transaction_type: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE" | null;
  last_transaction_amount_paise: number | null;
  last_transaction_formatted_amount: string | null;
  last_transaction_at: string | null;
}

export interface CustomerHistoryItem {
  id: string;
  type: "CREDIT_GIVEN" | "PAYMENT_RECEIVED" | "CASH_SALE";
  amount_paise: number;
  formatted_amount: string;
  raw_transcript: string;
  created_at: string;
  voided_at: string | null;
  supersedes_id: string | null;
  superseded_by_id: string | null;
  status: "active" | "voided" | "corrected";
}

export interface CustomerHistoryResponse {
  customer: CustomerSummary;
  transactions: CustomerHistoryItem[];
}

export interface SettingsResponse {
  language: AppLanguage;
  onboarding_completed: boolean;
}

export class ApiRequestError extends Error {
  status: number;
  code?: string;
  candidates?: CustomerCandidate[];
  targetCandidates?: TargetTransactionPreview[];

  constructor(
    message: string,
    status: number,
    code?: string,
    candidates?: CustomerCandidate[],
    targetCandidates?: TargetTransactionPreview[]
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.candidates = candidates;
    this.targetCandidates = targetCandidates;
  }
}

async function parseErrorResponse(res: Response, fallbackMsg: string): Promise<ApiRequestError> {
  try {
    const body = await res.json();
    const message = body?.error?.message || fallbackMsg;
    return new ApiRequestError(
      message,
      res.status,
      body?.error?.code,
      body?.candidates,
      body?.target_candidates
    );
  } catch {
    return new ApiRequestError(fallbackMsg, res.status);
  }
}

export async function fetchSettings(): Promise<SettingsResponse> {
  const res = await fetch(apiUrl("/api/settings"));
  if (!res.ok) {
    throw await parseErrorResponse(res, "Failed to load settings");
  }
  return res.json();
}

export async function updateSettings(language: AppLanguage): Promise<SettingsResponse> {
  const res = await fetch(apiUrl("/api/settings"), {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language }),
  });
  if (!res.ok) {
    throw await parseErrorResponse(res, "Failed to update settings");
  }
  return res.json();
}

export async function parseVoiceTranscript(
  transcript: string,
  languageHint?: AppLanguage,
  selectedCustomerId?: string | null,
  clarificationContext?: ClarificationContext | null
): Promise<VoiceDraftResponse> {
  const res = await fetch(apiUrl("/api/voice/parse"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      transcript,
      language_hint: languageHint,
      selected_customer_id: selectedCustomerId || null,
      clarification_context: clarificationContext || null,
    }),
  });
  if (!res.ok) {
    throw await parseErrorResponse(res, "Parse request failed");
  }
  return res.json();
}

export async function confirmTransaction(
  payload: ConfirmTransactionPayload
): Promise<ConfirmTransactionResponse> {
  const res = await fetch(apiUrl("/api/transactions/confirm"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw await parseErrorResponse(res, "Could not save transaction");
  }
  return res.json();
}

export async function fetchCustomers(query?: string): Promise<CustomerSummary[]> {
  const qs = query && query.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
  const res = await fetch(apiUrl(`/api/customers${qs}`));
  if (!res.ok) {
    throw await parseErrorResponse(res, "Could not load customers");
  }
  return res.json();
}

export async function fetchCustomerHistory(customerId: string): Promise<CustomerHistoryResponse> {
  const res = await fetch(apiUrl(`/api/customers/${encodeURIComponent(customerId)}/history`));
  if (!res.ok) {
    throw await parseErrorResponse(res, "Could not load customer history");
  }
  return res.json();
}

export async function fetchDailySummary(
  language: AppLanguage,
  date?: string
): Promise<DailySummaryResponse> {
  const params = new URLSearchParams({ language });
  if (date) params.set("date", date);
  const res = await fetch(apiUrl(`/api/summary/daily?${params.toString()}`));
  if (!res.ok) {
    throw await parseErrorResponse(res, "Could not load daily summary");
  }
  return res.json();
}

export async function updateCustomerPhone(
  customerId: string,
  phone: string
): Promise<CustomerSummary> {
  const res = await fetch(
    apiUrl(`/api/customers/${encodeURIComponent(customerId)}/phone`),
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ phone }),
    }
  );
  if (!res.ok) {
    throw await parseErrorResponse(res, "Invalid phone number");
  }
  return res.json();
}

export async function createCustomerReminder(
  customerId: string,
  language: AppLanguage
): Promise<ReminderDraftResponse> {
  const params = new URLSearchParams({ language });
  const res = await fetch(
    apiUrl(`/api/customers/${encodeURIComponent(customerId)}/reminder?${params.toString()}`),
    { method: "POST" }
  );
  if (!res.ok) {
    throw await parseErrorResponse(res, "Could not prepare reminder");
  }
  return res.json();
}
