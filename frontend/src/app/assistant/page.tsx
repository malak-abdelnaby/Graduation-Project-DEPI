import type { Metadata } from "next";

import { RequireAuthPage } from "@/components/auth";
import { AssistantView } from "@/components/assistant";

export const metadata: Metadata = { title: "Career companion" };

export default function Page() {
  return (
    <RequireAuthPage>
      <AssistantView />
    </RequireAuthPage>
  );
}
