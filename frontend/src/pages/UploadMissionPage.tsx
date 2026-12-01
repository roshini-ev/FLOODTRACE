import { useRef, useState } from "react";
import { CheckCircle2, Play, RefreshCw, Sparkles, UploadCloud } from "lucide-react";
import { api } from "../api";
import type { AgentRun, Mission, MissionFile, PageId } from "../types";

interface UploadMissionPageProps {
  missions: Mission[];
  selectedMission: Mission | null;
  agents: AgentRun[];
  onMissionCreated: (mission: Mission) => Promise<void>;
  onMissionUpdated: (missionId: string) => Promise<void>;
  onNavigate: (page: PageId) => void;
}

const FILE_CATEGORIES: { value: MissionFile["file_category"]; label: string }[] = [
  { value: "uav_video", label: "UAV Video (.mp4, .avi, .mov)" },
  { value: "uav_image", label: "UAV Image (.jpg, .png)" },
  { value: "pre_event_image", label: "Pre-Event Reference Image (.jpg, .png)" },
  { value: "satellite_image", label: "Satellite Imagery (.tif, .jpg, .png)" },
  { value: "gnss_telemetry", label: "GNSS / NavIC Telemetry (.csv, .json)" },
  { value: "flood_mask", label: "Flood Extent Mask (.geojson, .json)" },
  { value: "geojson_boundary", label: "Geographical Boundary (.geojson, .json)" },
  { value: "road_network", label: "Custom Road Network (.geojson)" },
];

