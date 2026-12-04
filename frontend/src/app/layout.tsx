import type { Metadata } from "next";
import "./globals.css";
import { Providers } from "@/lib/auth";

export const metadata: Metadata = {
  title: "YouTube Insight AI — Multilingual Video & Sentiment Intelligence",
  description:
    "Cloud-hosted multilingual YouTube video intelligence, creator vs. audience sentiment, and RAG analytics powered exclusively by GroqCloud.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <head>
        <meta name="color-scheme" content="light dark" />
      </head>
      <body className="min-h-screen antialiased">
        <a href="#content" className="skip-link visually-hidden">
          Skip to main content
        </a>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
