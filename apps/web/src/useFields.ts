import { useCallback, useEffect, useState } from "react";
import { askGemini, correctField, getFields, undoCorrection, type Fields } from "./api/documents";

type Loaded = { id: string; fields: Fields | null; problem: string | null };

/** The fields found in a document, asked for once it has been read. */
export function useFields(id: string, ready: boolean) {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [asking, setAsking] = useState(false);
  const [askProblem, setAskProblem] = useState<{ id: string; message: string } | null>(null);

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

  /** Ask Gemini for the missing fields. Only called when the person presses the button. */
  const ask = useCallback(() => {
    setAsking(true);
    setAskProblem(null);
    askGemini(id)
      .then((fields) => setLoaded({ id, fields, problem: null }))
      .catch((error: Error) => setAskProblem({ id, message: error.message }))
      .finally(() => setAsking(false));
  }, [id]);

  const correct = useCallback(
    async (key: string, value: string) => {
      const fields = await correctField(id, key, value);
      setLoaded({ id, fields, problem: null });
    },
    [id],
  );

  const undo = useCallback(
    async (key: string) => {
      const fields = await undoCorrection(id, key);
      setLoaded({ id, fields, problem: null });
    },
    [id],
  );

  // What was loaded for another document, or before a re-reading, is not shown.
  const current = ready && loaded?.id === id ? loaded : null;
  return {
    fields: current?.fields ?? null,
    problem: current?.problem ?? null,
    ask,
    asking,
    correct,
    undo,
    askProblem: askProblem?.id === id ? askProblem.message : null,
  };
}
