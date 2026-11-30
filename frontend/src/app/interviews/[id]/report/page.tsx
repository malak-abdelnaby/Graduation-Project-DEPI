import type { Metadata } from "next";
import { Suspense } from "react";

import { RequireAuthPage } from "@/components/auth";
import { InterviewReport } from "@/components/report";
import { Spinner } from "@/components/ui";

export const metadata: Metadata = { title: "Interview report" };

export default function Page() {
  return (
    <RequireAuthPage>
      <Suspense fallback={<Spinner label="…" />}>
        <InterviewReport />
      </Suspense>
    </RequireAuthPage>
  );
}
