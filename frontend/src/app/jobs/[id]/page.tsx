import type { Metadata } from "next";
import { Suspense } from "react";

import { RequireAuthPage } from "@/components/auth";
import { JobDetailView } from "@/components/jobs";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Job" };

// The job id is only known at request time. With Cache Components enabled, reading it
// (useParams) needs a Suspense boundary so the rest of the page can be prerendered.
export default function Page() {
  return (
    <RequireAuthPage>
      <Suspense fallback={<Spinner label="Loading the job" />}>
        <JobDetailView />
      </Suspense>
    </RequireAuthPage>
  );
}
