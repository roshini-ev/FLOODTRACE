import { useMemo, useState } from "react";
import { AlertTriangle, X } from "lucide-react";
import { resolveMediaUrl } from "../api";
import { DisasterMap } from "../components/DisasterMap";
import type { DamageAssessment, MissionReport, PageId } from "../types";

interface DamageAssessmentPageProps {
  report: MissionReport | null;
  onNavigate: (page: PageId) => void;
}

export function DamageAssessmentPage({ report, onNavigate }: DamageAssessmentPageProps) {
  const [classFilter, setClassFilter] = useState<string>("all");
  const [severityFilter, setSeverityFilter] = useState<string>("all");
  const [selectedDamage, setSelectedDamage] = useState<DamageAssessment | null>(null);

  const filtered = useMemo(() => {
    const items = report?.damage_assessments ?? [];
    return items.filter((item) => {
      if (classFilter !== "all" && item.damage_class !== classFilter) return false;
      if (severityFilter !== "all" && item.severity !== severityFilter) return false;
      return true;
    });
  }, [report, classFilter, severityFilter]);

  if (!report) {
    return (
      <div className="h-full flex items-center justify-center p-6">
        <div className="max-w-sm p-5 rounded-md bg-[#0b1120] border border-slate-800 text-center">
          <AlertTriangle className="w-6 h-6 text-amber-400 mx-auto mb-2" />
          <p className="text-sm font-medium text-slate-100">No damage assessment data</p>
          <p className="text-xs text-slate-400 mt-1">
            Process a mission with UAV or satellite imagery to evaluate building damage and flood exposure.
          </p>
          <button
            type="button"
            onClick={() => onNavigate("upload")}
            className="mt-3 px-3.5 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white"
          >
            Go to Upload Mission Data
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col h-full">
      <header className="px-4 py-2.5 bg-[#0b1120] border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-sm font-semibold text-slate-100">Damage Assessment</h1>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            aria-label="Filter by damage category"
            value={classFilter}
            onChange={(e) => setClassFilter(e.target.value)}
            className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-200"
          >
            <option value="all">All Categories</option>
            <option value="confirmed_damage">Confirmed Damage</option>
            <option value="suspected_structural_damage">Suspected Structural</option>
            <option value="visible_damage">Visible Damage</option>
            <option value="flood_exposure">Flood Exposure Only</option>
            <option value="none">No Damage</option>
          </select>

          <select
            aria-label="Filter by severity"
            value={severityFilter}
            onChange={(e) => setSeverityFilter(e.target.value)}
            className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1 text-slate-200"
          >
            <option value="all">All Severities</option>
            <option value="critical">Critical</option>
            <option value="high">High</option>
            <option value="moderate">Moderate</option>
            <option value="low">Low</option>
          </select>
        </div>
      </header>

      <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-12">
        {/* Map */}
        <div className="lg:col-span-7 relative min-h-[320px] border-b lg:border-b-0 lg:border-r border-slate-800">
          <DisasterMap
            floodZonesGeoJson={report.flood_zones_geojson}
            roadSegments={[]}
            rescueRecommendations={[]}
            geolocations={[]}
            damageAssessments={filtered}
            layers={{
              floodZones: true,
              roads: false,
              routes: false,
              people: false,
              damage: true,
            }}
            onSelectDamage={(item) => setSelectedDamage(item)}
          />
        </div>

        {/* Assessment List & Detail */}
        <div className="lg:col-span-5 overflow-y-auto p-4 space-y-2.5 bg-[#070b14]">
          {filtered.length === 0 ? (
            <div className="text-xs text-slate-400 p-4 border border-slate-800 rounded bg-[#0b1120]">
              No structures match the selected filters.
            </div>
          ) : (
            filtered.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelectedDamage(item)}
                className={`w-full text-left p-3 rounded border transition-colors ${
                  selectedDamage?.id === item.id
                    ? "bg-slate-800/90 border-sky-500"
                    : "bg-[#0b1120] border-slate-800 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-100">
                    {item.structure_name}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-medium uppercase ${
                      item.severity === "critical" || item.severity === "high"
                        ? "bg-rose-950 text-rose-300 border border-rose-800"
                        : item.severity === "moderate"
                          ? "bg-amber-950 text-amber-300 border border-amber-800"
                          : "bg-slate-800 text-slate-300"
                    }`}
                  >
                    {item.severity}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
                  <span>Class: {item.damage_class.replace(/_/g, " ")}</span>
                  <span>Conf: {(item.confidence * 100).toFixed(0)}%</span>
                  {item.has_before_after && item.change_score != null && (
                    <span>Change Score: {item.change_score}</span>
                  )}
                </div>
                <p className="mt-1.5 text-xs text-slate-300">{item.evidence_summary}</p>
              </button>
            ))
          )}

          {selectedDamage && (
            <div className="mt-3 p-3.5 rounded bg-[#0b1120] border border-slate-700 space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-slate-100">
                  Evidence Detail · {selectedDamage.structure_name}
                </span>
                <button
                  type="button"
                  aria-label="Close damage evidence panel"
                  onClick={() => setSelectedDamage(null)}
                  className="text-slate-400 hover:text-slate-200"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div className="grid grid-cols-2 gap-2 text-[11px]">
                <div className="bg-slate-900 p-2 rounded">
                  <span className="text-slate-400">Flood Exposed: </span>
                  <span className="text-slate-100">{selectedDamage.flood_exposed ? "Yes" : "No"}</span>
                </div>
                <div className="bg-slate-900 p-2 rounded">
                  <span className="text-slate-400">Affected Area: </span>
                  <span className="text-slate-100">
                    {selectedDamage.affected_area_sqm != null
                      ? `${selectedDamage.affected_area_sqm} m²`
                      : "Unknown"}
                  </span>
                </div>
              </div>
              {selectedDamage.annotated_image_url && (
                <img
                  src={resolveMediaUrl(selectedDamage.annotated_image_url) || ""}
                  alt={selectedDamage.structure_name}
                  className="w-full rounded border border-slate-800 max-h-48 object-contain bg-black"
                />
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
