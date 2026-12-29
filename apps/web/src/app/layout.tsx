import type { Metadata } from "next";
import { Inter_Tight, JetBrains_Mono } from "next/font/google";
import type { ReactNode } from "react";
import { SecretsProvider } from "@/context/secrets";
import { ThemeProvider } from "@/context/theme";
import "./globals.css";

const interTight = Inter_Tight({
  subsets: ["latin"],
  weight: ["300", "400", "500", "600", "700", "800"],
  variable: "--font-inter-tight",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "PathFinder 2.0 — Verifiable Research-to-Code Engine",
  description:
    "An AI research and coding workbench that reads real files and papers first, audits every claim, maps learning & Paper↔Repo gaps, and runs a native Rust PyO3 core.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" data-theme="light" suppressHydrationWarning className={`${interTight.variable} ${jetbrainsMono.variable}`}>
      <body className="antialiased selection:bg-[#0d0d10] selection:text-white">
        <ThemeProvider>
          <SecretsProvider>{children}</SecretsProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
