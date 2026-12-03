import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "ITSM Master",
  description: "Lab app. Tenant isolation is mandatory. Service desk uses the existing API.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
