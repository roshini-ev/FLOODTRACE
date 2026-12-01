import { Download, FileText } from "lucide-react";
import { api, resolveMediaUrl } from "../api";
import type { MissionReport, PageId } from "../types";

interface ReportsPageProps {
  report: MissionReport | null;
  onNavigate: (page: PageId) => void;
}

export function ReportsPage({ report, onNavigate }: ReportsPageProps) {
  if (!report) {
    return (
      <div className="h-full flex items-center justify-center p-6">
        <div className="max-w-sm p-5 rounded-md bg-[#0b1120] border border-slate-800 text-center">
          <FileText className="w-6 h-6 text-sky-400 mx-auto mb-2" />
          <p className="text-sm font-medium text-slate-100">No mission report available</p>
          <p className="text-xs text-slate-400 mt-1">
            Reports are generated strictly from processed mission outputs. Upload and process a mission first.
          </p>
          <button
            type="button"
            onClick={() => onNavigate("upload")}
            className="mt-3 px-3.5 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white"
          >
            Upload Mission Data
          </button>
        </div>
      </div>
    );
  }

  const downloadJsonSummary = () => {
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `floodtrace_summary_${report.mission.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="h-full overflow-y-auto p-5 space-y-5 max-w-6xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-base font-semibold text-slate-100">
              Mission Report · {report.mission.name}
            </h1>
            <span className="px-2 py-0.5 rounded bg-slate-800 text-[11px] text-slate-300">
              {report.mission.data_source_type}
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-0.5">{report.mission.area_name}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <a
            href={api.exportCsvUrl(report.mission.id)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200"
          >
            <Download className="w-3.5 h-3.5 text-sky-400" />
            Export CSV
          </a>
          <a
            href={api.exportGeoJsonUrl(report.mission.id)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200"
          >
            <Download className="w-3.5 h-3.5 text-emerald-400" />
            Export GeoJSON
          </a>
          <button
            type="button"
            onClick={downloadJsonSummary}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-white font-medium"
          >
            <Download className="w-3.5 h-3.5" />
            Download Summary
          </button>
        </div>
      </div>

      {/* Overview Stats */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
        <div className="p-3 rounded bg-[#0b1120] border border-slate-800">
          <div className="text-slate-400">People / Vehicles / Buildings</div>
          <div className="text-sm font-semibold text-slate-100 mt-1">
            {report.summary.people_detected} / {report.summary.vehicles_detected} /{" "}
            {report.summary.buildings_detected}
          </div>
        </div>
        <div className="p-3 rounded bg-[#0b1120] border border-slate-800">
          <div className="text-slate-400">Potentially Isolated</div>
          <div className="text-sm font-semibold text-amber-300 mt-1">
            {report.summary.potentially_isolated_locations}
          </div>
        </div>
        <div className="p-3 rounded bg-[#0b1120] border border-slate-800">
          <div className="text-slate-400">Blocked / Accessible Roads</div>
          <div className="text-sm font-semibold text-slate-100 mt-1">
            <span className="text-red-400">{report.summary.blocked_road_segments}</span> /{" "}
            <span className="text-emerald-400">{report.summary.accessible_road_segments}</span>
          </div>
        </div>
        <div className="p-3 rounded bg-[#0b1120] border border-slate-800">
          <div className="text-slate-400">Damaged / Exposed Structures</div>
          <div className="text-sm font-semibold text-rose-300 mt-1">
            {report.summary.damaged_or_exposed_structures}
          </div>
        </div>
      </div>

      {/* Rescue Priority Ranking */}
      <section className="space-y-2">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
          Rescue Priority Ranking ({report.rescue_recommendations.length})
        </h2>
        <div className="overflow-x-auto border border-slate-800 rounded bg-[#0b1120]">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900 text-slate-400 border-b border-slate-800">
              <tr>
                <th scope="col" className="px-3 py-2">Rank</th>
                <th scope="col" className="px-3 py-2">Target</th>
                <th scope="col" className="px-3 py-2">Score</th>
                <th scope="col" className="px-3 py-2">Route</th>
                <th scope="col" className="px-3 py-2">Explanation</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800 text-slate-200">
              {report.rescue_recommendations.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-3 py-3 text-slate-400">
                    No geolocated rescue priorities in this mission.
                  </td>
                </tr>
              ) : (
                report.rescue_recommendations.map((r) => (
                  <tr key={r.id}>
                    <td className="px-3 py-2 font-semibold">#{r.priority_rank}</td>
                    <td className="px-3 py-2">{r.target_label}</td>
                    <td className="px-3 py-2">
                      {r.priority_score} ({r.priority_level})
                    </td>
                    <td className="px-3 py-2">
                      {r.route_distance_m != null ? `${r.route_distance_m} m` : r.route_status}
                    </td>
                    <td className="px-3 py-2 text-slate-300">{r.explanation}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Geolocation & Road Accessibility Summary */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Geolocation Results ({report.geolocations.length})
          </h2>
          <div className="max-h-60 overflow-y-auto border border-slate-800 rounded bg-[#0b1120] divide-y divide-slate-800 text-xs">
            {report.geolocations.map((g) => (
              <div key={g.id} className="px-3 py-2 flex items-center justify-between gap-2">
                <div>
                  <span className="font-medium text-slate-100 capitalize">{g.label}</span>{" "}
                  <span className="text-slate-400">({g.gnss_system})</span>
                  <div className="text-[11px] text-slate-400">{g.notes}</div>
                </div>
                <div className="text-right font-mono text-[11px] text-slate-300 shrink-0">
                  {g.latitude != null && g.longitude != null
                    ? `${g.latitude.toFixed(5)}, ${g.longitude.toFixed(5)}`
                    : g.location_status}
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Road Accessibility ({report.road_segments.length})
          </h2>
          <div className="max-h-60 overflow-y-auto border border-slate-800 rounded bg-[#0b1120] divide-y divide-slate-800 text-xs">
            {report.road_segments.map((rd) => (
              <div key={rd.id} className="px-3 py-2 flex items-center justify-between gap-2">
                <div>
                  <div className="font-medium text-slate-100">{rd.road_name}</div>
                  <div className="text-[11px] text-slate-400">
                    {rd.length_m} m · {rd.evidence_type}
                  </div>
                </div>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] uppercase font-medium ${
                    rd.accessibility_status === "flooded"
                      ? "bg-red-950 text-red-300"
                      : rd.accessibility_status === "potentially_blocked"
                        ? "bg-amber-950 text-amber-300"
                        : "bg-emerald-950 text-emerald-300"
                  }`}
                >
                  {rd.accessibility_status.replace(/_/g, " ")}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Annotated Imagery */}
      {report.annotated_media_urls.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Annotated Detection Outputs
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {report.annotated_media_urls.map((url) => (
              <img
                key={url}
                src={resolveMediaUrl(url) || ""}
                alt="Annotated mission detection"
                className="w-full rounded border border-slate-800 bg-black max-h-64 object-contain"
              />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
