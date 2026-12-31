import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/lib/auth/AuthContext";
import { MoneyFlowPreloader } from "@/components/shared/Preloader";

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "MoneyFlow — Institutional Treasury Intelligence",
  description:
    "MoneyFlow Banking Treasury Intelligence & Liquidity Management Platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="font-sans antialiased bg-[#F7F8FA] text-[#101828]">
        <MoneyFlowPreloader />
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
