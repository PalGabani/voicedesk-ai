const apiBase = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

type RequestBody = BodyInit | Record<string, unknown> | null;
type ApiRequestInit = Omit<RequestInit, "body"> & { body?: RequestBody };

export async function apiRequest<T>(
  path: string,
  init: ApiRequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  const token = window.localStorage.getItem("voicedesk_access_token");
  if (token) headers.set("Authorization", `Bearer ${token}`);

  let body: BodyInit | null | undefined;
  if (init.body instanceof FormData || typeof init.body === "string" || init.body === null) {
    body = init.body;
  } else if (init.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.body);
  }

  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers,
    body,
  });
  if (response.status === 204) return undefined as T;

  const payload = (await response.json()) as { detail?: string } & T;
  if (!response.ok) {
    throw new Error(payload.detail ?? `Request failed (${response.status})`);
  }
  return payload;
}

export type Agent = {
  id: string;
  name: string;
  description: string;
  language: string;
  voice: string;
  speaking_rate: number;
  greeting: string;
  system_prompt: string;
  fallback_text: string;
  business_hours: Record<string, unknown>;
  escalation_rules: Record<string, unknown>;
  permitted_tools: string[];
  knowledge_base_ids: string[];
  max_call_duration: number;
  status: "draft" | "published" | "paused" | "archived";
  active_version_id: string | null;
  updated_at: string;
};

export type KnowledgeBase = {
  id: string;
  name: string;
  created_at: string;
};

export type KnowledgeDocument = {
  id: string;
  knowledge_base_id: string;
  file_name: string;
  source_type: string;
  source_url: string | null;
  status: string;
  error_message: string | null;
  chunk_count: number;
  created_at: string;
};

export type Customer = {
  id: string;
  external_id: string | null;
  name: string;
  email: string;
  phone: string;
  tags: string[];
  created_at: string;
  updated_at: string;
};

export type Appointment = {
  id: string;
  customer_id: string;
  conversation_id: string | null;
  starts_at: string;
  duration_minutes: number;
  status: "booked" | "cancelled" | "completed";
  notes: string;
  created_at: string;
};

export type Ticket = {
  id: string;
  ticket_number: string;
  customer_id: string | null;
  conversation_id: string | null;
  subject: string;
  category: string;
  priority: string;
  source: string;
  description: string;
  status: string;
  assignee_id: string | null;
  created_at: string;
  updated_at: string;
};

export type TicketComment = {
  id: string;
  author_id: string;
  body: string;
  is_internal: boolean;
  created_at: string;
};

export type TicketDetail = Ticket & { comments: TicketComment[] };

export type Conversation = {
  id: string;
  agent_id: string;
  agent_version_id: string | null;
  customer_id: string | null;
  status: string;
  started_at: string;
  ended_at: string | null;
  duration_seconds: number;
  summary: string | null;
  intent: string | null;
  sentiment: string | null;
  resolution_status: string | null;
  escalation_required: boolean;
  escalation_reason: string | null;
  action_items: string[];
  first_response_latency_ms: number | null;
  estimated_cost_usd: number;
};

export type ConversationMessage = {
  id: string;
  role: string;
  content: string;
  provider_event_id: string | null;
  created_at: string;
};

export type ToolExecution = {
  id: string;
  tool_name: string;
  status: string;
  result: Record<string, unknown> | null;
  error_message: string | null;
  latency_ms: number | null;
  created_at: string;
};

export type ConversationDetail = Conversation & {
  messages: ConversationMessage[];
  tool_executions: ToolExecution[];
};

export type DailyActivity = {
  day: string;
  conversations: number;
  completed: number;
  escalated: number;
};

export type AnalyticsOverview = {
  period_days: number;
  total_conversations: number;
  active_conversations: number;
  completed_conversations: number;
  escalated_conversations: number;
  failed_conversations: number;
  analyzed_conversations: number;
  ai_resolution_rate_percent: number | null;
  average_duration_seconds: number;
  average_first_response_latency_ms: number | null;
  estimated_cost_usd: number;
  tool_executions: number;
  successful_tool_executions: number;
  monthly_voice_seconds: number;
  monthly_voice_limit_seconds: number;
  daily_activity: DailyActivity[];
  top_intents: { intent: string; conversations: number }[];
  model_usage: { model: string; voice_seconds: number }[];
};

export type UsageSummary = {
  month: string;
  voice_seconds: number;
  voice_limit_seconds: number;
  estimated_cost_usd: number;
  plan_name: string;
  subscription_status: string;
  agent_count: number;
  agent_limit: number;
  concurrent_session_limit: number;
  alert_threshold_percent: number;
  alert_state: "normal" | "warning" | "limit_reached";
};

export type OrganizationMember = {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: string;
};

export type WorkspaceSummary = {
  id: string;
  name: string;
  slug: string;
  role: string;
  is_current: boolean;
};

export type OrganizationRead = {
  id: string;
  name: string;
  slug: string;
  role: string;
};

export type OrganizationInvitation = {
  id: string;
  email: string;
  role: string;
  expires_at: string;
  accepted_at: string | null;
};

export type InvitationCreated = OrganizationInvitation & {
  invitation_url: string;
};

export type EvaluationCase = {
  id: string;
  agent_id: string;
  name: string;
  prompt: string;
  expected_answer_contains: string[];
  expected_tool_names: string[];
  forbidden_tool_names: string[];
  created_at: string;
};

export type EvaluationRun = {
  id: string;
  case_id: string;
  agent_version_id: string;
  passed: boolean;
  actual_answer: string;
  actual_tool_names: string[];
  failures: string[];
  duration_ms: number;
  created_at: string;
};
