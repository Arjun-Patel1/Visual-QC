export interface DefectBox {
  label: string;
  confidence: number;
  bbox_xyxy: [number, number, number, number];
  overlaps_foreground: boolean;
  foreground_overlap_ratio: number;
}

export interface Violation {
  rule_id: string;
  severity: "blocker" | "major" | "minor";
  action: string;
  confidence: number;
  message: string;
}

export interface RemediationSummary {
  attempted: boolean;
  reverted_to_original: boolean;
  revert_reason?: string | null;
  actions_applied: string[];
}

export interface JobItemResult {
  compliance_before: boolean;
  compliance_after: boolean;
  status: "COMPLETED" | "NEEDS_RESHOOT" | "NEEDS_REVIEW" | "FAILED";
  violations: Violation[];
  warnings: string[];
  remediation: RemediationSummary;
  model_versions: Record<string, string>;
  latency_ms: number;
}

export interface UploadTarget {
  item_id: string;
  input_object_key: string;
  upload_url: string;
  content_type: string;
}

export interface BatchItemSummary {
  item_id: string;
  status: string;
  input_key: string;
  upload_url?: string | null;
  original_url?: string | null;
  fixed_url?: string | null;
  compliance_before?: boolean | null;
  compliance_after?: boolean | null;
  result_json?: JobItemResult | null;
}

export interface BatchSummary {
  batch_id: string;
  status: string;
  rule_profile_id: string;
  total_items: number;
  upload_targets?: UploadTarget[];
  items: BatchItemSummary[];
}

export class ApiError extends Error {
  code: string;
  status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "http://localhost:8000";

function getDevApiKey(): string {
  if (typeof window === "undefined") return "";
  return window.localStorage.getItem("vqc_api_key") || "";
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let code = "REQUEST_FAILED";
    let message = `Request failed with status ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail?.code) code = data.detail.code;
      if (data?.detail?.message) message = data.detail.message;
    } catch {
      // ignore parse errors
    }
    throw new ApiError(code, message, res.status);
  }
  return res.json() as Promise<T>;
}

export async function auditByUrl(url: string, profileKey: string): Promise<JobItemResult> {
  const res = await fetch(`${API_BASE}/v1/audit/url`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ url, rule_profile_id: profileKey }),
  });
  return handleResponse<JobItemResult>(res);
}

export async function auditByFile(file: File, profileKey: string): Promise<JobItemResult> {
  const form = new FormData();
  form.append("file", file);
  form.append("rule_profile_id", profileKey);
  const res = await fetch(`${API_BASE}/v1/audit/upload`, {
    method: "POST",
    body: form,
  });
  return handleResponse<JobItemResult>(res);
}

export async function uploadFileToPresignedUrl(uploadUrl: string, file: File): Promise<void> {
  const res = await fetch(uploadUrl, {
    method: "PUT",
    headers: { "Content-Type": file.type },
    body: file,
  });
  if (!res.ok) {
    throw new Error(`Upload failed (${res.status}) for ${file.name}`);
  }
}

export async function createBatch(
  ruleProfileId: string,
  items: {
    filename?: string;
    content_type?: string;
    product_title?: string;
    product_category?: string;
    sku_id?: string;
    auto_fix: boolean;
  }[]
): Promise<BatchSummary> {
  const res = await fetch(`${API_BASE}/v1/batches`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": getDevApiKey(),
      "Idempotency-Key": crypto.randomUUID(),
    },
    body: JSON.stringify({ rule_profile_id: ruleProfileId, items }),
  });
  return handleResponse<BatchSummary>(res);
}

export async function commitBatch(batchId: string): Promise<BatchSummary> {
  const res = await fetch(`${API_BASE}/v1/batches/${batchId}/commit`, {
    method: "POST",
    headers: { "X-API-Key": getDevApiKey() },
  });
  return handleResponse<BatchSummary>(res);
}

export async function getBatch(batchId: string): Promise<BatchSummary> {
  const res = await fetch(`${API_BASE}/v1/batches/${batchId}`, {
    headers: { "X-API-Key": getDevApiKey() },
  });
  return handleResponse<BatchSummary>(res);
}

export function subscribeBatchStream(
  batchId: string,
  onEvent: (data: { item_id: string; status: string }) => void,
  onError?: (err: Event) => void
): EventSource {
  const es = new EventSource(`${API_BASE}/v1/batches/${batchId}/stream`);
  es.addEventListener("item_update", (ev) => {
    try {
      const parsed = JSON.parse((ev as MessageEvent).data);
      onEvent(parsed);
    } catch {
      // ignore malformed event
    }
  });
  if (onError) es.onerror = onError;
  return es;
}

export async function submitOverride(
  itemId: string,
  overrideStatus: string,
  reason?: string
): Promise<{ item_id: string; override_status: string; status: string }> {
  const res = await fetch(`${API_BASE}/v1/items/${itemId}/override`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-API-Key": getDevApiKey(),
    },
    body: JSON.stringify({ override_status: overrideStatus, reason }),
  });
  return handleResponse(res);
}
