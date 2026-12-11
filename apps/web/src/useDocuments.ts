import { useCallback, useEffect, useState } from "react";
import { listDocuments, type ListedDocument } from "./api/documents";
import { inProgress } from "./describe";

const CHECK_EVERY_MS = 2_000;

const newestFirst = (documents: ListedDocument[]) =>
  [...documents].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));

/** The documents, newest first. While the list is shown, asks again as long as any is being read. */
export function useDocuments(openId: string | null) {
  const listShown = openId === null;
  // The page the list was last fetched for. Until then, a missing document may just be new.
  const [checkedId, setCheckedId] = useState<string | null>(null);
  const [documents, setDocuments] = useState<ListedDocument[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  const load = useCallback(
    () =>
      listDocuments().then(
        (found) => {
          setDocuments(newestFirst(found));
          setProblem(null);
        },
        (error: Error) => setProblem(error.message),
      ),
    [],
  );

  // On every page change: documents and their statuses may have changed meanwhile.
  useEffect(() => {
    void load().then(() => setCheckedId(openId));
  }, [openId, load]);

  useEffect(() => {
    if (!listShown || !documents?.some((d) => inProgress(d.reading_status))) return;
    const timer = setTimeout(() => void load(), CHECK_EVERY_MS);
    return () => clearTimeout(timer);
  }, [listShown, documents, load]);

  return { documents, problem, load, checked: checkedId === openId };
}
