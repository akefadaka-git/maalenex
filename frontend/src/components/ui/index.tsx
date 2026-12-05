import { useEffect, useRef, type ButtonHTMLAttributes, type HTMLAttributes, type ReactNode } from "react";
import "./components.css";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: "sm" | "md" | "lg";
};

export function Button({ variant = "primary", size = "md", className = "", ...props }: ButtonProps) {
  return <button className={["mn-button", `mn-button--${variant}`, `mn-button--${size}`, className].filter(Boolean).join(" ")} {...props} />;
}

export function Card({ className = "", ...props }: HTMLAttributes<HTMLElement>) {
  return <section className={["mn-card", className].filter(Boolean).join(" ")} {...props} />;
}

export function Badge({ tone = "neutral", children }: { tone?: "neutral" | "success" | "warning" | "danger" | "info"; children: ReactNode }) {
  return <span className={`mn-badge mn-badge--${tone}`}>{children}</span>;
}

export function PageHeader({ eyebrow, title, description, actions }: {
  eyebrow?: ReactNode; title: ReactNode; description?: ReactNode; actions?: ReactNode;
}) {
  return (
    <header className="mn-page-header">
      <div className="mn-page-header__copy">
        {eyebrow && <p className="mn-eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        {description && <p className="mn-page-header__description">{description}</p>}
      </div>
      {actions && <div className="mn-page-header__actions">{actions}</div>}
    </header>
  );
}

export type NavigationItem = { href: string; label: ReactNode; active?: boolean; disabled?: boolean };
export function Sidebar({ items, label = "Section navigation" }: { items: NavigationItem[]; label?: string }) {
  return (
    <aside className="mn-sidebar">
      <nav aria-label={label}>
        <ul>
          {items.map((item) => (
            <li key={item.href}>
              {item.disabled
                ? <span className="mn-sidebar__link mn-sidebar__link--disabled" aria-disabled="true">{item.label}</span>
                : <a className={item.active ? "mn-sidebar__link is-active" : "mn-sidebar__link"} href={item.href} aria-current={item.active ? "page" : undefined}>{item.label}</a>}
            </li>
          ))}
        </ul>
      </nav>
    </aside>
  );
}

export function EmptyState({ title, description, action }: { title: ReactNode; description?: ReactNode; action?: ReactNode }) {
  return (
    <section className="mn-empty-state" aria-live="polite">
      <div className="mn-empty-state__mark" aria-hidden="true">—</div>
      <h2>{title}</h2>
      {description && <p>{description}</p>}
      {action && <div className="mn-empty-state__action">{action}</div>}
    </section>
  );
}

type OverlayProps = {
  open: boolean;
  title: string;
  description?: string;
  onClose: () => void;
  children: ReactNode;
  kind?: "modal" | "drawer";
};

function Overlay({ open, title, description, onClose, children, kind = "modal" }: OverlayProps) {
  const closeRef = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    closeRef.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;
  const descriptionId = description ? "mn-overlay-description" : undefined;
  return (
    <div className="mn-overlay" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      <section
        className={`mn-overlay__panel mn-overlay__panel--${kind}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="mn-overlay-title"
        aria-describedby={descriptionId}
      >
        <header className="mn-overlay__header">
          <div>
            <h2 id="mn-overlay-title">{title}</h2>
            {description && <p id={descriptionId}>{description}</p>}
          </div>
          <button ref={closeRef} className="mn-overlay__close" type="button" onClick={onClose} aria-label="Close dialog">×</button>
        </header>
        <div className="mn-overlay__content">{children}</div>
      </section>
    </div>
  );
}

export function Dialog(props: OverlayProps) {
  return <Overlay {...props} kind="modal" />;
}
export function Modal(props: OverlayProps) {
  return <Overlay {...props} kind="modal" />;
}
export function Drawer(props: OverlayProps) {
  return <Overlay {...props} kind="drawer" />;
}

export function PreviewPage({ title, description, children, status = "Preview" }: {
  title: ReactNode; description?: ReactNode; children?: ReactNode; status?: ReactNode;
}) {
  return (
    <main className="mn-preview-page">
      <div className="mn-preview-page__status"><Badge tone="info">{status}</Badge></div>
      <PageHeader title={title} description={description} />
      <div className="mn-preview-page__content">{children}</div>
    </main>
  );
}

export function AppHeader({ brand, navigation, actions }: {
  brand: ReactNode; navigation?: ReactNode; actions?: ReactNode;
}) {
  return (
    <header className="mn-app-header">
      <a className="mn-app-header__brand" href="/">{brand}</a>
      {navigation && <nav aria-label="Primary navigation">{navigation}</nav>}
      {actions && <div className="mn-app-header__actions">{actions}</div>}
    </header>
  );
}

export function AppFooter({ children }: { children: ReactNode }) {
  return <footer className="mn-app-footer">{children}</footer>;
}
