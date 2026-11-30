import { ApiError } from "@/services/api";

/** Field-level validation messages from an API error, keyed by field path. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (error instanceof ApiError && Array.isArray(error.body.errors)) {
    return Object.fromEntries(error.body.errors.map((e) => [e.field, e.message]));
  }
  return {};
}

export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

export function isApiError(error: unknown, code?: string): error is ApiError {
  return error instanceof ApiError && (code === undefined || error.code === code);
}
