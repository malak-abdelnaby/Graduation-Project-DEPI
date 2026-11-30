import type { Metadata } from "next";

import { RequireAuthPage } from "@/components/auth";
import { JobsPage } from "@/components/jobs";

export const metadata: Metadata = { title: "Target jobs" };

export default function Page() {
  return (
    <RequireAuthPage>
      <JobsPage />
    </RequireAuthPage>
  );
}
