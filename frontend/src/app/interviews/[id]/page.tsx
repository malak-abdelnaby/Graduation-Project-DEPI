import type { Metadata } from "next";
import { Suspense } from "react";

import { RequireAuthPage } from "@/components/auth";
import { InterviewSession } from "@/components/interview-session";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Interview" };

// The interview id is only known at request time, so useParams needs a Suspense boundary.
export default function Page() {
  return (
    <RequireAuthPage>
      <Suspense fallback={<Spinner label="…" />}>
        <InterviewSession />
      </Suspense>
    </RequireAuthPage>
  );
}
