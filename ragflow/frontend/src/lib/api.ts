import { API_URL } from "@/lib/config";
import { accessToken } from "@/lib/supabase";

/** Mirrors backend/app/models/health.py. */
export interface HealthStatus {
  status: "ok";
  service: string;
  version: string;
}

/** Mirrors backend/app/models/index.py. */
export interface IndexState {
  status: "pending" | "indexing" | "completed" | "failed";
  indexed_chunks: number;
  total_chunks: number;
  error_message: string | null;
}

export interface OcrState {
  status: "offered" | "pending" | "running" | "completed" | "failed";
  damaged_pages: number;
  done_pages: number;
  error_message: string | null;
}

export interface IndexOverview {
  model_available: boolean;
  problem: string | null;
  /** "worker": the server indexes in the background. "on_demand": this app drives it step by step. */
  index_mode: "worker" | "on_demand";
  /** Where OCR runs: on the server, in this browser, or nowhere. */
  ocr_mode: "server" | "browser" | "off";
}

export type FileType = "pdf" | "txt" | "md";

/** Mirrors backend/app/models/document.py. */
export interface DocumentItem {
  id: string;
  original_filename: string;
  file_type: FileType;
  file_size: number;
  status: "processing" | "ready" | "failed";
  uploaded_at: string;
  page_count: number | null;
  pages_without_text: number | null;
  error_message: string | null;
  index: IndexState | null;
  /** Set only for PDFs with damaged pages. */
  ocr: OcrState | null;
}

export interface DocumentList {
  items: DocumentItem[];
  total: number;
  max_upload_bytes: number;
}

/** Mirrors backend/app/models/search.py. */
export interface SearchResult {
  rank: number;
  score: number;
  similarity: number | null;
  keyword_score: number | null;
  rerank_score: number | null;
  document_id: string;
  filename: string;
  file_type: FileType;
  chunk_index: number;
  page_start: number | null;
  page_end: number | null;
  text: string;
}

export interface SearchResponse {
  results: SearchResult[];
  unindexed_documents: number;
  /** False means the results are in hybrid search order. */
  reranked: boolean;
}

/** Mirrors backend/app/models/chat.py. */
export interface Citation {
  number: number;
  document_id: string;
  filename: string;
  chunk_index: number;
  page_start: number | null;
  page_end: number | null;
  text: string;
}

export interface ChatResponse {
  /** False means the answer says the documents do not contain it. */
  answered: boolean;
  answer: string;
  citations: Citation[];
  unindexed_documents: number;
  /** PDF pages the question named; empty for an ordinary question. */
  pages: number[];
  notice: string | null;
}

/** A failed API call, with a message that can be shown to the user. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number = 0,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Sent when the server rejects the user's token, so the app can sign out. */
export const SIGNED_OUT_EVENT = "ragflow:signed-out";

const UNREACHABLE = "Could not reach the API. Check that the backend is running.";

function toApiError(status: number, body: unknown): ApiError {
  const message = (body as { error?: { message?: string } } | null)?.error
    ?.message;
  return new ApiError(message ?? `Request failed with status ${status}.`, status);
}

async function authHeader(signedIn: boolean): Promise<Record<string, string>> {
  if (!signedIn) return {};
  const token = await accessToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function rejected(status: number, signedIn: boolean) {
  if (status === 401 && signedIn && typeof window !== "undefined") {
    window.dispatchEvent(new Event(SIGNED_OUT_EVENT));
  }
}

async function request(
  path: string,
  init: RequestInit = {},
  signedIn = true,
): Promise<Response> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(15000),
      ...init,
      headers: { ...(await authHeader(signedIn)), ...init.headers },
    });
  } catch {
    throw new ApiError(UNREACHABLE);
  }
  if (!response.ok) {
    rejected(response.status, signedIn);
    throw toApiError(response.status, await response.json().catch(() => null));
  }
  return response;
}

export async function getHealth(): Promise<HealthStatus> {
  return (await request("/api/health", {}, false)).json();
}

export async function listDocuments(): Promise<DocumentList> {
  return (await request("/api/documents?limit=200")).json();
}

export async function deleteDocument(id: string): Promise<void> {
  await request(`/api/documents/${encodeURIComponent(id)}`, {
    method: "DELETE",
  });
}

/** Retry a failed index, or index a document again. */
export async function indexDocument(id: string): Promise<void> {
  await request(`/api/documents/${encodeURIComponent(id)}/index`, {
    method: "POST",
  });
}

/** Read the damaged pages of a PDF with OCR, in the background. */
export async function runOcr(id: string): Promise<void> {
  await request(`/api/documents/${encodeURIComponent(id)}/ocr`, {
    method: "POST",
  });
}

export async function getIndexStatus(): Promise<IndexOverview> {
  return (await request("/api/index/status")).json();
}

/** Embed for a few seconds, then return the document. Call again until it is searchable. */
export async function indexStep(id: string): Promise<DocumentItem> {
  const response = await request(`/api/documents/${encodeURIComponent(id)}/index/step`, {
    method: "POST",
    signal: AbortSignal.timeout(90000),
  });
  return response.json();
}

export async function getMe(): Promise<{ id: string; is_admin: boolean }> {
  return (await request("/api/me")).json();
}

