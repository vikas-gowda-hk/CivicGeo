import { Link } from "react-router-dom";
import type { Brief } from "../api";
import { PriorityBadge, StatusBadge, fmtDate } from "./ui";

export default function ComplaintTable({ items, linkBase, showDept = true }: { items: Brief[]; linkBase: string; showDept?: boolean }) {
  return (
    <div className="card overflow-hidden">
      {/* mobile cards */}
      <ul className="divide-y md:hidden">
        {items.map((c) => (
          <li key={c.id}><Link to={`${linkBase}/${c.id}`} className="block p-4 hover:bg-slate-50">
            <div className="flex items-center justify-between"><span className="font-semibold">{c.category_label || "Awaiting review"}</span><PriorityBadge p={c.priority} /></div>
            <p className="font-mono text-xs text-brand-700">{c.tracking_id}</p>
            <div className="mt-1 flex items-center gap-2"><StatusBadge s={c.status} /><span className="text-xs text-ink-500">{c.city || "—"} · {fmtDate(c.created_at)}</span></div>
          </Link></li>
        ))}
      </ul>
      <table className="hidden w-full text-sm md:table">
        <thead className="bg-slate-50 text-left text-xs uppercase tracking-wide text-ink-500">
          <tr><th className="p-3">Tracking ID</th><th className="p-3">Issue</th><th className="p-3">Status</th><th className="p-3">Priority</th><th className="p-3">City</th>{showDept && <th className="p-3">Department</th>}<th className="p-3">Reported</th></tr>
        </thead>
        <tbody className="divide-y">
          {items.map((c) => (
            <tr key={c.id} className="hover:bg-slate-50">
              <td className="p-3"><Link className="font-mono font-semibold text-brand-700 hover:underline" to={`${linkBase}/${c.id}`}>{c.tracking_id}</Link></td>
              <td className="p-3">{c.category_label ? (c.needs_review ? <span className="text-amber-700">{c.category_label}?</span> : c.category_label) : <span className="text-amber-700">Awaiting review</span>}{c.duplicate_count > 0 && <span className="ml-1 text-xs text-amber-700">+{c.duplicate_count} dup</span>}</td>
              <td className="p-3"><StatusBadge s={c.status} /></td>
              <td className="p-3"><PriorityBadge p={c.priority} /></td>
              <td className="p-3">{c.city || "—"}</td>
              {showDept && <td className="p-3 text-ink-700">{c.department || <span className="text-amber-700">Review queue</span>}</td>}
              <td className="p-3 text-ink-500">{fmtDate(c.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
