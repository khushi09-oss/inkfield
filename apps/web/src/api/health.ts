export type Health = { status: "ok" };

function isHealth(body: unknown): body is Health {
  return typeof body === "object" && body !== null && "status" in body && body.status === "ok";
}

export async function fetchHealth(): Promise<Health> {
  const response = await fetch("/api/health");
  if (!response.ok) throw new Error(`health check failed with HTTP ${response.status}`);
  const body: unknown = await response.json();
  if (!isHealth(body)) throw new Error("health check returned an unexpected body");
  return body;
}
