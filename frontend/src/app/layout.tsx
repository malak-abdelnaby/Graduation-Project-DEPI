import type { Metadata, Viewport } from "next";

import { AppShell } from "@/components/app-shell";
import { Providers } from "@/components/providers";
import { PREPAINT_SCRIPT } from "@/i18n/config";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Intervo", template: "%s · Intervo" },
  description: "AI interview practice and career development, in English and Arabic.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#f6f7f2" },
    { media: "(prefers-color-scheme: dark)", color: "#1f2b24" },
  ],
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    // lang/dir/theme are set before first paint by the inline script (stored preference),
    // so React must not warn when they differ from the server HTML.
    <html lang="en" dir="ltr" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: PREPAINT_SCRIPT }} />
      </head>
      <body>
        <Providers>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
