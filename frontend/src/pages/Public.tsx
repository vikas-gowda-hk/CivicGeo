import { useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { api, errMsg } from "../api";
import { homeFor, useAuth } from "../auth";
import { Logo } from "../components/Layout";
import { Alert } from "../components/ui";

const FEATURES = [
  ["Photo-based AI detection", "A trained vision model looks at the actual pixels and identifies the issue: potholes, garbage, leaks, fallen poles and more. Unrelated photos are rejected."],
  ["Understands your words", "The text model reads English and Kannada and separates the cause from its effects, so “pothole causing traffic” stays a pothole."],
  ["Routed by location", "PostGIS jurisdiction checks route each report to the department responsible for that spot. When responsibility is unclear, a person reviews it instead of the system guessing."],
  ["Track to resolution", "Follow every status change, see before-and-after photos and rate the fix."],
];

export function Landing() {
  const { me } = useAuth();
  return (
    <div className="min-h-screen bg-gradient-to-b from-brand-950 via-brand-900 to-brand-800 text-white">
      <header className="mx-auto flex max-w-6xl items-center justify-between p-5">
        <div className="[&_span]:text-white"><Logo /></div>
        <div className="flex gap-2">
          {me ? <Link className="btn-accent" to={homeFor(me.role)}>Open dashboard</Link> : <>
            <Link className="btn text-white hover:bg-white/10" to="/login">Sign in</Link>
            <Link className="btn-accent" to="/register">Report an issue</Link></>}
        </div>
      </header>
      <section className="mx-auto grid max-w-6xl items-center gap-10 px-5 pb-16 pt-10 lg:grid-cols-2">
        <div>
          <p className="mb-3 inline-block rounded-full bg-white/10 px-3 py-1 text-xs font-semibold tracking-wide">Bengaluru · Mysuru · Karnataka</p>
          <h1 className="font-display text-4xl font-extrabold leading-tight sm:text-5xl">Snap it. Pin it. <span className="text-saffron-400">We route it.</span></h1>
          <p className="mt-5 max-w-xl text-lg text-brand-100">CivicGeo AI identifies civic problems from your photo, works out the responsible department from the exact location, and keeps you updated until it is fixed.</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link className="btn-accent px-6 py-3 text-base" to={me ? homeFor(me.role) : "/register"}>Report a civic issue</Link>
            <Link className="btn px-6 py-3 text-base text-white ring-1 ring-white/30 hover:bg-white/10" to="/login">Officer / admin login</Link>
          </div>
        </div>
        <div className="rounded-3xl bg-white/5 p-6 ring-1 ring-white/15">
          <ol className="space-y-4">
            {["Upload a photo + short description", "AI classifies the image and text, then cross-checks them", "Location → jurisdiction → department", "The officer resolves it and you confirm the fix"].map((s, i) => (
              <li key={s} className="flex items-center gap-4"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-saffron-400 font-bold text-brand-950">{i + 1}</span><span className="text-brand-50">{s}</span></li>
            ))}
          </ol>
        </div>
      </section>
      <section className="bg-slate-50 py-16 text-ink-900">
        <div className="mx-auto grid max-w-6xl gap-5 px-5 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(([t, d]) => <div key={t} className="card p-5"><h3 className="h2">{t}</h3><p className="mt-2 muted">{d}</p></div>)}
        </div>
        <p className="mx-auto mt-10 max-w-3xl px-5 text-center text-xs text-ink-500">CivicGeo AI is an MCA academic project. Assignments are internal to this platform. They are not official submissions to any government body unless an authorised integration confirms delivery.</p>
      </section>
    </div>
  );
}

function AuthShell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-br from-brand-50 to-slate-100 p-4">
      <div className="card w-full max-w-md p-7">
        <Logo /><h1 className="h1 mt-6">{title}</h1>
        <div className="mt-6">{children}</div>
      </div>
    </div>
  );
}

