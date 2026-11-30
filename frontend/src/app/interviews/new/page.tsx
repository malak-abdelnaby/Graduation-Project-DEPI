import type { Metadata } from "next";
import { Suspense } from "react";

import { RequireAuthPage } from "@/components/auth";
import { InterviewSetup } from "@/components/interview-setup";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "New interview" };

// useSearchParams (?job=...) is request-time data, so it needs a Suspense boundary.
export default function Page() {
  return (
    <RequireAuthPage>
      <Suspense fallback={<Spinner label="Loading" />}>
        <InterviewSetup />
      </Suspense>
    </RequireAuthPage>
  );
}
