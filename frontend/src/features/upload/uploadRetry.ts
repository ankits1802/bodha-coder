import { ApiError } from "@/lib/api/errors";

export const RETRY_DELAYS_MS: readonly number[] = [2_000, 8_000];

const RETRIED_STATUSES: readonly number[] = [408, 429];
const SERVER_ERROR = 500;

export type Wait = (milliseconds: number, signal?: AbortSignal) => Promise<void>;

export interface RetryPolicy {
  delays: readonly number[];
  isTransient: (error: unknown) => boolean;
}

export const pause: Wait = (milliseconds, signal) =>
  new Promise((resolve) => {
    if (signal?.aborted) {
      resolve();
      return;
    }
    const stop = () => {
      clearTimeout(timer);
      resolve();
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", stop);
      resolve();
    }, milliseconds);
    signal?.addEventListener("abort", stop, { once: true });
  });

export function isTransient(error: unknown): boolean {
  if (error instanceof ApiError) return RETRIED_STATUSES.includes(error.status) || error.status >= SERVER_ERROR;
  return error instanceof TypeError;
}

export const UPLOAD_RETRIES: RetryPolicy = { delays: RETRY_DELAYS_MS, isTransient };

export async function withRetries<T>(send: () => Promise<T>, wait: Wait = pause, policy: RetryPolicy = UPLOAD_RETRIES, signal?: AbortSignal): Promise<T> {
  for (const delay of policy.delays) {
    try {
      return await send();
    } catch (error) {
      if (signal?.aborted || !policy.isTransient(error)) throw error;
      await (signal ? wait(delay, signal) : wait(delay));
      signal?.throwIfAborted();
    }
  }
  return send();
}
