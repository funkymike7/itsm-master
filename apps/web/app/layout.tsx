import type { Metadata } from "next";

import "./globals.css";

export const metadata: Metadata = {
  title: "ITSM Master",
  description: "Lab product UI. Tenant isolation is mandatory. This is not Grafana.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
