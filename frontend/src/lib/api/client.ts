import { reloadPage, replacePage } from "@/lib/openPage";
import { clearSession, getAccessToken, getSession, keyOf, sameKey, setSession } from "@/lib/session/store";
import { oneTabAtATime } from "@/lib/session/tabs";
import { ApiError, errorFromResponse } from "./errors";
import { API_MESSAGES } from "./messages";
import type { SignedIn } from "./types";

export type Auth = "session" | "none" | { bearer: string };
export type QueryValue = string | number | boolean | undefined | null;
type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export interface RequestOptions {
  method?: Method;
  body?: unknown;
  form?: FormData;
  query?: Record<string, QueryValue>;
  auth?: Auth;
  keepalive?: boolean;
  signal?: AbortSignal;
}

export interface DownloadedFile {
  blob: Blob;
  fileName: string | null;
}

export const SIGN_IN_PATH = "/sign-in";
export const RELOAD_WAIT_MS = 5_000;
export const RENEW_AGAIN_AFTER_MS = 1_000;
const REFRESH_PATH = "/api/auth/refresh";
const LOGOUT_PATH = "/api/auth/logout";
const PLAN_ENDED = "plan_ended";
const SIGN_IN_AGAIN = "sign_in_again";
const SESSION_CHANGED = "session_changed";
const TYPED_TEXT_PARAMS = ["q", "search", "patient", "born", "birth_date"];

export function signInReturningHere(): string {
  const kept = new URLSearchParams(window.location.search);
  TYPED_TEXT_PARAMS.forEach((name) => kept.delete(name));
  const query = kept.toString();
  const here = `${window.location.pathname}${query ? `?${query}` : ""}`;
  return here.startsWith(SIGN_IN_PATH) || here === "/" ? SIGN_IN_PATH : `${SIGN_IN_PATH}?next=${encodeURIComponent(here)}`;
}

let refreshing: Promise<boolean> | null = null;
let scopedSignal: AbortSignal | undefined;
let leaving = false;

export function leaveSessionToNextPage(): void {
  leaving = true;
}

export function withAbortSignal<T>(signal: AbortSignal, start: () => Promise<T>): Promise<T> {
  const outer = scopedSignal;
  scopedSignal = signal;
  try {
    return start();
  } finally {
    scopedSignal = outer;
  }
}

export function endSession(): void {
  clearSession();
  replacePage(signInReturningHere());
}

export function urlFor(path: string, query?: Record<string, QueryValue>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined || value === null || value === "") continue;
    params.set(key, String(value));
  }
  const search = params.toString();
  return search ? `${path}?${search}` : path;
}

function tokenFor(auth: Auth): string | null {
  if (auth === "session") return getAccessToken();
  if (auth === "none") return null;
  return auth.bearer;
}

function send(path: string, options: RequestOptions, auth: Auth): Promise<Response> {
  const headers = new Headers({ Accept: "application/json" });
  const token = tokenFor(auth);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let body: BodyInit | undefined;
  if (options.form) {
    body = options.form;
  } else if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(options.body);
  }
  const method = options.method ?? (body === undefined ? "GET" : "POST");
  const init: RequestInit = { method, headers, body, credentials: "same-origin", cache: "no-store", ...(options.signal ? { signal: options.signal } : {}) };
  return fetch(urlFor(path, options.query), options.keepalive ? { ...init, keepalive: true } : init);
}

function pause(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

async function waitForNextPage(): Promise<never> {
  await pause(RELOAD_WAIT_MS);
  throw new ApiError(409, SESSION_CHANGED, API_MESSAGES.reloadTab);
}

function reloadForAnotherSession(): Promise<never> {
  reloadPage();
  return waitForNextPage();
}

function postRefresh(): Promise<Response> {
  return oneTabAtATime(() => fetch(REFRESH_PATH, { method: "POST", credentials: "same-origin", cache: "no-store" }));
}

async function renewal(): Promise<Response> {
  const first = await postRefresh();
  if (first.status !== 401 || getSession().user === null) return first;
  await pause(RENEW_AGAIN_AFTER_MS);
  return postRefresh();
}

async function performRefresh(): Promise<boolean> {
  if (leaving) return waitForNextPage();
  const response = await renewal();
  if (!response.ok) return false;
  const signedIn = (await response.json()) as SignedIn;
  const held = getSession().user;
  if (held !== null && !sameKey(keyOf(held), keyOf(signedIn.user))) return reloadForAnotherSession();
  setSession(signedIn);
  return true;
}

export function refreshSession(): Promise<boolean> {
  refreshing ??= performRefresh().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

async function refusal(response: Response): Promise<unknown> {
  if (response.status !== 403) return null;
  const body = (await response
    .clone()
    .json()
    .catch(() => null)) as { error?: unknown } | null;
  return body?.error ?? null;
}

async function signInAgain(): Promise<void> {
  await oneTabAtATime(() => fetch(LOGOUT_PATH, { method: "POST", credentials: "same-origin", cache: "no-store" })).catch(() => null);
  endSession();
}

async function authorised(path: string, given: RequestOptions): Promise<Response> {
  const options = given.signal || !scopedSignal ? given : { ...given, signal: scopedSignal };
  const auth = options.auth ?? "session";
  const response = await send(path, options, auth);
  const refused = auth === "session" ? await refusal(response) : null;
  if (refused === SIGN_IN_AGAIN) await signInAgain();
  if (refused === PLAN_ENDED && !(await refreshSession())) endSession();
  if (response.status !== 401 || auth !== "session") return response;
  if (await refreshSession()) {
    const retried = await send(path, options, auth);
    if (retried.status !== 401) return retried;
  }
  endSession();
  throw new ApiError(401, "unauthorized", API_MESSAGES.signInAgain);
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await authorised(path, options);
  if (!response.ok) throw await errorFromResponse(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export async function requestNothing(path: string, options: RequestOptions = {}): Promise<void> {
  const response = await authorised(path, options);
  if (!response.ok) throw await errorFromResponse(response);
}

function fileNameFrom(disposition: string | null): string | null {
  const marker = "filename=";
  const start = disposition ? disposition.indexOf(marker) : -1;
  if (!disposition || start < 0) return null;
  const value = disposition.slice(start + marker.length).split(";")[0] ?? "";
  return value.replaceAll('"', "").trim() || null;
}

export async function requestFile(path: string, options: RequestOptions = {}): Promise<DownloadedFile> {
  const response = await authorised(path, options);
  if (!response.ok) throw await errorFromResponse(response);
  return { blob: await response.blob(), fileName: fileNameFrom(response.headers.get("Content-Disposition")) };
}
