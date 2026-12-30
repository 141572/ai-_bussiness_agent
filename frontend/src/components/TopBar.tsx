import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import {
  IconAiKnot,
  IconBell,
  IconCalendar,
  IconDiamondGrid,
  IconHubTree,
  IconLogout,
  IconSparkAsterisk,
  IconTimelineBars,
  OrchestrixLogo,
} from "./Icons";

interface TopBarProps {
  subtitle?: string;
  badgeCount?: number;
  onToggleMobileNav?: () => void;
}

export default function TopBar({ subtitle, badgeCount = 3, onToggleMobileNav }: TopBarProps) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [dateRange, setDateRange] = useState<"Today" | "Last 7d" | "This Month">("Today");

  const isCustomer = user?.role === "customer";
  const isAdmin = user?.role === "admin";
  const path = location.pathname;

  const todayLabel = new Date().toLocaleDateString("en-US", { month: "short", day: "numeric" });

  const navCircles = isCustomer
    ? [
        { id: "chat", title: "AI Assistant", icon: <IconAiKnot size={19} />, to: "/chat", active: true },
      ]
    : [
        {
          id: "overview",
          title: "Overview & Workflow",
          icon: <IconTimelineBars size={18} />,
          to: isAdmin ? "/admin/dashboard" : "/admin/handoffs",
          active: path.includes("/dashboard") || path === "/admin",
        },
        {
          id: "catalog",
          title: "Knowledge Base & Products",
          icon: <IconDiamondGrid size={18} />,
          to: isAdmin ? "/admin/products" : "/admin/conversations",
          active: path.includes("/products"),
        },
        {
          id: "handoffs",
          title: "Review Queue & Handoffs",
          icon: <IconHubTree size={18} />,
          to: "/admin/handoffs",
          active: path.includes("/handoffs"),
          badge: badgeCount > 0 ? badgeCount : undefined,
        },
        {
          id: "agents",
          title: "My Agents & Conversations",
          icon: <IconAiKnot size={19} />,
          to: "/admin/conversations",
          active: path.includes("/conversations") || path.includes("/tools"),
        },
        {
          id: "automations",
          title: "Automations & Webhooks",
          icon: <IconSparkAsterisk size={18} />,
          to: isAdmin ? "/admin/webhooks" : "/admin/conversations",
          active: path.includes("/webhooks") || path.includes("/audit"),
        },
      ];

  const initials = (user?.display_name || user?.email || "OR")
    .split(/\s+/)
    .map((s) => s[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  function cycleDate() {
    setDateRange((prev) => (prev === "Today" ? "Last 7d" : prev === "Last 7d" ? "This Month" : "Today"));
  }

  return (
    <header className="ox-topbar">
      <div className="ox-topbar-left">
        {onToggleMobileNav && (
          <button className="ox-icon-circle only-mobile" onClick={onToggleMobileNav} aria-label="Toggle menu">
            ☰
          </button>
        )}
        <button
          type="button"
          className="ox-brand"
          onClick={() => navigate(isCustomer ? "/chat" : isAdmin ? "/admin/dashboard" : "/admin/handoffs")}
        >
          <OrchestrixLogo size={28} />
          <span className="ox-brand-name">Orchestrix</span>
          {subtitle && <span className="ox-brand-tag">{subtitle}</span>}
        </button>
      </div>

      <nav className="ox-topbar-center" aria-label="Quick workspace switcher">
        {navCircles.map((item) => (
          <div key={item.id} className="ox-circle-wrap">
            <button
              type="button"
              title={item.title}
              className={`ox-nav-circle ${item.active ? "active" : ""}`}
              onClick={() => navigate(item.to)}
            >
              {item.icon}
              {item.badge !== undefined && <span className="ox-circle-badge">{item.badge}</span>}
            </button>
            {item.active && <span className="ox-circle-dot" />}
          </div>
        ))}
      </nav>

      {user && (
        <div className="ox-topbar-right">
          <button
            type="button"
            className="ox-icon-circle"
            title="Review Queue & Alerts"
            onClick={() => navigate(isCustomer ? "/chat" : "/admin/handoffs")}
          >
            <IconBell size={17} />
            {badgeCount > 0 && <span className="ox-bell-dot" />}
          </button>

          <button type="button" className="ox-date-pill" onClick={cycleDate} title="Switch time window">
            <IconCalendar size={14} />
            <span>{dateRange === "Today" ? todayLabel : dateRange}</span>
            <span className="ox-chevron">▾</span>
          </button>

          <div className="ox-profile-menu">
            <button
              type="button"
              className="ox-avatar-btn"
              onClick={() => setMenuOpen((v) => !v)}
              title={`${user.display_name} (${user.role})`}
            >
              <span className="ox-avatar">{initials}</span>
            </button>
            {menuOpen && (
              <div className="ox-dropdown" onMouseLeave={() => setMenuOpen(false)}>
                <div className="ox-dropdown-head">
                  <div className="strong">{user.display_name}</div>
                  <div className="muted tiny">{user.email}</div>
                  <span className={`role-badge role-${user.role} top-gap-xs`}>{user.role}</span>
                </div>
                <button
                  type="button"
                  className="ox-dropdown-item"
                  onClick={() => {
                    setMenuOpen(false);
                    logout();
                  }}
                >
                  <IconLogout size={15} />
                  <span>Keluar (Logout)</span>
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </header>
  );
}
