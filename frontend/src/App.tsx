import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { Sidebar } from "./components/Sidebar";
import { DamageAssessmentPage } from "./pages/DamageAssessmentPage";
import { ReportsPage } from "./pages/ReportsPage";
import { RescueRoutePage } from "./pages/RescueRoutePage";
import { UploadMissionPage } from "./pages/UploadMissionPage";
import type { AgentRun, Mission, MissionReport, PageId } from "./types";

export function App() {
  const [activePage, setActivePage] = useState<PageId>("rescue");
  const [missions, setMissions] = useState<Mission[]>([]);
  const [selectedMissionId, setSelectedMissionId] = useState<string | null>(null);
  const selectedMissionIdRef = useRef<string | null>(null);
  selectedMissionIdRef.current = selectedMissionId;

  const [report, setReport] = useState<MissionReport | null>(null);
  const [agents, setAgents] = useState<AgentRun[]>([]);
  const [loading, setLoading] = useState<boolean>(false);

  const loadMissionDetails = useCallback(async (missionId: string) => {
    setLoading(true);
    try {
      const [rep, ag] = await Promise.all([
        api.getReport(missionId),
        api.getAgents(missionId),
      ]);
      setReport(rep);
      setAgents(ag);
    } catch {
      setReport(null);
      setAgents([]);
    } finally {
      setLoading(false);
    }
  }, []);

  const refreshMissions = useCallback(
    async (preferId?: string) => {
      try {
        const list = await api.listMissions();
        setMissions(list);
        const currentId = selectedMissionIdRef.current;
        const targetId =
          preferId ||
          (currentId && list.some((m) => m.id === currentId)
            ? currentId
            : list[0]?.id ?? null);
        setSelectedMissionId(targetId);
        if (targetId) {
          await loadMissionDetails(targetId);
        } else {
          setReport(null);
          setAgents([]);
        }
      } catch {
        // Backend may be offline during isolated frontend tests
      }
    },
    [loadMissionDetails]
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!cancelled) {
        await refreshMissions();
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [refreshMissions]);

  const handleSelectMission = (id: string) => {
    setSelectedMissionId(id);
    void loadMissionDetails(id);
  };

  const selectedMission = missions.find((m) => m.id === selectedMissionId) ?? null;

  return (
    <div className="flex flex-col md:flex-row h-screen w-screen overflow-hidden bg-[#070b14] text-slate-100">
      <Sidebar
        activePage={activePage}
        onSelectPage={setActivePage}
        missions={missions}
        selectedMissionId={selectedMissionId}
        onSelectMission={handleSelectMission}
      />

      <main className="flex-1 min-w-0 min-h-0 overflow-hidden">
        {activePage === "rescue" && (
          <RescueRoutePage
            report={report}
            loading={loading}
            onNavigate={setActivePage}
          />
        )}
        {activePage === "damage" && (
          <DamageAssessmentPage
            report={report}
            onNavigate={setActivePage}
          />
        )}
        {activePage === "upload" && (
          <UploadMissionPage
            missions={missions}
            selectedMission={selectedMission}
            agents={agents}
            onMissionCreated={async (m) => {
              await refreshMissions(m.id);
            }}
            onMissionUpdated={async (id) => {
              await refreshMissions(id);
            }}
            onNavigate={setActivePage}
          />
        )}
        {activePage === "reports" && (
          <ReportsPage report={report} onNavigate={setActivePage} />
        )}
      </main>
    </div>
  );
}

export default App;
