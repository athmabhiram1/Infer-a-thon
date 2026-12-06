import type { Metadata, Viewport } from "next";
import { Gelasio, Lato, Red_Hat_Mono } from "next/font/google";
import type { ReactNode } from "react";
import { HealthProvider } from "@/components/shell/HealthProvider";
import { RouteTransition } from "@/components/shell/RouteTransition";
import { SiteFooter } from "@/components/shell/SiteFooter";
import { SiteHeader } from "@/components/shell/SiteHeader";
import { ToastProvider } from "@/components/ui/Toast";
import "./globals.css";

const gelasio = Gelasio({
  subsets: ["latin"],
  weight: ["600", "700"],
  style: ["normal", "italic"],
  variable: "--font-gelasio",
  display: "swap",
});
const lato = Lato({ subsets: ["latin"], weight: ["400", "700"], variable: "--font-lato", display: "swap" });
const redHatMono = Red_Hat_Mono({ subsets: ["latin"], weight: ["400", "500"], variable: "--font-red-hat-mono", display: "swap" });

export const metadata: Metadata = {
  title: { default: "BatonGate: a pull-request gate that shows its work", template: "%s | BatonGate" },
  description:
    "BatonGate asks Superlinked SIE models for signals and lets deterministic code decide. If a signal is missing, it fails closed.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

/** Runs before first paint: applies the stored theme. Default is light, the OS setting is ignored. */
const THEME_BOOTSTRAP = `try{if(localStorage.getItem("batongate-theme")==="night")document.documentElement.setAttribute("data-theme","night")}catch(e){}`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${gelasio.variable} ${lato.variable} ${redHatMono.variable}`} suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOTSTRAP }} />
      </head>
      <body className="flex min-h-screen flex-col">
        <a href="#main" className="skip-link">
          Skip to content
        </a>
        <ToastProvider>
          <HealthProvider>
            <SiteHeader />
            <main id="main" tabIndex={-1} className="flex-1 outline-none">
              <RouteTransition>{children}</RouteTransition>
            </main>
            <SiteFooter />
          </HealthProvider>
        </ToastProvider>
      </body>
    </html>
  );
}
