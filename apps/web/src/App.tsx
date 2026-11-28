import { useEffect, useState } from "react";
import { fetchHealth } from "./api/health";

type Connection = "checking" | "connected" | "not reachable";

export function App() {
  const [connection, setConnection] = useState<Connection>("checking");

  useEffect(() => {
    fetchHealth().then(
      () => setConnection("connected"),
      () => setConnection("not reachable"),
    );
  }, []);

  return (
    <main>
      <h1>Inkfield</h1>
      <p>
        Schemas can be managed through the API. Documents can be uploaded through the API.
        Extraction is not built yet.
      </p>
      <p role="status">API: {connection}</p>
    </main>
  );
}
