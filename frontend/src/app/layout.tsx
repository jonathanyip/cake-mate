import type { Metadata } from "next";
import "./globals.css";
import { AppShell } from "@/components/app-shell";
import { WeddingProvider } from "@/components/wedding-provider";

export const metadata: Metadata = {
  title: "CakeMate Dashboard",
  description: "Modern wedding planning dashboard for CakeMate",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <WeddingProvider>
          <AppShell>{children}</AppShell>
        </WeddingProvider>
      </body>
    </html>
  );
}
