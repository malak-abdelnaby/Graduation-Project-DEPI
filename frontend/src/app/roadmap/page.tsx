import type { Metadata } from "next";
import { Suspense } from "react";

import { RequireAuthPage } from "@/components/auth";
import { RoadmapView } from "@/components/roadmap";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Career roadmap" };

// Reads ?query parameters (useSearchParams), so it needs a Suspense boundary.
export default function Page() {
  return (
    <RequireAuthPage>
      <Suspense fallback={<Spinner label="…" />}>
        <RoadmapView />
      </Suspense>
    </RequireAuthPage>
  );
}
