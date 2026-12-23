import { apiFetch } from "./api";
import { useEffect, useState, type FormEvent } from "react";
import AppShell, { type Language } from "./AppShell";
import { MyBookings } from "./MyBookings";

type PassengerSession = {
  id: string;
  display_name: string;
  login_identifier: string;
  contact_verified: boolean;
  expires_at: string;
};

const copy = {
  am: {
    title: "የተሳፋሪ መለያ", subtitle: "የመለያዎን መዳረሻ እና ክፍለ ጊዜ ያስተዳድሩ።",
    login: "ግባ", register: "አዲስ መለያ ፍጠር", name: "ሙሉ ስም",
    identifier: "ኢሜይል ወይም ዓለም አቀፍ ስልክ", password: "የይለፍ ቃል",
    submitLogin: "ግባ", submitRegister: "መለያ ፍጠር", loggedIn: "መለያዎ ተገናኝቷል",
    contact: "የእውቂያ ማረጋገጫ", verified: "ተረጋግጧል", unverified: "አልተረጋገጠም",
    expires: "ክፍለ ጊዜ ማብቂያ", logout: "ውጣ", profile: "የመለያ ስም አዘምን",
    save: "አስቀምጥ", loading: "በመጫን ላይ…",
    error: "ጥያቄው አልተሳካም። መረጃዎን ያረጋግጡና እንደገና ይሞክሩ።",
    security: "የውጭ ማሳወቂያ ቻናሎች አልተከፈቱም። የእውቂያ ማረጋገጫ በተለየ የማስፈጸሚያ ደረጃ ይገመገማል።",
    myBookings: "የእኔ ማስያዣዎች",
  },
  en: {
    title: "Passenger account", subtitle: "Manage your account access and active session.",
    login: "Sign in", register: "Create account", name: "Full name",
    identifier: "Email or international phone", password: "Password",
    submitLogin: "Sign in", submitRegister: "Create account", loggedIn: "You are signed in",
    contact: "Contact verification", verified: "Verified", unverified: "Not verified",
    expires: "Session expires", logout: "Sign out", profile: "Update display name",
    save: "Save", loading: "Loading…",
    error: "The request failed. Check your details and try again.",
    security: "External notification channels are disabled. Contact verification remains a separate gated capability.",
    myBookings: "My bookings",
    myBookings: "My bookings",
  },
};

function passengerCsrf(): string {
  const prefix = "mnm_passenger_csrf=";
  const item = document.cookie.split("; ").find((part) => part.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}

export default function AccountPage() {
  const [language, setLanguage] = useState<Language>("am");
  const [passenger, setPassenger] = useState<PassengerSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [loginIdentifier, setLoginIdentifier] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [profileName, setProfileName] = useState("");
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [showBookings, setShowBookings] = useState(false);
  const t = copy[language];

  async function loadSession(signal?: AbortSignal) {
    const response = await apiFetch("/api/v1/passenger/auth/sessions/current", { credentials: "include", signal });
    if (response.ok) {
      const session = await response.json() as PassengerSession;
      setPassenger(session);
      setProfileName(session.display_name);
    } else {
      setPassenger(null);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    loadSession(controller.signal).catch(() => {
      if (!controller.signal.aborted) setError(t.error);
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false);
    });
    return () => controller.abort();
  }, []);

  async function submitCredentials(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setWorking(true);
    setError("");
    try {
      const registering = mode === "register";
      const response = await apiFetch(
        registering ? "/api/v1/passenger/auth/register" : "/api/v1/passenger/auth/sessions",
        {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(registering
            ? { login_identifier: loginIdentifier, display_name: displayName, password }
            : { login_identifier: loginIdentifier, password }),
        },
      );
      if (!response.ok) throw new Error("auth");
      await loadSession();
      setPassword("");
    } catch {
      setError(t.error);
    } finally {
      setWorking(false);
    }
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setWorking(true);
    setError("");
    try {
      const response = await apiFetch("/api/v1/passenger/auth/profile", {
        method: "PATCH",
        credentials: "include",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": passengerCsrf() },
        body: JSON.stringify({ display_name: profileName }),
      });
      if (!response.ok) throw new Error("profile");
      await loadSession();
    } catch {
      setError(t.error);
    } finally {
      setWorking(false);
    }
  }

  async function signOut() {
    setWorking(true);
    setError("");
    try {
      const response = await apiFetch("/api/v1/passenger/auth/sessions/current", {
        method: "DELETE",
        credentials: "include",
        headers: { "X-CSRF-Token": passengerCsrf() },
      });
      if (!response.ok) throw new Error("logout");
      setPassenger(null);
    } catch {
      setError(t.error);
    } finally {
      setWorking(false);
    }
  }

  return (
    <AppShell language={language} onLanguageChange={setLanguage} authenticated={Boolean(passenger)} active="account">
      <section className="page-section account-section" aria-labelledby="account-title">
        <p className="eyebrow">PASSENGER IDENTITY</p>
        <h1 id="account-title">{t.title}</h1>
        <p className="subtitle">{t.subtitle}</p>
        {error && <p className="error" role="alert">{error}</p>}
        {loading ? <p role="status">{t.loading}</p> : passenger ? (
          <div className="account-card">
            <h2>{t.loggedIn}</h2>
            <p><strong>{passenger.display_name}</strong></p>
            <p>{passenger.login_identifier}</p>
            <p>{t.contact}: {passenger.contact_verified ? t.verified : t.unverified}</p>
            <p>{t.expires}: {new Date(passenger.expires_at).toLocaleString(language === "am" ? "am-ET" : "en-ET")}</p>
            <form className="account-form" onSubmit={saveProfile}>
              <label><span>{t.profile}</span><input value={profileName} onChange={(event) => setProfileName(event.target.value)} minLength={2} maxLength={120} required /></label>
              <button className="search-button" type="submit" disabled={working}>{t.save}</button>
            </form>
            <div className="account-mode">
              <button className="secondary-button" type="button" onClick={() => setShowBookings((value) => !value)}>{t.myBookings}</button>
              <button className="secondary-button" type="button" disabled={working} onClick={signOut}>{t.logout}</button>
            </div>
          </div>
        ) : (
          <div className="account-card">
            <div className="account-mode">
              <button type="button" className={mode === "login" ? "secondary-button selected" : "secondary-button"} onClick={() => setMode("login")}>{t.login}</button>
              <button type="button" className={mode === "register" ? "secondary-button selected" : "secondary-button"} onClick={() => setMode("register")}>{t.register}</button>
            </div>
            <form className="account-form" onSubmit={submitCredentials}>
              {mode === "register" && <label><span>{t.name}</span><input value={displayName} onChange={(event) => setDisplayName(event.target.value)} minLength={2} maxLength={120} required /></label>}
              <label><span>{t.identifier}</span><input type="text" autoComplete="username" value={loginIdentifier} onChange={(event) => setLoginIdentifier(event.target.value)} minLength={5} maxLength={254} required /></label>
              <label><span>{t.password}</span><input type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} value={password} onChange={(event) => setPassword(event.target.value)} minLength={6} maxLength={128} required /></label>
              <button className="search-button" type="submit" disabled={working}>{working ? t.loading : mode === "register" ? t.submitRegister : t.submitLogin}</button>
            </form>
          </div>
        )}
        {passenger && showBookings && <MyBookings language={language} onClose={() => setShowBookings(false)} />}
        <p className="notice">{t.security}</p>
      </section>
    </AppShell>
  );
}
