import type { Metadata } from "next";

import { RequireAuthPage } from "@/components/auth";
import { ProgressPage } from "@/components/progress";

export const metadata: Metadata = { title: "Progress" };

export default function Page() {
  return (
    <RequireAuthPage>
      <ProgressPage />
    </RequireAuthPage>
  );
}
