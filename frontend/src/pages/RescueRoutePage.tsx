import { useState } from "react";
import { Layers, Navigation, ShieldAlert, X } from "lucide-react";
import { DisasterMap, type MapLayersState } from "../components/DisasterMap";
import type { MissionReport, PageId, RescueRecommendation } from "../types";

interface RescueRoutePageProps {
  report: MissionReport | null;
  loading: boolean;
  onNavigate: (page: PageId) => void;
}

export function RescueRoutePage({ report, loading, onNavigate }: RescueRoutePageProps) {
  const [layers, setLayers] = useState<MapLayersState>({
    floodZones: true,
    roads: true,
    routes: true,
    people: true,
    damage: false,
  });
  const [selectedRescue, setSelectedRescue] = useState<RescueRecommendation | null>(null);
  const [showLayerMenu, setShowLayerMenu] = useState(false);

  const summary = report?.summary;

  return (
    <div className="flex flex-col h-full">
      {/* Compact 4-stat operational bar */}
      <header className="px-4 py-2.5 bg-[#0b1120] border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h1 className="text-sm font-semibold text-slate-100">Rescue Route Detection</h1>
          {report?.mission.data_source_type === "demonstration" && (
            <span className="px-2 py-0.5 text-[11px] font-medium rounded bg-amber-950/70 text-amber-300 border border-amber-800/70">
              Demonstration Dataset (Simulated)
            </span>
          )}
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
          <div className="px-3 py-1.5 rounded bg-slate-900 border border-slate-800">
            <span className="text-slate-400">People Detected: </span>
            <span className="font-semibold text-slate-100">{summary ? summary.people_detected : "—"}</span>
          </div>
          <div className="px-3 py-1.5 rounded bg-slate-900 border border-slate-800">
            <span className="text-slate-400">Potentially Isolated: </span>
            <span className="font-semibold text-amber-300">
              {summary ? summary.potentially_isolated_locations : "—"}
            </span>
          </div>
          <div className="px-3 py-1.5 rounded bg-slate-900 border border-slate-800">
            <span className="text-slate-400">Blocked Roads: </span>
            <span className="font-semibold text-red-400">
              {summary ? summary.blocked_road_segments : "—"}
            </span>
          </div>
          <div className="px-3 py-1.5 rounded bg-slate-900 border border-slate-800">
            <span className="text-slate-400">High Priority: </span>
            <span className="font-semibold text-sky-400">
              {summary ? summary.high_priority_rescue_locations : "—"}
            </span>
          </div>
        </div>
      </header>

      {/* Main Map Area */}
      <div className="relative flex-1 min-h-0">
        <DisasterMap
          floodZonesGeoJson={report?.flood_zones_geojson ?? null}
          roadSegments={report?.road_segments ?? []}
          rescueRecommendations={report?.rescue_recommendations ?? []}
          geolocations={report?.geolocations ?? []}
          damageAssessments={[]}
          layers={layers}
          selectedRouteId={selectedRescue?.id ?? null}
          onSelectRescue={(item) => setSelectedRescue(item)}
        />

        {/* Layer Controls */}
        <div className="absolute top-3 left-3 z-10">
          <button
            type="button"
            aria-expanded={showLayerMenu}
            aria-controls="map-layers-menu"
            onClick={() => setShowLayerMenu((v) => !v)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-[#0b1120]/95 border border-slate-700 text-xs font-medium text-slate-200 hover:border-slate-500"
          >
            <Layers className="w-3.5 h-3.5 text-sky-400" />
            Layers
          </button>
          {showLayerMenu && (
            <div id="map-layers-menu" className="mt-1.5 w-48 p-2.5 rounded bg-[#0b1120]/95 border border-slate-700 space-y-1.5 text-xs">
              {(
                [
                  ["floodZones", "Flood Zones"],
                  ["roads", "Road Accessibility"],
                  ["routes", "Suggested Routes"],
                  ["people", "Priority Markers"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="flex items-center gap-2 text-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={layers[key]}
                    onChange={(e) => setLayers((prev) => ({ ...prev, [key]: e.target.checked }))}
                    className="accent-sky-500"
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          )}
        </div>

        {/* Map Legend */}
        <div className="absolute bottom-3 left-3 z-10 px-3 py-2 rounded bg-[#0b1120]/90 border border-slate-800 text-[11px] text-slate-300 flex flex-wrap gap-3">
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-0.5 bg-green-500 inline-block" /> Accessible (Est.)
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-0.5 bg-amber-500 inline-block" /> Potentially Blocked
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-0.5 bg-red-500 inline-block" /> Flooded
          </span>
          <span className="flex items-center gap-1.5">
            <span className="w-3 h-0.5 bg-cyan-400 inline-block" /> Rescue Route
          </span>
        </div>

        {/* Honest Empty State */}
        {!loading && !report && (
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
            <div className="pointer-events-auto max-w-sm p-5 rounded-md bg-[#0b1120]/95 border border-slate-700 text-center">
              <ShieldAlert className="w-6 h-6 text-sky-400 mx-auto mb-2" />
              <p className="text-sm font-medium text-slate-100">No processed mission data</p>
              <p className="text-xs text-slate-400 mt-1">
                Upload UAV imagery, GNSS telemetry, or flood masks to detect people, blocked roads, and rescue routes.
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
        )}

        {/* Selected Rescue Route / Priority Panel (shown only when clicked) */}
        {selectedRescue && (
          <div className="absolute top-3 right-12 z-20 w-80 max-h-[80%] overflow-y-auto rounded-md bg-[#0b1120]/95 border border-slate-700 p-3.5 text-xs">
            <div className="flex items-start justify-between gap-2 pb-2 border-b border-slate-800">
              <div>
                <span className="text-[11px] uppercase tracking-wider text-sky-400 font-semibold">
                  Priority #{selectedRescue.priority_rank} · {selectedRescue.priority_level}
                </span>
                <h2 className="text-sm font-semibold text-slate-100 mt-0.5">
                  {selectedRescue.target_label}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setSelectedRescue(null)}
                className="text-slate-400 hover:text-slate-200"
                aria-label="Close detail panel"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="mt-2.5 space-y-2 text-slate-300">
              <p>{selectedRescue.explanation}</p>
              <div className="grid grid-cols-2 gap-2 pt-1">
                <div className="bg-slate-900 p-2 rounded border border-slate-800">
                  <div className="text-slate-400 text-[10px]">Priority Score</div>
                  <div className="font-semibold text-slate-100">{selectedRescue.priority_score} / 100</div>
                </div>
                <div className="bg-slate-900 p-2 rounded border border-slate-800">
                  <div className="text-slate-400 text-[10px]">Confidence</div>
                  <div className="font-semibold text-slate-100">
                    {(selectedRescue.confidence * 100).toFixed(0)}%
                  </div>
                </div>
                <div className="bg-slate-900 p-2 rounded border border-slate-800">
                  <div className="text-slate-400 text-[10px]">Route Status</div>
                  <div className="font-semibold text-cyan-300 flex items-center gap-1">
                    <Navigation className="w-3 h-3" />
                    {selectedRescue.route_distance_m != null
                      ? `${selectedRescue.route_distance_m} m`
                      : "Unavailable"}
                  </div>
                </div>
                <div className="bg-slate-900 p-2 rounded border border-slate-800">
                  <div className="text-slate-400 text-[10px]">Coordinates</div>
                  <div className="font-mono text-[11px] text-slate-200">
                    {selectedRescue.latitude?.toFixed(4)}, {selectedRescue.longitude?.toFixed(4)}
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
