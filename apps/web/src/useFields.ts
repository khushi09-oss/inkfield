import { useEffect, useState } from "react";
import { getFields, type Fields } from "./api/documents";

type Loaded = { id: string; fields: Fields | null; problem: string | null };

/** The fields found in a document, asked for once it has been read. */
export function useFields(id: string, ready: boolean) {
  const [loaded, setLoaded] = useState<Loaded | null>(null);

  useEffect(() => {
    if (!ready) return;
    let stopped = false;
    getFields(id)
      .then((fields) => !stopped && setLoaded({ id, fields, problem: null }))
      .catch((error: Error) => !stopped && setLoaded({ id, fields: null, problem: error.message }));
    return () => {
      stopped = true;
    };
  }, [id, ready]);

  // What was loaded for another document, or before a re-reading, is not shown.
  const current = ready && loaded?.id === id ? loaded : null;
  return { fields: current?.fields ?? null, problem: current?.problem ?? null };
}
