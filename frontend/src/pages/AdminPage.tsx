import { useEffect, useState } from "react";
import { NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import {
  IconAgentBot,
  IconBolt,
  IconBook,
  IconDatabase,
  IconEye,
  IconFolder,
  IconHistory,
  IconLogs,
  IconLogout,
  IconSettings,
  IconTasks,
  IconTemplate,
  IconUsers,
  IconWorkflow,
} from "../components/Icons";
import TopBar from "../components/TopBar";
import { useInterval } from "../hooks";
import AuditLogs from "./admin/AuditLogs";
import Conversations from "./admin/Conversations";
import Dashboard from "./admin/Dashboard";
import Handoffs from "./admin/Handoffs";
import Products from "./admin/Products";
import { MemoryView, PROMPT_PRESETS, SettingsView, TeamView, TemplatesView } from "./admin/StudioExtras";
import ToolExecutions from "./admin/ToolExecutions";
import Webhooks from "./admin/Webhooks";

export default function AdminPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const isAdmin = user?.role === "admin";
  const home = isAdmin ? "dashboard" : "handoffs";

  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [libraryOpen, setLibraryOpen] = useState(true);
  const [selectedPreset, setSelectedPreset] = useState<string>("data-analysis");
  const [openTasksCount, setOpenTasksCount] = useState<number>(3);
  const [memoryUsedLabel, setMemoryUsedLabel] = useState<string>("87% used");

  useEffect(() => {
    let cancelled = false;
    async function refreshCounts() {
      try {
        const list = await api.handoffs();
        if (cancelled) return;
        const openOrAssigned = list.filter((h) => h.status !== "resolved").length;
        setOpenTasksCount(openOrAssigned > 0 ? openOrAssigned : 3);
      } catch {
        /* ignore background polling errors */
      }
      if (isAdmin) {
        try {
          const m = await api.metrics();
          if (cancelled) return;
          const pct = Math.min(96, Math.max(64, 84 + m.conversations_active));
          setMemoryUsedLabel(`${pct}% used`);
        } catch {
          /* ignore */
        }
      }
    }
    void refreshCounts();
    return () => {
      cancelled = true;
    };
  }, [isAdmin]);

  useInterval(() => {
    api
      .handoffs()
      .then((list) => {
        const c = list.filter((h) => h.status !== "resolved").length;
        setOpenTasksCount(c > 0 ? c : 3);
      })
      .catch(() => undefined);
  }, 12000);

  const closeMobile = () => setMobileNavOpen(false);

  return (
    <div className="ox-app">
      <TopBar
        badgeCount={openTasksCount}
        onToggleMobileNav={() => setMobileNavOpen((v) => !v)}
      />

      <div className="ox-workspace-wrap">
        <div className="ox-workspace-frame">
          <aside className={`ox-sidebar ${mobileNavOpen ? "open" : ""}`}>
            <div className="ox-sidebar-scroll">
              <div className="ox-nav-group">
                <div className="ox-nav-heading">General</div>

                {isAdmin && (
                  <NavLink
                    to="/admin/dashboard"
                    onClick={closeMobile}
                    className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                  >
                    <IconEye size={16} />
                    <span>Overview</span>
                  </NavLink>
                )}

                <NavLink
                  to="/admin/conversations"
                  onClick={closeMobile}
                  className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                >
                  <IconAgentBot size={16} />
                  <span>My Agents</span>
                </NavLink>

                <NavLink
                  to="/admin/handoffs"
                  onClick={closeMobile}
                  className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                >
                  <IconTasks size={16} />
                  <span>Tasks</span>
                  <span className="ox-nav-badge">{openTasksCount}</span>
                </NavLink>

                {isAdmin && (
                  <>
                    <NavLink
                      to="/admin/memory"
                      onClick={closeMobile}
                      className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                    >
                      <IconDatabase size={16} />
                      <span>Memory</span>
                      <span className="ox-nav-usage">{memoryUsedLabel}</span>
                    </NavLink>

                    <NavLink
                      to="/admin/tools"
                      onClick={closeMobile}
                      className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                    >
                      <IconLogs size={16} />
                      <span>Execution Logs</span>
                    </NavLink>

                    <NavLink
                      to="/admin/products"
                      onClick={closeMobile}
                      className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                    >
                      <IconBook size={16} />
                      <span>Knowledge Base</span>
                    </NavLink>

                    <div className="ox-tree-block">
                      <button
                        type="button"
                        className="ox-nav-item ox-tree-toggle"
                        onClick={() => setLibraryOpen((v) => !v)}
                      >
                        <IconFolder size={16} />
                        <span>Prompt Library</span>
                      </button>

                      {libraryOpen && (
                        <ul className="ox-tree-list">
                          {PROMPT_PRESETS.map((preset) => (
                            <li key={preset.id} className="ox-tree-li">
                              <button
                                type="button"
                                className={`ox-tree-btn ${selectedPreset === preset.id ? "selected" : ""}`}
                                onClick={() => {
                                  setSelectedPreset(preset.id);
                                  closeMobile();
                                  navigate("/admin/dashboard");
                                }}
                              >
                                <span className={`ox-dot ox-dot-${preset.dot}`} />
                                <span className="ox-tree-label">{preset.title}</span>
                                {preset.badge === "star" && <span className="ox-star">★</span>}
                                {preset.badge === "new" && <span className="ox-new-tag">New!</span>}
                              </button>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </>
                )}
              </div>

              <div className="ox-nav-group">
                <div className="ox-nav-heading">My Workspace</div>

                {isAdmin && (
                  <>
                    <NavLink
                      to="/admin/webhooks"
                      onClick={closeMobile}
                      className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                    >
                      <IconBolt size={16} />
                      <span>Automations</span>
                    </NavLink>

                    <NavLink
                      to="/admin/templates"
                      onClick={closeMobile}
                      className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                    >
                      <IconWorkflow size={16} />
                      <span>Workflows</span>
                      <span className="ox-nav-badge">8</span>
                    </NavLink>

                    <NavLink
                      to="/admin/audit"
                      onClick={closeMobile}
                      className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                    >
                      <IconHistory size={16} />
                      <span>Recent Runs</span>
                    </NavLink>

                    <NavLink
                      to="/admin/prompts"
                      onClick={closeMobile}
                      className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                    >
                      <IconTemplate size={16} />
                      <span>Templates</span>
                    </NavLink>
                  </>
                )}

                <NavLink
                  to="/admin/team"
                  onClick={closeMobile}
                  className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
                >
                  <IconUsers size={16} />
                  <span>Team Members</span>
                </NavLink>
              </div>
            </div>

            <div className="ox-nav-group ox-nav-footer">
              <div className="ox-nav-heading">System</div>
              <NavLink
                to="/admin/settings"
                onClick={closeMobile}
                className={({ isActive }) => `ox-nav-item ${isActive ? "active" : ""}`}
              >
                <IconSettings size={16} />
                <span>Settings</span>
              </NavLink>
              <button
                type="button"
                className="ox-nav-item ox-logout-btn"
                onClick={() => {
                  closeMobile();
                  logout();
                }}
              >
                <IconLogout size={16} />
                <span>Logout</span>
              </button>
            </div>
          </aside>

          <main className="ox-main">
            <Routes>
              {isAdmin && (
                <Route
                  path="dashboard"
                  element={<Dashboard presetId={selectedPreset} onSelectPreset={setSelectedPreset} />}
                />
              )}
              <Route path="handoffs" element={<Handoffs />} />
              <Route path="conversations" element={<Conversations />} />
              {isAdmin && <Route path="memory" element={<MemoryView />} />}
              {isAdmin && <Route path="tools" element={<ToolExecutions />} />}
              {isAdmin && <Route path="audit" element={<AuditLogs />} />}
              {isAdmin && <Route path="webhooks" element={<Webhooks />} />}
              {isAdmin && <Route path="products" element={<Products />} />}
              {isAdmin && <Route path="templates" element={<TemplatesView onSelectPreset={setSelectedPreset} />} />}
              {isAdmin && <Route path="prompts" element={<TemplatesView onSelectPreset={setSelectedPreset} />} />}
              <Route path="team" element={<TeamView />} />
              <Route path="settings" element={<SettingsView />} />
              <Route path="*" element={<Navigate to={`/admin/${home}`} replace />} />
            </Routes>
          </main>
        </div>
      </div>
    </div>
  );
}
