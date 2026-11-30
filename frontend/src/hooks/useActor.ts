import { useCallback, useSyncExternalStore } from "react";

import { setActor } from "@/services/api";

const STORAGE_KEY = "iwit.actor";
const listeners = new Set<() => void>();

function read(): string {
  try {
    return localStorage.getItem(STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
}

let current = read();
setActor(current);

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

/**
 * Which team member is using this browser. There is no login in the local
 * version; the name is sent as X-Actor so the activity log stays attributable.
 */
export function useActor() {
  const actor = useSyncExternalStore(subscribe, () => current);
  const update = useCallback((name: string) => {
    current = name;
    setActor(name);
    try {
      if (name) localStorage.setItem(STORAGE_KEY, name);
      else localStorage.removeItem(STORAGE_KEY);
    } catch {
      /* ignore */
    }
    listeners.forEach((listener) => listener());
  }, []);
  return [actor, update] as const;
}
