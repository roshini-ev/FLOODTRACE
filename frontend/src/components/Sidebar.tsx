import { AlertTriangle, FileText, Map, Upload } from "lucide-react";
import type { Mission, PageId } from "../types";

interface SidebarProps {
  activePage: PageId;
  onSelectPage: (page: PageId) => void;
  missions: Mission[];
  selectedMissionId: string | null;
  onSelectMission: (id: string) => void;
}

const NAV_ITEMS: { id: PageId; label: string; icon: typeof Map }[] = [
  { id: "rescue", label: "Rescue Route Detection", icon: Map },
  { id: "damage", label: "Damage Assessment", icon: AlertTriangle },
  { id: "upload", label: "Upload Mission Data", icon: Upload },
  { id: "reports", label: "Reports", icon: FileText },
];

export function Sidebar({
  activePage,
  onSelectPage,
  missions,
  selectedMissionId,
  onSelectMission,
}: SidebarProps) {
  return (
    <aside className="w-64 shrink-0 bg-[#0b1120] border-r border-slate-800 flex flex-col justify-between">
      <div>
        <div className="px-5 py-4 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-2.5 h-2.5 rounded-sm bg-sky-400" />
            <span className="text-sm font-semibold tracking-wider text-slate-100 uppercase">
              FLOODTRACE
            </span>
          </div>
          <p className="text-[11px] text-slate-400 mt-1">
            Velachery, Chennai · Disaster Ops
          </p>
        </div>

        <nav className="p-3 space-y-1" aria-label="Main Navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-current={active ? "page" : undefined}
                onClick={() => onSelectPage(item.id)}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-md text-sm font-medium transition-colors text-left ${
                  active
                    ? "bg-slate-800 text-sky-400 border border-slate-700"
                    : "text-slate-300 hover:bg-slate-800/60 hover:text-slate-100 border border-transparent"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="p-3 border-t border-slate-800">
        <label
          htmlFor="mission-select"
          className="block text-[11px] uppercase tracking-wider text-slate-400 mb-1.5"
        >
          Active Mission
        </label>
        {missions.length === 0 ? (
          <div className="text-xs text-slate-500 bg-slate-900/70 border border-slate-800 rounded px-2.5 py-2">
            No missions yet
          </div>
        ) : (
          <select
            id="mission-select"
            value={selectedMissionId || ""}
            onChange={(e) => onSelectMission(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-sky-500"
          >
            {missions.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name} ({m.status})
              </option>
            ))}
          </select>
        )}
      </div>
    </aside>
  );
}
