import { Suspense } from "react";
import { SystemStatus } from "./system-status";

export default function Home() {
  return (
    <main className="mx-auto max-w-2xl space-y-6 p-6">
      <h1 className="text-2xl font-semibold">Enterprise Data Analyst Agent</h1>
      <p>
        Ask a business question and get an answer with proof from the
        company&apos;s data and documents. This is in development: you cannot ask
        questions yet.
      </p>
      <section>
        <h2 className="font-semibold">System status</h2>
        <Suspense fallback={<p>Checking...</p>}>
          <SystemStatus />
        </Suspense>
      </section>
    </main>
  );
}
