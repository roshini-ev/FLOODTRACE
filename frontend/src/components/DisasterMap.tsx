import { useEffect, useRef } from "react";
import maplibregl from "maplibre-gl";
import type {
  DamageAssessment,
  GeolocationResult,
  RescueRecommendation,
  RoadSegment,
} from "../types";

export interface MapLayersState {
  floodZones: boolean;
  roads: boolean;
  routes: boolean;
  people: boolean;
  damage: boolean;
}

interface DisasterMapProps {
  center?: [number, number];
  zoom?: number;
  floodZonesGeoJson: { type: "FeatureCollection"; features: Record<string, unknown>[] } | null;
  roadSegments: RoadSegment[];
  rescueRecommendations: RescueRecommendation[];
  geolocations: GeolocationResult[];
  damageAssessments: DamageAssessment[];
  layers: MapLayersState;
  selectedRouteId?: string | null;
  onSelectRescue?: (item: RescueRecommendation) => void;
  onSelectDamage?: (item: DamageAssessment) => void;
}

const VELACHERY_CENTER: [number, number] = [80.2206, 12.9756];
const DYNAMIC_LAYER_IDS = ["flood-fill", "flood-outline", "roads-layer", "routes-layer"] as const;
const DYNAMIC_SOURCE_IDS = ["flood-src", "roads-src", "routes-src"] as const;

function clearDynamicMapData(map: maplibregl.Map): void {
  for (const id of DYNAMIC_LAYER_IDS) {
    if (map.getLayer(id)) map.removeLayer(id);
  }
  for (const src of DYNAMIC_SOURCE_IDS) {
    if (map.getSource(src)) map.removeSource(src);
  }
}

function syncFloodLayer(
  map: maplibregl.Map,
  floodZonesGeoJson: DisasterMapProps["floodZonesGeoJson"]
): void {
  if (!floodZonesGeoJson || floodZonesGeoJson.features.length === 0) return;
  map.addSource("flood-src", {
    type: "geojson",
    data: floodZonesGeoJson as unknown as GeoJSON.FeatureCollection,
  });
  map.addLayer({
    id: "flood-fill",
    type: "fill",
    source: "flood-src",
    paint: { "fill-color": "#0284c7", "fill-opacity": 0.32 },
  });
  map.addLayer({
    id: "flood-outline",
    type: "line",
    source: "flood-src",
    paint: { "line-color": "#38bdf8", "line-width": 1.5 },
  });
}

function syncRoadsLayer(map: maplibregl.Map, roadSegments: RoadSegment[]): void {
  if (roadSegments.length === 0) return;
  const roadFc: GeoJSON.FeatureCollection = {
    type: "FeatureCollection",
    features: roadSegments.map((r) => ({
      type: "Feature",
      properties: { id: r.id, name: r.road_name, status: r.accessibility_status },
      geometry: r.geometry,
    })),
  };
  map.addSource("roads-src", { type: "geojson", data: roadFc });
  map.addLayer({
    id: "roads-layer",
    type: "line",
    source: "roads-src",
    paint: {
      "line-width": 3.5,
      "line-color": [
        "match",
        ["get", "status"],
        "flooded",
        "#ef4444",
        "potentially_blocked",
        "#f59e0b",
        "accessible",
        "#22c55e",
        "#94a3b8",
      ],
    },
  });
}

function syncRoutesLayer(
  map: maplibregl.Map,
  rescueRecommendations: RescueRecommendation[],
  selectedRouteId?: string | null
): void {
  const routeFeatures = rescueRecommendations
    .filter((r) => r.recommended_route !== null)
    .map((r) => ({
      ...r.recommended_route!,
      properties: {
        ...r.recommended_route!.properties,
        id: r.id,
        selected: r.id === selectedRouteId ? 1 : 0,
      },
    }));
  if (routeFeatures.length === 0) return;

  map.addSource("routes-src", {
    type: "geojson",
    data: {
      type: "FeatureCollection",
      features: routeFeatures as unknown as GeoJSON.Feature[],
    },
  });
  map.addLayer({
    id: "routes-layer",
    type: "line",
    source: "routes-src",
    paint: {
      "line-color": ["case", ["==", ["get", "selected"], 1], "#22d3ee", "#38bdf8"],
      "line-width": ["case", ["==", ["get", "selected"], 1], 5, 3],
      "line-dasharray": [2, 1.5],
    },
  });
}

