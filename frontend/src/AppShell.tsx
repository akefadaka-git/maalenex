import { apiFetch, appHref } from "./api";
import { useEffect, useState, type ReactNode } from "react";

export type Language = "am" | "en";
type ActiveSection = "journey" | "map" | "account" | "notifications";
type AppShellProps = {
  children: ReactNode;
  language?: Language;
  onLanguageChange?: (language: Language) => void;
  status?: string;
  authenticated?: boolean;
  active?: ActiveSection;
  footerText?: string;
};

const labels = {
  am: {
    skip: "ወደ ዋና ይዘት ዝለል", journey: "ጉዞ", map: "ካርታ",
    account: "መለያ", signIn: "ግባ", notifications: "ማሳወቂያዎች",
    nav: "ዋና አሰሳ", language: "Switch language to English",
    brand: "MAALE NEX", footer: "የልማት አካባቢ · ሰው ሠራሽ መረጃ",
  },
  en: {
    skip: "Skip to main content", journey: "Journey", map: "Map",
    account: "Account", signIn: "Sign in", notifications: "Notifications",
    nav: "Primary navigation", language: "ቋንቋውን ወደ አማርኛ ቀይር",
    brand: "MAALE NEX", footer: "Development environment · Synthetic data",
  },
};

export default function AppShell({
  children, language: controlledLanguage, onLanguageChange,
  status, authenticated, active, footerText,
}: AppShellProps) {
  const [localLanguage, setLocalLanguage] = useState<Language>("am");
  const [sessionAuthenticated, setSessionAuthenticated] = useState(false);
  const language = controlledLanguage ?? localLanguage;
  const t = labels[language];
  const isAuthenticated = authenticated ?? sessionAuthenticated;

  useEffect(() => { document.documentElement.lang = language; }, [language]);

  useEffect(() => {
    if (authenticated !== undefined) {
      setSessionAuthenticated(authenticated);
      return;
    }
    const controller = new AbortController();
    apiFetch("/api/v1/passenger/auth/sessions/current", {
      credentials: "include", signal: controller.signal,
    }).then((response) => {
      if (!controller.signal.aborted) setSessionAuthenticated(response.ok);
    }).catch(() => {
      if (!controller.signal.aborted) setSessionAuthenticated(false);
    });
    return () => controller.abort();
  }, [authenticated]);

  function changeLanguage() {
    const next: Language = language === "am" ? "en" : "am";
    if (onLanguageChange) onLanguageChange(next);
    else setLocalLanguage(next);
  }

  const linkClass = (section: ActiveSection) =>
    active === section ? "primary-nav-link active" : "primary-nav-link";

  return (
    <div className="page" lang={language}>
      <a className="skip-link" href="#main-content">{t.skip}</a>
      <header className="topbar">
        <a className="brand" href={appHref("/")} aria-label="MaaleNex home">
          <span className="brand-mark" aria-hidden="true">M</span>
          <span>{t.brand}</span>
        </a>
        <nav className="primary-nav" aria-label={t.nav}>
          <a className={linkClass("journey")} href={appHref("/")} aria-current={active === "journey" ? "page" : undefined}>{t.journey}</a>
          <a className={linkClass("map")} href={appHref("/map")} aria-current={active === "map" ? "page" : undefined}>{t.map}</a>
          <a className={linkClass("account")} href={appHref("/account")} aria-current={active === "account" ? "page" : undefined}>{isAuthenticated ? t.account : t.signIn}</a>
          {isAuthenticated && <a className={linkClass("notifications")} href={appHref("/notifications")} aria-current={active === "notifications" ? "page" : undefined}>{t.notifications}</a>}
        </nav>
        <div className="top-actions">
          <span className="environment">{status ?? t.footer}</span>
          <button className="language" type="button" aria-label={t.language} onClick={changeLanguage}>
            {language === "am" ? "EN" : "አማ"}
          </button>
        </div>
      </header>
      <main id="main-content" className="app-content">{children}</main>
      <footer className="app-footer">
        <span>{footerText ?? t.footer}</span>
        <span>© MaaleNex · 2026</span>
      </footer>
    </div>
  );
}
