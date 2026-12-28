import type { Metadata } from "next";
import { Nunito } from "next/font/google";
import "./globals.css";
import { AuthProvider } from "@/lib/auth/AuthContext";
import { MoneyFlowPreloader } from "@/components/shared/Preloader";

const nunito = Nunito({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-nunito",
  display: "swap",
});

export const metadata: Metadata = {
  title: "MoneyFlow — Smart Treasury & Liquidity Platform",
  description: "MoneyFlow smart banking treasury intelligence & liquidity management (Synthetic Data Environment)",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={nunito.variable}>
      <body className="font-sans antialiased bg-[#F8F9FA] text-[#2E334D]">
        <MoneyFlowPreloader />
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