export function DisasterMap({
  center = VELACHERY_CENTER,
  zoom = 14.2,
  floodZonesGeoJson,
  roadSegments,
  rescueRecommendations,
  geolocations,
  damageAssessments,
  layers,
  selectedRouteId,
  onSelectRescue,
  onSelectDamage,
}: DisasterMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const onSelectRescueRef = useRef(onSelectRescue);
  const onSelectDamageRef = useRef(onSelectDamage);
  onSelectRescueRef.current = onSelectRescue;
  onSelectDamageRef.current = onSelectDamage;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          osm: {
            type: "raster",
            tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
            tileSize: 256,
            attribution: "© OpenStreetMap contributors",
          },
        },
        layers: [
          {
            id: "osm-basemap",
            type: "raster",
            source: "osm",
            paint: {
              "raster-brightness-max": 0.45,
              "raster-contrast": 0.15,
              "raster-saturation": -0.5,
            },
          },
        ],
      },
      center,
      zoom,
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");
    mapRef.current = map;

    return () => {
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const syncLayers = () => {
      clearDynamicMapData(map);
      if (layers.floodZones) syncFloodLayer(map, floodZonesGeoJson);
      if (layers.roads) syncRoadsLayer(map, roadSegments);
      if (layers.routes) syncRoutesLayer(map, rescueRecommendations, selectedRouteId);

      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];

      if (layers.people) {
        const seenCoords = new Set<string>();
        rescueRecommendations.forEach((r) => {
          if (r.latitude == null || r.longitude == null) return;
          seenCoords.add(`${r.latitude},${r.longitude}`);
          const el = document.createElement("button");
          el.type = "button";
          el.title = `Priority #${r.priority_rank}: ${r.target_label}`;
          el.setAttribute("aria-label", `Priority ${r.priority_rank}: ${r.target_label}`);
          const bg =
            r.priority_level === "critical"
              ? "bg-red-600 border-red-200"
              : r.priority_level === "high"
                ? "bg-amber-500 border-amber-100"
                : "bg-sky-500 border-sky-100";
          el.className = `w-6 h-6 rounded-full border-2 text-[10px] font-bold text-white flex items-center justify-center shadow ${bg}`;
          el.textContent = String(r.priority_rank);
          el.onclick = () => onSelectRescueRef.current?.(r);
          markersRef.current.push(
            new maplibregl.Marker({ element: el }).setLngLat([r.longitude, r.latitude]).addTo(map)
          );
        });

        geolocations
          .filter((g) => g.label === "person" && g.latitude != null && g.longitude != null)
          .forEach((g) => {
            const key = `${g.latitude},${g.longitude}`;
            if (seenCoords.has(key)) return;
            const el = document.createElement("div");
            el.className = "w-3.5 h-3.5 rounded-full bg-sky-400 border border-white";
            markersRef.current.push(
              new maplibregl.Marker({ element: el }).setLngLat([g.longitude!, g.latitude!]).addTo(map)
            );
          });
      }

      if (layers.damage) {
        damageAssessments.forEach((d) => {
          if (d.latitude == null || d.longitude == null) return;
          const el = document.createElement("button");
          el.type = "button";
          el.title = `${d.structure_name} (${d.damage_class})`;
          el.setAttribute("aria-label", `${d.structure_name}, ${d.damage_class.replace(/_/g, " ")}`);
          const color =
            d.damage_class === "confirmed_damage" || d.damage_class === "suspected_structural_damage"
              ? "bg-rose-600 border-rose-200"
              : d.damage_class === "visible_damage"
                ? "bg-amber-500 border-amber-200"
                : d.damage_class === "flood_exposure"
                  ? "bg-blue-500 border-blue-200"
                  : "bg-slate-600 border-slate-300";
          el.className = `w-4 h-4 rotate-45 border ${color}`;
          el.onclick = () => onSelectDamageRef.current?.(d);
          markersRef.current.push(
            new maplibregl.Marker({ element: el }).setLngLat([d.longitude, d.latitude]).addTo(map)
          );
        });
      }
    };

    if (map.isStyleLoaded()) {
      syncLayers();
    } else {
      map.once("load", syncLayers);
    }
  }, [
    floodZonesGeoJson,
    roadSegments,
    rescueRecommendations,
    geolocations,
    damageAssessments,
    layers,
    selectedRouteId,
  ]);

  return (
    <div
      ref={containerRef}
      className="w-full h-full min-h-[420px] bg-[#090e1a]"
      data-testid="disaster-map"
    />
  );
}
