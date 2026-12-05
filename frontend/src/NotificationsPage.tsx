import { apiFetch, appHref } from "./api";
import { useCallback, useEffect, useState } from "react";
import AppShell, { type Language } from "./AppShell";

type NotificationItem = {
  id: string;
  notification_type: string;
  title: string;
  body: string;
  resource_type: string | null;
  resource_reference: string | null;
  read: boolean;
  created_at: string | null;
};
type Inbox = { items: NotificationItem[]; unread_count: number };
type Preferences = { in_app_enabled: boolean; email_enabled: boolean; sms_enabled: boolean };

const copy = {
  am: {
    title: "ማሳወቂያዎች", subtitle: "የመለያዎን እና የጉዞዎን ማሳወቂያዎች ይመልከቱ።",
    unread: "ያልተነበቡ", read: "አንብብ", readAll: "ሁሉንም አንብብ",
    preferences: "የማሳወቂያ ምርጫዎች", inApp: "በመተግበሪያ ውስጥ",
    email: "ኢሜይል", sms: "SMS", save: "ምርጫዎችን አስቀምጥ",
    unavailable: "አልተከፈተም", empty: "ምንም ማሳወቂያ የለም።",
    signIn: "ማሳወቂያዎችን ለማየት ይግቡ።", loading: "በመጫን ላይ…",
    error: "ማሳወቂያዎችን ማግኘት አልተቻለም።",
  },
  en: {
    title: "Notifications", subtitle: "Review account and journey notifications.",
    unread: "Unread", read: "Mark read", readAll: "Mark all read",
    preferences: "Notification preferences", inApp: "In-app",
    email: "Email", sms: "SMS", save: "Save preferences",
    unavailable: "Unavailable", empty: "There are no notifications.",
    signIn: "Sign in to view your notifications.", loading: "Loading…",
    error: "Could not load notifications.",
  },
};

function passengerCsrf(): string {
  const prefix = "mnm_passenger_csrf=";
  const item = document.cookie.split("; ").find((part) => part.startsWith(prefix));
  return item ? decodeURIComponent(item.slice(prefix.length)) : "";
}

export default function NotificationsPage() {
  const [language, setLanguage] = useState<Language>("am");
  const [authenticated, setAuthenticated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [inbox, setInbox] = useState<Inbox>({ items: [], unread_count: 0 });
  const [preferences, setPreferences] = useState<Preferences>({ in_app_enabled: true, email_enabled: false, sms_enabled: false });
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const t = copy[language];

  const refresh = useCallback(async () => {
    const session = await apiFetch("/api/v1/passenger/auth/sessions/current", { credentials: "include" });
    if (!session.ok) {
      setAuthenticated(false);
      setInbox({ items: [], unread_count: 0 });
      return;
    }
    setAuthenticated(true);
    const [inboxResponse, preferencesResponse] = await Promise.all([
      apiFetch("/api/v1/passenger/notifications", { credentials: "include" }),
      apiFetch("/api/v1/passenger/notifications/preferences", { credentials: "include" }),
    ]);
    if (!inboxResponse.ok || !preferencesResponse.ok) throw new Error("inbox");
    setInbox(await inboxResponse.json() as Inbox);
    setPreferences(await preferencesResponse.json() as Preferences);
  }, []);

  useEffect(() => {
    let active = true;
    refresh().catch(() => { if (active) setError(t.error); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [refresh]);

  async function mutate(path: string, method: "POST" | "PATCH", body?: object) {
    setWorking(true);
    setError("");
    try {
      const response = await apiFetch(path, {
        method,
        credentials: "include",
        headers: {
          ...(body ? { "Content-Type": "application/json" } : {}),
          "X-CSRF-Token": passengerCsrf(),
        },
        ...(body ? { body: JSON.stringify(body) } : {}),
      });
      if (!response.ok) throw new Error("mutation");
      await refresh();
    } catch {
      setError(t.error);
    } finally {
      setWorking(false);
    }
  }

  return (
    <AppShell language={language} onLanguageChange={setLanguage} authenticated={authenticated} active="notifications">
      <section className="page-section notifications-section" aria-labelledby="notifications-title">
        <p className="eyebrow">PASSENGER INBOX</p>
        <h1 id="notifications-title">{t.title}</h1>
        <p className="subtitle">{t.subtitle}</p>
        {error && <p className="error" role="alert">{error}</p>}
        {loading ? <p role="status">{t.loading}</p> : !authenticated ? (
          <div className="account-card"><p>{t.signIn}</p><a className="search-button link-button" href={appHref("/account")}>Sign in</a></div>
        ) : (
          <>
            <section className="account-card" aria-label={t.preferences}>
              <h2>{t.preferences}</h2>
              <label className="preference-row">
                <span>{t.inApp}</span>
                <input type="checkbox" checked={preferences.in_app_enabled} onChange={(event) => setPreferences((current) => ({ ...current, in_app_enabled: event.target.checked }))} />
              </label>
              <label className="preference-row disabled-preference">
                <span>{t.email} · {t.unavailable}</span>
                <input type="checkbox" checked={false} disabled aria-label={t.email} />
              </label>
              <label className="preference-row disabled-preference">
                <span>{t.sms} · {t.unavailable}</span>
                <input type="checkbox" checked={false} disabled aria-label={t.sms} />
              </label>
              <button className="secondary-button" type="button" disabled={working} onClick={() => void mutate("/api/v1/passenger/notifications/preferences", "PATCH", { in_app_enabled: preferences.in_app_enabled, email_enabled: false, sms_enabled: false })}>{t.save}</button>
            </section>
            <section className="account-card" aria-label={t.title}>
              <div className="inbox-heading">
                <h2>{t.unread}: {inbox.unread_count}</h2>
                <button className="secondary-button" type="button" disabled={working || inbox.unread_count === 0} onClick={() => void mutate("/api/v1/passenger/notifications/read-all", "POST")}>{t.readAll}</button>
              </div>
              {inbox.items.length === 0 ? <p>{t.empty}</p> : <ul className="notification-list">
                {inbox.items.map((item) => (
                  <li key={item.id} className={item.read ? "notification-item read" : "notification-item"}>
                    <div>
                      <h3>{item.title}</h3>
                      <p>{item.body}</p>
                      {item.created_at && <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString(language === "am" ? "am-ET" : "en-ET")}</time>}
                      {item.resource_reference && <small>{item.resource_type}: {item.resource_reference}</small>}
                    </div>
                    {!item.read && <button className="secondary-button" type="button" disabled={working} onClick={() => void mutate("/api/v1/passenger/notifications/" + item.id + "/read", "POST")}>{t.read}</button>}
                  </li>
                ))}
              </ul>}
            </section>
          </>
        )}
      </section>
    </AppShell>
  );
}
