import type { Metadata } from "next";

import { RequireAuthPage } from "@/components/auth";
import { InterviewHistoryPage } from "@/components/interview-history";

export const metadata: Metadata = { title: "Interviews" };

export default function Page() {
  return (
    <RequireAuthPage>
      <InterviewHistoryPage />
    </RequireAuthPage>
  );
}