export function UploadMissionPage({
  selectedMission,
  agents,
  onMissionCreated,
  onMissionUpdated,
  onNavigate,
}: UploadMissionPageProps) {
  const [missionName, setMissionName] = useState("");
  const [areaName, setAreaName] = useState("Velachery, Chennai, Tamil Nadu, India");
  const [category, setCategory] = useState<MissionFile["file_category"]>("uav_image");
  const [dragActive, setDragActive] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleCreateMission = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!missionName.trim()) {
      setError("Please enter a mission name.");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const m = await api.createMission({
        name: missionName.trim(),
        area_name: areaName.trim() || "Velachery, Chennai",
        description: "",
      });
      setMissionName("");
      await onMissionCreated(m);
      setNotice(`Mission "${m.name}" created. Upload files below.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create mission.");
    } finally {
      setBusy(false);
    }
  };

  const handleLoadDemo = async () => {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const m = await api.createDemoMission();
      await onMissionCreated(m);
      setNotice("Loaded and processed Velachery simulated demonstration dataset.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load demonstration dataset.");
    } finally {
      setBusy(false);
    }
  };

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    if (!selectedMission) {
      setError("Create or select a mission before uploading files.");
      return;
    }
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      for (const file of Array.from(fileList)) {
        setUploadProgress(0);
        await api.uploadFile(selectedMission.id, file, category, (pct) => setUploadProgress(pct));
      }
      setUploadProgress(null);
      await onMissionUpdated(selectedMission.id);
      setNotice(`Uploaded ${fileList.length} file(s) to "${selectedMission.name}".`);
    } catch (err) {
      setUploadProgress(null);
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleProcess = async () => {
    if (!selectedMission) return;
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await api.processMission(selectedMission.id);
      await onMissionUpdated(selectedMission.id);
      setNotice("All 5 AI agents finished processing. Results are now available on Rescue & Damage pages.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Processing failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="h-full overflow-y-auto p-5 space-y-5 max-w-5xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div>
          <h1 className="text-base font-semibold text-slate-100">Upload Mission Data</h1>
          <p className="text-xs text-slate-400">
            Single upload workflow shared across Rescue Route Detection, Damage Assessment, and Reports.
          </p>
        </div>
        <button
          type="button"
          disabled={busy}
          onClick={handleLoadDemo}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-600 text-xs font-medium text-amber-300 disabled:opacity-50"
        >
          <Sparkles className="w-3.5 h-3.5" />
          Load Velachery Demo Dataset (Simulated)
        </button>
      </div>

      {error && (
        <div role="alert" aria-live="assertive" className="p-3 rounded bg-red-950/70 border border-red-800 text-xs text-red-200">
          {error}
        </div>
      )}
      {notice && (
        <div role="status" aria-live="polite" className="p-3 rounded bg-sky-950/60 border border-sky-800 text-xs text-sky-200 flex items-center justify-between gap-2">
          <span>{notice}</span>
          <button
            type="button"
            onClick={() => onNavigate("rescue")}
            className="underline font-medium text-sky-300"
          >
            View on Map
          </button>
        </div>
      )}

      {/* Step 1: Create Mission */}
      <form
        onSubmit={handleCreateMission}
        className="p-4 rounded-md bg-[#0b1120] border border-slate-800 grid grid-cols-1 md:grid-cols-12 gap-3 items-end"
      >
        <div className="md:col-span-5">
          <label htmlFor="mission-name-input" className="block text-[11px] text-slate-400 mb-1">Mission Name</label>
          <input
            id="mission-name-input"
            type="text"
            value={missionName}
            onChange={(e) => setMissionName(e.target.value)}
            placeholder="e.g. Velachery Sector 4 UAV Sortie"
            className="w-full bg-slate-900 border border-slate-700 rounded px-3 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
          />
        </div>
        <div className="md:col-span-5">
          <label htmlFor="mission-area-input" className="block text-[11px] text-slate-400 mb-1">Geographical Area</label>
          <input
            id="mission-area-input"
            type="text"
            value={areaName}
            onChange={(e) => setAreaName(e.target.value)}
            className="w-full bg-slate-900 border border-slate-700 rounded px-3 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-sky-500"
          />
        </div>
        <div className="md:col-span-2">
          <button
            type="submit"
            disabled={busy}
            className="w-full px-3 py-1.5 rounded bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white disabled:opacity-50"
          >
            Create Mission
          </button>
        </div>
      </form>

      {/* Step 2: Upload Files */}
      <div className="p-4 rounded-md bg-[#0b1120] border border-slate-800 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs font-medium text-slate-200">
            Target Mission:{" "}
            <span className="text-sky-400">
              {selectedMission ? selectedMission.name : "None selected"}
            </span>
          </div>
          <select
            aria-label="Data type category"
            value={category}
            onChange={(e) => setCategory(e.target.value as MissionFile["file_category"])}
            className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1.5 text-xs text-slate-200"
          >
            {FILE_CATEGORIES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </select>
        </div>

        <div
          role="button"
          tabIndex={0}
          aria-label="Upload mission files: drag and drop or press Enter to browse"
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            void handleFiles(e.dataTransfer.files);
          }}
          onClick={() => fileInputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              fileInputRef.current?.click();
            }
          }}
          className={`border-2 border-dashed rounded-md p-6 text-center cursor-pointer transition-colors ${
            dragActive
              ? "border-sky-400 bg-sky-950/20"
              : "border-slate-700 hover:border-slate-500 bg-slate-900/40"
          }`}
        >
          <UploadCloud className="w-6 h-6 text-sky-400 mx-auto mb-2" aria-hidden="true" />
          <p className="text-xs font-medium text-slate-200">
            Drag and drop mission files here, or click to browse
          </p>
          <p className="text-[11px] text-slate-400 mt-1">
            Supports UAV video, satellite/UAV images, GNSS/NavIC CSV/JSON, and GeoJSON flood/road layers
          </p>
          <input
            ref={fileInputRef}
            type="file"
            multiple
            tabIndex={-1}
            aria-hidden="true"
            className="hidden"
            onChange={(e) => void handleFiles(e.target.files)}
          />
        </div>

        {uploadProgress !== null && (
          <div
            role="progressbar"
            aria-label="File upload progress"
            aria-valuenow={uploadProgress}
            aria-valuemin={0}
            aria-valuemax={100}
            className="w-full bg-slate-800 rounded h-2 overflow-hidden"
          >
            <div
              className="bg-sky-500 h-full transition-all"
              style={{ width: `${uploadProgress}%` }}
            />
          </div>
        )}

        {selectedMission && selectedMission.files.length > 0 && (
          <div className="space-y-2 pt-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-slate-300">
                Associated Files ({selectedMission.files.length})
              </span>
              <button
                type="button"
                disabled={busy}
                onClick={handleProcess}
                className="flex items-center gap-1.5 px-3.5 py-1.5 rounded bg-emerald-600 hover:bg-emerald-500 text-xs font-medium text-white disabled:opacity-50"
              >
                {selectedMission.status === "completed" ? (
                  <RefreshCw className="w-3.5 h-3.5" />
                ) : (
                  <Play className="w-3.5 h-3.5" />
                )}
                {selectedMission.status === "completed"
                  ? "Re-run 5-Agent Pipeline"
                  : "Run 5-Agent Pipeline"}
              </button>
            </div>

            <div className="divide-y divide-slate-800 border border-slate-800 rounded bg-slate-900/50">
              {selectedMission.files.map((f) => (
                <div key={f.id} className="px-3 py-2 flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2">
                    <span className="text-slate-100 font-medium">{f.filename}</span>
                    <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] text-slate-300">
                      {f.file_category}
                    </span>
                    <span className="px-1.5 py-0.5 rounded bg-slate-800/70 text-[10px] text-slate-400">
                      {f.data_origin}
                    </span>
                  </div>
                  <span className="text-slate-400 font-mono text-[11px]">
                    {(f.size_bytes / 1024).toFixed(1)} KB
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Step 3: Agent Pipeline Status */}
      {agents.length > 0 && (
        <div className="p-4 rounded-md bg-[#0b1120] border border-slate-800 space-y-2.5">
          <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-300">
            Multi-Agent Execution Status
          </h2>
          <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5">
            {agents.map((a) => (
              <div
                key={a.id}
                className="p-2.5 rounded bg-slate-900 border border-slate-800 text-xs space-y-1"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold capitalize text-slate-100">{a.agent_name}</span>
                  <span
                    className={`flex items-center gap-1 text-[10px] uppercase font-medium ${
                      a.status === "completed"
                        ? "text-emerald-400"
                        : a.status === "failed"
                          ? "text-red-400"
                          : "text-slate-400"
                    }`}
                  >
                    {a.status === "completed" && <CheckCircle2 className="w-3 h-3" />}
                    {a.status}
                  </span>
                </div>
                <p className="text-[11px] text-slate-400 leading-snug">{a.summary}</p>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
