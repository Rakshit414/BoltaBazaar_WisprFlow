import { AppLanguage } from "../i18n";

const API_BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/+$/, "");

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

export interface VoiceDraftResponse {
  parser_mode: "gemini" | "groq" | "local_fallback";
  extraction: LLMExtraction;
  amount_paise: number | null;
  formatted_amount: string | null;
  normalized_customer_name: string | null;
  requires_confirmation: boolean;
  readback_text: string;
  db_mutated: false;
}

export interface HealthResponse {
  status: string;
  database: string;
  database_connected: boolean;
  parser_mode: string;
}

export interface SettingsResponse {
  language: AppLanguage;
  onboarding_completed: boolean;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_BASE}/api/health`);
  if (!res.ok) {
    throw new Error("Health check failed");
  }
  return res.json();
}

export async function fetchSettings(): Promise<SettingsResponse> {
  const res = await fetch(`${API_BASE}/api/settings`);
  if (!res.ok) {
    throw new Error("Failed to load settings");
  }
  return res.json();
}

export async function updateSettings(language: AppLanguage): Promise<SettingsResponse> {
  const res = await fetch(`${API_BASE}/api/settings`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ language }),
  });
  if (!res.ok) {
    throw new Error("Failed to update settings");
  }
  return res.json();
}

export async function parseVoiceTranscript(
  transcript: string,
  languageHint?: AppLanguage
): Promise<VoiceDraftResponse> {
  const res = await fetch(`${API_BASE}/api/voice/parse`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ transcript, language_hint: languageHint }),
  });
  if (!res.ok) {
    throw new Error("Parse request failed");
  }
  return res.json();
}
