/**
 * Helpers for <input type="datetime-local" step="1"> (browser-local wall time,
 * to the second). Values sent to the API are absolute ISO instants, so the
 * backend never has to guess the timezone.
 */

const pad = (n: number) => String(n).padStart(2, "0");

function format(date: Date): string {
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
  );
}

export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? "" : format(date);
}

export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

export function nowLocalInput(): string {
  return format(new Date());
}

/** True when two timestamps denote the same instant (ignores offset spelling). */
export function sameInstant(a: string | null | undefined, b: string | null | undefined): boolean {
  if (!a || !b) return !a && !b;
  return new Date(a).getTime() === new Date(b).getTime();
}
