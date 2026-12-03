import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "ITSM Master",
  description: "Phase 1 lab app shell. Tenant isolation is mandatory.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
