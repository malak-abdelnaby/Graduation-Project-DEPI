import type { Metadata } from "next";
import { Suspense } from "react";

import { RequireAuthPage } from "@/components/auth";
import { Opportunities } from "@/components/opportunities";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Recommended jobs" };

// Reads ?query parameters (useSearchParams), so it needs a Suspense boundary.
export default function Page() {
  return (
    <RequireAuthPage>
      <Suspense fallback={<Spinner label="…" />}>
        <Opportunities />
      </Suspense>
    </RequireAuthPage>
  );
}
