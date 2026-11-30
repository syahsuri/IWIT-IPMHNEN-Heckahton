import { useEffect } from "react";

/** Name the browser tab after the page ("Candidates · IWIT"). */
export function usePageTitle(title: string | undefined) {
  useEffect(() => {
    if (title) document.title = `${title} · IWIT`;
  }, [title]);
}
