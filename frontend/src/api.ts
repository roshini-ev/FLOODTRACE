import type {
  AgentRun,
  Mission,
  MissionFile,
  MissionReport,
} from "./types";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "https://floodtrace.onrender.com"
).replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, init);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      if (err?.detail) msg = err.detail;
    } catch {
      // ignore json parse error
    }
    throw new Error(msg);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export function resolveMediaUrl(url: string | null): string | null {
  if (!url) return null;
  if (url.startsWith("http://") || url.startsWith("https://")) return url;
  return `${API_BASE_URL}${url}`;
}

export const api = {
  health: () => request<{ status: string; service: string }>("/api/health"),
  listMissions: () => request<Mission[]>("/api/missions"),
  createMission: (payload: { name: string; area_name: string; description: string }) =>
    request<Mission>("/api/missions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  createDemoMission: () =>
    request<Mission>("/api/missions/demo/create", { method: "POST" }),
  deleteMission: (missionId: string) =>
    request<void>(`/api/missions/${missionId}`, { method: "DELETE" }),
  uploadFile: (
    missionId: string,
    file: File,
    fileCategory: string,
    onProgress?: (pct: number) => void
  ): Promise<MissionFile> => {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${API_BASE_URL}/api/missions/${missionId}/upload`);
      xhr.upload.onprogress = (evt) => {
        if (evt.lengthComputable && onProgress) {
          onProgress(Math.round((evt.loaded / evt.total) * 100));
        }
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText) as MissionFile);
        } else {
          try {
            const err = JSON.parse(xhr.responseText);
            reject(new Error(err.detail || `Upload failed (${xhr.status})`));
          } catch {
            reject(new Error(`Upload failed (${xhr.status})`));
          }
        }
      };
      xhr.onerror = () => reject(new Error("Network error during upload."));
      const form = new FormData();
      form.append("file", file);
      form.append("file_category", fileCategory);
      xhr.send(form);
    });
  },
  processMission: (missionId: string) =>
    request<Mission>(`/api/missions/${missionId}/process`, { method: "POST" }),
  retryMission: (missionId: string) =>
    request<Mission>(`/api/missions/${missionId}/retry`, { method: "POST" }),
  getAgents: (missionId: string) =>
    request<AgentRun[]>(`/api/missions/${missionId}/agents`),
  getReport: (missionId: string) =>
    request<MissionReport>(`/api/missions/${missionId}/report`),
  exportCsvUrl: (missionId: string) =>
    `${API_BASE_URL}/api/missions/${missionId}/export/csv`,
  exportGeoJsonUrl: (missionId: string) =>
    `${API_BASE_URL}/api/missions/${missionId}/export/geojson`,
};
