import type { Metadata } from "next";

import { RequireAuthPage } from "@/components/auth";
import { Applications } from "@/components/applications";

export const metadata: Metadata = { title: "Applications" };

export default function Page() {
  return (
    <RequireAuthPage>
      <Applications />
    </RequireAuthPage>
  );
}