/** The routes that take OCR text from the browser, for your documents or the demo's. */
export interface OcrApi {
  pages(id: string): Promise<{ pages: number[]; done: number[] }>;
  start(id: string): Promise<DocumentItem>;
  submit(id: string, page: number, text: string): Promise<DocumentItem>;
  failed(id: string): Promise<DocumentItem>;
}

export function ocrApi(base: "/api/documents" | "/api/admin/demo/documents"): OcrApi {
  const json = { "Content-Type": "application/json" };
  const at = (id: string) => `${base}/${encodeURIComponent(id)}/ocr`;
  return {
    async pages(id) {
      return (await request(`${at(id)}/pages`)).json();
    },
    async start(id) {
      return (await request(`${at(id)}/start`, { method: "POST" })).json();
    },
    async submit(id, page, text) {
      const response = await request(`${at(id)}/pages/${page}`, {
        method: "PUT",
        headers: json,
        body: JSON.stringify({ text }),
        signal: AbortSignal.timeout(90000), // the last page rebuilds the whole document
      });
      return response.json();
    },
    async failed(id) {
      return (await request(`${at(id)}/failed`, { method: "POST" })).json();
    },
  };
}

/** Administrator only: load the sample documents. */
export async function seedDemo(): Promise<{
  documents: { file: string; outcome: string }[];
  remaining: number;
  /** Demo documents whose damaged pages wait for this browser to read them. */
  ocr: { id: string; file: string }[];
}> {
  return (await request("/api/admin/demo/seed", { method: "POST", signal: AbortSignal.timeout(90000) })).json();
}

/** Administrator only: embed the next unfinished sample document for a few seconds. */
export async function demoStep(): Promise<{ remaining: number }> {
  return (await request("/api/admin/demo/step", { method: "POST", signal: AbortSignal.timeout(90000) })).json();
}

/** Uses XMLHttpRequest because fetch cannot report upload progress. */
export function uploadDocument(
  file: File,
  onProgress: (fraction: number) => void,
): Promise<DocumentItem> {
  return new Promise((resolve, reject) => {
    void accessToken().then((token) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_URL}/api/documents`);
      if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
      xhr.responseType = "json";
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress(event.loaded / event.total);
      };
      xhr.onload = () => {
        if (xhr.status === 201) resolve(xhr.response as DocumentItem);
        else {
          rejected(xhr.status, true);
          reject(toApiError(xhr.status, xhr.response));
        }
      };
      xhr.onerror = () => reject(new ApiError(UNREACHABLE));
      const form = new FormData();
      form.append("file", file);
      xhr.send(form);
    });
  });
}

/**
 * What the chat, search and preview screens need. The signed-in workspace and the
 * public demo implement it against different endpoints, so the screens are shared.
 */
export interface WorkspaceApi {
  mode: "user" | "demo";
  listDocuments(): Promise<DocumentList>;
  search(query: string, topK: number, documentIds?: string[]): Promise<SearchResponse>;
  ask(question: string, documentIds?: string[]): Promise<ChatResponse>;
  /** The stored original, for preview. */
  fetchFile(documentId: string): Promise<ArrayBuffer>;
}

function workspaceApi(mode: "user" | "demo"): WorkspaceApi {
  const signedIn = mode === "user";
  const base = signedIn ? "/api" : "/api/demo";
  const json = { "Content-Type": "application/json" };
  return {
    mode,
    async listDocuments() {
      return (await request(`${base}/documents?limit=${signedIn ? 200 : 50}`, {}, signedIn)).json();
    },
    async search(query, topK, documentIds) {
      const response = await request(
        `${base}/search`,
        {
          method: "POST",
          headers: json,
          body: JSON.stringify({
            query,
            top_k: topK,
            document_ids: documentIds?.length ? documentIds : undefined,
          }),
          // The first search also loads the model.
          signal: AbortSignal.timeout(60000),
        },
        signedIn,
      );
      return response.json();
    },
    async ask(question, documentIds) {
      const response = await request(
        `${base}/chat`,
        {
          method: "POST",
          headers: json,
          body: JSON.stringify({
            question,
            document_ids: documentIds?.length ? documentIds : undefined,
          }),
          // Search, then the model's reply.
          signal: AbortSignal.timeout(90000),
        },
        signedIn,
      );
      return response.json();
    },
    async fetchFile(documentId) {
      const response = await request(
        `${base}/documents/${encodeURIComponent(documentId)}/file`,
        { signal: AbortSignal.timeout(60000) },
        signedIn,
      );
      return response.arrayBuffer();
    },
  };
}

export const userApi = workspaceApi("user");
export const demoApi = workspaceApi("demo");

export interface DemoQuestion {
  text: string;
  kind: "fact" | "multi" | "page" | "table" | "bengali" | "absent";
  expect: string;
}

export interface DemoManifest {
  documents: {
    file: string;
    title: string;
    language: "en" | "bn";
    badge: string;
    ocr?: boolean;
    questions: DemoQuestion[];
  }[];
}

export async function getDemoQuestions(): Promise<DemoManifest> {
  return (await request("/api/demo/questions", {}, false)).json();
}
