import type { Metadata } from "next";

// The page itself is a Client Component, which can't export metadata, so the title lives here.
export const metadata: Metadata = { title: "Dashboard" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
