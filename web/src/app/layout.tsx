import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PactScope — Commercial Contract Analysis",
  description:
    "Evidence-backed legal risk reports for commercial contracts. Local development build.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="font-sans antialiased">{children}</body>
    </html>
  );
}
