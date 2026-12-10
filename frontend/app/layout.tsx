import type { Metadata, Viewport } from "next";
import "./globals.css";
import BrandLogo from "@/components/BrandLogo";
import Link from "next/link";

export const metadata: Metadata = {
  title: "COREVA AI",
  description: "COREVA AI — интеллектуальная платформа для программирования, создания приложений и анализа данных.",
  icons: { icon: "/brand/logo-placeholder.svg" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ru">
      <body>
        <header className="nav">
          <div className="container nav-inner">
            <BrandLogo />
            <nav className="nav-links">
              <Link className="btn" href="/login">Войти</Link>
              <Link className="btn btn-primary" href="/signup">Регистрация</Link>
            </nav>
          </div>
        </header>
        <main>{children}</main>
        <footer className="container" style={{ padding: "32px 0", color: "var(--muted)", fontSize: 14 }}>
          © {new Date().getFullYear()} COREVA AI
        </footer>
      </body>
    </html>
  );
}
