import type { Metadata, Viewport } from "next";
import { Geist } from "next/font/google";
import "./globals.css";

const sans = Geist({ subsets: ["latin"], variable: "--font-sans" });

export const metadata: Metadata = {
  title: "CasaPulse · Tramway & Busway de Casablanca en direct",
  description: "Les trams et busways de Casablanca en direct sur la carte (positions simulées).",
};

export const viewport: Viewport = { themeColor: "#e9e3d7", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr" className={sans.variable}>
      <body>{children}</body>
    </html>
  );
}
