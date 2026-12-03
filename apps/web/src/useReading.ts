import { useEffect, useState } from "react";
import { getReading, startReading, type Reading } from "./api/documents";
import { inProgress } from "./describe";

const CHECK_EVERY_MS = 2_000;
const SLOW_AFTER_MS = 15_000;

/** A document's reading, asked for again until it settles. */
export function useReading(id: string) {
  const [reading, setReading] = useState<Reading | null>(null);
  const [slow, setSlow] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [round, setRound] = useState(0); // Raised to start asking again.

  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const since = Date.now();
    const check = async () => {
      try {
        const latest = await getReading(id);
        if (stopped) return;
        setReading(latest);
        setProblem(null);
        setSlow(latest.status === "waiting" && Date.now() - since >= SLOW_AFTER_MS);
        if (inProgress(latest.status)) timer = setTimeout(check, CHECK_EVERY_MS);
      } catch (error) {
        if (!stopped) setProblem((error as Error).message);
      }
    };
    void check();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [id, round]);

  const retry = () => setRound((n) => n + 1);

  async function readAgain() {
    setReading(await startReading(id));
    setSlow(false);
    retry();
  }

  return { reading, slow, problem, retry, readAgain };
}
