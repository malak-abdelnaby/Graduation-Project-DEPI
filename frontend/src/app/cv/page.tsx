import type { Metadata } from "next";

import { RequireAuthPage } from "@/components/auth";
import { CvManager } from "@/components/cv-manager";

export const metadata: Metadata = { title: "Career profile" };

export default function CvPage() {
  return (
    <RequireAuthPage>
      <CvManager />
    </RequireAuthPage>
  );
}
