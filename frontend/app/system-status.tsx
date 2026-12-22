import { connection } from "next/server";

type Health = {
  status: "ok" | "degraded";
  databases: Record<string, "up" | "down">;
};

async function getHealth(): Promise<Health | null> {
  try {
    const response = await fetch(`${process.env.BACKEND_URL}/health`, {
      signal: AbortSignal.timeout(5000),
    });
    // 503 is an expected answer: it says which database is down.
    if (!response.ok && response.status !== 503) return null;
    return await response.json();
  } catch {
    return null;
  }
}

export async function SystemStatus() {
  await connection(); // Check on every visit, not once at build time.
  const health = await getHealth();

  if (!health) return <p>The backend is not reachable.</p>;

  return (
    <ul>
      <li>Backend: up</li>
      {Object.entries(health.databases).map(([name, status]) => (
        <li key={name}>
          <span className="capitalize">{name}</span>: {status}
        </li>
      ))}
    </ul>
  );
}