export function Login() {
  const { me, login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState(""); const [pw, setPw] = useState(""); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  if (me) return <Navigate to={homeFor(me.role)} />;
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try { const m = await login(email, pw); nav(homeFor(m.role)); } catch (x) { setErr(errMsg(x)); } finally { setBusy(false); }
  };
  return (
    <AuthShell title="Sign in">
      <form onSubmit={submit} className="space-y-4">
        {err && <Alert tone="error">{err}</Alert>}
        <div><label className="label" htmlFor="email">Email</label><input id="email" className="input" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
        <div><label className="label" htmlFor="pw">Password</label><input id="pw" className="input" type="password" autoComplete="current-password" required value={pw} onChange={(e) => setPw(e.target.value)} /></div>
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
        <p className="muted text-center">New citizen? <Link className="font-semibold text-brand-700" to="/register">Create an account</Link></p>
      </form>
    </AuthShell>
  );
}

export function Register() {
  const { me, refresh } = useAuth();
  const nav = useNavigate();
  const [f, setF] = useState({ full_name: "", email: "", phone: "", password: "" }); const [err, setErr] = useState(""); const [busy, setBusy] = useState(false);
  if (me) return <Navigate to={homeFor(me.role)} />;
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setBusy(true); setErr("");
    try {
      const r = await api.post("/api/auth/register", { ...f, phone: f.phone || null });
      sessionStorage.setItem("cg_token", r.data.access_token); await refresh(); nav("/citizen/new");
    } catch (x) { setErr(errMsg(x)); } finally { setBusy(false); }
  };
  const field = (k: keyof typeof f, label: string, type = "text", extra: object = {}) => (
    <div><label className="label" htmlFor={k}>{label}</label><input id={k} className="input" type={type} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} {...extra} /></div>
  );
  return (
    <AuthShell title="Create citizen account">
      <form onSubmit={submit} className="space-y-4">
        {err && <Alert tone="error">{err}</Alert>}
        {field("full_name", "Full name", "text", { required: true, minLength: 2 })}
        {field("email", "Email", "email", { required: true, autoComplete: "email" })}
        {field("phone", "Phone (optional)", "tel", { pattern: "\\+?[0-9 ]{7,15}" })}
        {field("password", "Password (8+ chars, letters and digits)", "password", { required: true, minLength: 8, autoComplete: "new-password" })}
        <button className="btn-primary w-full" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
        <p className="muted text-center">Have an account? <Link className="font-semibold text-brand-700" to="/login">Sign in</Link></p>
      </form>
    </AuthShell>
  );
}

export function Profile() {
  const { me, refresh } = useAuth();
  const [name, setName] = useState(me?.full_name || ""); const [phone, setPhone] = useState(me?.phone || ""); const [msg, setMsg] = useState(""); const [err, setErr] = useState("");
  const save = async (e: FormEvent) => {
    e.preventDefault(); setErr(""); setMsg("");
    try { await api.patch("/api/auth/me", { full_name: name, phone: phone || null }); await refresh(); setMsg("Profile updated."); } catch (x) { setErr(errMsg(x)); }
  };
  return (
    <div className="max-w-lg space-y-4">
      <h1 className="h1">Profile</h1>
      <form onSubmit={save} className="card space-y-4 p-6">
        {msg && <Alert tone="ok">{msg}</Alert>}{err && <Alert tone="error">{err}</Alert>}
        <p className="muted">{me?.email} · {me?.role}{me?.department ? ` · ${me.department.name}` : ""}</p>
        <div><label className="label" htmlFor="n">Full name</label><input id="n" className="input" value={name} onChange={(e) => setName(e.target.value)} /></div>
        <div><label className="label" htmlFor="p">Phone</label><input id="p" className="input" value={phone} onChange={(e) => setPhone(e.target.value)} /></div>
        <button className="btn-primary">Save</button>
      </form>
    </div>
  );
}
