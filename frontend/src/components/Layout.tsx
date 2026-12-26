import { useEffect, useState, type ReactNode } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";

const NAV: Record<string, { to: string; label: string }[]> = {
  citizen: [{ to: "/citizen", label: "My complaints" }, { to: "/citizen/new", label: "Report an issue" }, { to: "/profile", label: "Profile" }],
  officer: [{ to: "/officer", label: "Department queue" }, { to: "/officer/map", label: "Map view" }, { to: "/profile", label: "Profile" }],
  admin: [
    { to: "/admin", label: "Overview" }, { to: "/admin/review", label: "Review queue" }, { to: "/admin/complaints", label: "All complaints" },
    { to: "/admin/map", label: "Map & heatmap" }, { to: "/admin/departments", label: "Departments & routing" }, { to: "/admin/users", label: "Users" },
    { to: "/admin/ai", label: "AI models" }, { to: "/admin/audit", label: "Audit log" },
  ],
};

export function Logo() {
  return (
    <Link to="/" className="flex items-center gap-2">
      <img src="/favicon.svg" alt="" className="h-8 w-8" />
      <span className="font-display text-lg font-extrabold tracking-tight">CivicGeo <span className="text-brand-600">AI</span></span>
    </Link>
  );
}

function Bell() {
  const [items, setItems] = useState<{ id: number; message: string; is_read: boolean; complaint_id: number | null; created_at: string }[]>([]);
  const [open, setOpen] = useState(false);
  const { me } = useAuth();
  const nav = useNavigate();
  useEffect(() => {
    const load = () => api.get("/api/notifications").then((r) => setItems(r.data)).catch(() => undefined);
    load(); const t = setInterval(load, 30000); return () => clearInterval(t);
  }, []);
  const unread = items.filter((i) => !i.is_read).length;
  const go = async (i: (typeof items)[0]) => {
    await api.post(`/api/notifications/${i.id}/read`).catch(() => undefined);
    setItems((x) => x.map((y) => (y.id === i.id ? { ...y, is_read: true } : y))); setOpen(false);
    if (i.complaint_id) nav(me?.role === "admin" ? `/admin/complaints/${i.complaint_id}` : me?.role === "officer" ? `/officer/complaints/${i.complaint_id}` : `/citizen/complaints/${i.complaint_id}`);
  };
  return (
    <div className="relative">
      <button aria-label={`Notifications (${unread} unread)`} onClick={() => setOpen(!open)} className="relative rounded-xl p-2 hover:bg-slate-100">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9" /><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" /></svg>
        {unread > 0 && <span className="absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">{unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-[1000] mt-2 w-80 max-h-96 overflow-auto card p-2">
          {items.length === 0 && <p className="p-3 muted">No notifications yet.</p>}
          {items.map((i) => (
            <button key={i.id} onClick={() => go(i)} className={`block w-full rounded-lg p-3 text-left text-sm hover:bg-slate-50 ${i.is_read ? "text-ink-500" : "font-medium"}`}>
              {i.message}<span className="mt-1 block text-xs text-ink-500">{new Date(i.created_at).toLocaleString("en-IN")}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Layout({ children }: { children: ReactNode }) {
  const { me, logout } = useAuth();
  const [menu, setMenu] = useState(false);
  const nav = useNavigate();
  const items = NAV[me?.role || "citizen"];
  const links = (
    <nav className="flex flex-col gap-1">
      {items.map((i) => (
        <NavLink key={i.to} to={i.to} end onClick={() => setMenu(false)}
          className={({ isActive }) => `rounded-xl px-3 py-2 text-sm font-medium ${isActive ? "bg-brand-700 text-white" : "text-ink-700 hover:bg-brand-50"}`}>
          {i.label}
        </NavLink>
      ))}
    </nav>
  );
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[250px_1fr]">
      <aside className="hidden lg:flex flex-col gap-6 border-r border-slate-200 bg-white p-5 sticky top-0 h-screen">
        <Logo />
        {me?.department && <div className="rounded-xl bg-brand-50 p-3 text-xs text-brand-900"><b>Department</b><br />{me.department.name}</div>}
        {links}
        <div className="mt-auto text-xs text-ink-500">Signed in as<br /><b className="text-ink-900">{me?.full_name}</b> · {me?.role}</div>
      </aside>
      <div className="min-w-0">
        <header className="sticky top-0 z-[900] flex items-center justify-between gap-3 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur sm:px-6">
          <button className="lg:hidden rounded-xl p-2 hover:bg-slate-100" aria-label="Open menu" onClick={() => setMenu(!menu)}>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M4 6h16M4 12h16M4 18h16" /></svg>
          </button>
          <div className="lg:hidden"><Logo /></div>
          <div className="ml-auto flex items-center gap-2">
            <Bell />
            <button className="btn-ghost" onClick={() => { logout(); nav("/"); }}>Sign out</button>
          </div>
        </header>
        {menu && <div className="lg:hidden border-b border-slate-200 bg-white p-4">{links}</div>}
        <main className="mx-auto max-w-7xl p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}
