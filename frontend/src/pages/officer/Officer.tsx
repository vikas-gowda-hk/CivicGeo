import { useEffect, useState } from "react";
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, errMsg, type Brief } from "../../api";
import ComplaintTable from "../../components/ComplaintTable";
import { ComplaintsMap } from "../../components/Maps";
import { Alert, Empty, Spinner, StatCard, pretty } from "../../components/ui";

interface Stats { department: string; total: number; new: number; in_progress: number; resolved: number; resolution_rate: number; by_status: Record<string, number>; by_priority: Record<string, number>; by_category: Record<string, number> }
const PCOL: Record<string, string> = { critical: "#dc2626", high: "#f97316", medium: "#f5b335", low: "#94a3b8" };

export function OfficerDashboard() {
  const [items, setItems] = useState<Brief[] | null>(null); const [stats, setStats] = useState<Stats | null>(null);
  const [status, setStatus] = useState(""); const [prio, setPrio] = useState(""); const [err, setErr] = useState("");
  useEffect(() => { api.get("/api/officer/stats").then((r) => setStats(r.data)).catch((e) => setErr(errMsg(e))); }, []);
  useEffect(() => {
    setItems(null);
    api.get("/api/officer/complaints", { params: { status: status || undefined, priority: prio || undefined } }).then((r) => setItems(r.data)).catch((e) => setErr(errMsg(e)));
  }, [status, prio]);
  const urgent = (stats?.by_priority.critical || 0) + (stats?.by_priority.high || 0);
  return (
    <div className="space-y-6">
      <div><h1 className="h1">{stats?.department || "Department"} queue</h1><p className="muted">Complaints assigned to your department, highest priority first.</p></div>
      {err && <Alert tone="error">{err}</Alert>}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <StatCard label="Assigned total" value={stats?.total ?? "—"} />
        <StatCard label="New" value={stats?.new ?? "—"} tone="amber" />
        <StatCard label="In progress" value={stats?.in_progress ?? "—"} tone="slate" />
        <StatCard label="Resolved" value={stats?.resolved ?? "—"} tone="green" hint={stats ? `${Math.round(stats.resolution_rate * 100)}% resolution rate` : undefined} />
        <StatCard label="Critical + high" value={urgent} tone="red" />
      </div>
      {stats && stats.total > 0 && (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="card p-4"><h2 className="h2 mb-2">By status</h2>
            <ResponsiveContainer width="100%" height={220}><BarChart data={Object.entries(stats.by_status).map(([k, v]) => ({ k: pretty(k), v }))}><XAxis dataKey="k" fontSize={11} /><YAxis allowDecimals={false} fontSize={11} /><Tooltip /><Bar dataKey="v" fill="#128371" radius={[6, 6, 0, 0]} /></BarChart></ResponsiveContainer></div>
          <div className="card p-4"><h2 className="h2 mb-2">By priority</h2>
            <ResponsiveContainer width="100%" height={220}><PieChart><Pie data={Object.entries(stats.by_priority).map(([k, v]) => ({ name: pretty(k), k, v }))} dataKey="v" nameKey="name" innerRadius={50} outerRadius={85} label>
              {Object.keys(stats.by_priority).map((k) => <Cell key={k} fill={PCOL[k]} />)}</Pie><Tooltip /></PieChart></ResponsiveContainer></div>
        </div>
      )}
      <div className="flex flex-wrap gap-2">
        <select className="input w-auto" value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
          <option value="">All statuses</option>{["assigned", "acknowledged", "in_progress", "reopened", "resolved", "closed"].map((s) => <option key={s} value={s}>{pretty(s)}</option>)}
        </select>
        <select className="input w-auto" value={prio} onChange={(e) => setPrio(e.target.value)} aria-label="Filter by priority">
          <option value="">All priorities</option>{["critical", "high", "medium", "low"].map((s) => <option key={s} value={s}>{pretty(s)}</option>)}
        </select>
      </div>
      {!items ? <Spinner /> : items.length === 0 ? <Empty title="Nothing here">No complaints match these filters.</Empty> : <ComplaintTable items={items} linkBase="/officer/complaints" showDept={false} />}
    </div>
  );
}

export function OfficerMap() {
  const [items, setItems] = useState<Brief[] | null>(null);
  useEffect(() => { api.get("/api/officer/complaints").then((r) => setItems(r.data)); }, []);
  return <div className="space-y-4"><h1 className="h1">Assigned complaints map</h1>{items ? <ComplaintsMap items={items} linkBase="/officer/complaints" /> : <Spinner />}</div>;
}
