import React, { useEffect, useMemo, useState } from "react";
import ThemeSwitcher from "./components/ThemeSwitcher";
import Receipt, { downloadCompactReceiptPng } from "./components/Receipt";
import SnowBackground from "./components/SnowBackground";
import GuideCharacter from "./components/GuideCharacter";

const THEME_STORAGE_KEY = "ai_receipt_theme";

const NAV_ITEMS = [
  { id: "overview", label: "Overview" },
  { id: "carbon", label: "Carbon Footprint" },
  { id: "receipts", label: "Receipts" },
  { id: "optimisation", label: "Optimisation" },
  { id: "organisation", label: "Organisation" },
  { id: "devices", label: "Devices" },
  { id: "members", label: "Members" },
  { id: "configuration", label: "Configuration" },
];

function safeText(val, fallback = "") {
  if (val === null || val === undefined) return fallback;
  if (
    typeof val === "string" ||
    typeof val === "number" ||
    typeof val === "boolean"
  ) {
    return String(val);
  }
  if (Array.isArray(val)) {
    return (
      val
        .map((item) => safeText(item, ""))
        .filter(Boolean)
        .join(", ") || fallback
    );
  }
  if (typeof val === "object") {
    return (
      safeText(val.name, "") ||
      safeText(val.title, "") ||
      safeText(val.label, "") ||
      safeText(val.email, "") ||
      safeText(val.id, "") ||
      fallback
    );
  }
  return fallback;
}

function safeNum(val, fallback = 0) {
  if (typeof val === "number" && Number.isFinite(val)) return val;
  if (typeof val === "string" && val.trim() !== "") {
    const n = Number(val);
    if (Number.isFinite(n)) return n;
  }
  return fallback;
}

function parseRecordDate(rec) {
  const raw =
    rec?.timestamp ||
    rec?.created_at ||
    rec?.time ||
    rec?.date ||
    rec?.start_time ||
    rec?.at;
  if (!raw) return null;
  const d = new Date(raw);
  return Number.isNaN(d.getTime()) ? null : d;
}

function getSystemTheme() {
  if (typeof window === "undefined" || !window.matchMedia) return "light";
  return window.matchMedia("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

function getInitialThemeMode() {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "light" || saved === "dark" || saved === "system") {
      return saved;
    }
  } catch {
    // ignore storage errors
  }
  return "light";
}

function getStoredToken() {
  return (
    sessionStorage.getItem("receipt_token") ||
    localStorage.getItem("receipt_token") ||
    ""
  );
}

export default function App() {
  const [themeMode, setThemeMode] = useState(getInitialThemeMode);
  const [resolvedTheme, setResolvedTheme] = useState(() =>
    themeMode === "system" ? getSystemTheme() : themeMode
  );

  const [token, setToken] = useState(getStoredToken);
  const [authMode, setAuthMode] = useState("login");
  const [nameInput, setNameInput] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [orgInput, setOrgInput] = useState("");
  const [inviteCode, setInviteCode] = useState("");
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);

  const [activeTab, setActiveTab] = useState("overview");
  const [bgEffect, setBgEffect] = useState("aurora-snow");
  const [carbonSubTab, setCarbonSubTab] = useState("dashboard");
  const [activitySearch, setActivitySearch] = useState("");
  const [activityModelFilter, setActivityModelFilter] = useState("All");
  const [reportPeriod, setReportPeriod] = useState("daily");

  const [department, setDepartment] = useState("All");
  const [team, setTeam] = useState("All");
  const [memberFilter, setMemberFilter] = useState("All");

  const [meData, setMeData] = useState(null);
  const [dashboard, setDashboard] = useState(null);
  const [members, setMembers] = useState([]);
  const [devices, setDevices] = useState([]);
  const [settings, setSettings] = useState(null);
  const [healthOk, setHealthOk] = useState(true);
  const [selectedReceipt, setSelectedReceipt] = useState(null);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("Member");
  const [inviteStatus, setInviteStatus] = useState("");

  useEffect(() => {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, themeMode);
    } catch {
      // ignore storage errors
    }

    const applyResolved = (mode) => {
      const next = mode === "system" ? getSystemTheme() : mode;
      setResolvedTheme(next);
      document.documentElement.setAttribute("data-theme", next);
      document.documentElement.style.colorScheme = next;
    };

    applyResolved(themeMode);

    if (themeMode !== "system" || !window.matchMedia) return undefined;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const listener = () => applyResolved("system");
    mq.addEventListener("change", listener);
    return () => mq.removeEventListener("change", listener);
  }, [themeMode]);

  useEffect(() => {
    if (!token) return undefined;
    const headers = { Authorization: `Bearer ${token}` };

    const fetchWorkspaceData = () => {
      fetch("/api/health")
        .then((r) => setHealthOk(r.ok))
        .catch(() => setHealthOk(false));

      fetch("/api/me", { headers })
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          if (data && typeof data === "object") setMeData(data);
        })
        .catch(() => {});

      const params = new URLSearchParams();
      if (department !== "All") params.set("department", department);
      if (team !== "All") params.set("team", team);
      if (memberFilter !== "All") params.set("member", memberFilter);

      const qs = params.toString();
      fetch(qs ? `/api/dashboard?${qs}` : "/api/dashboard", { headers })
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          if (data && typeof data === "object") {
            setDashboard(data);
          }
        })
        .catch(() => {});

      fetch("/api/members", { headers })
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          const list = Array.isArray(data)
            ? data
            : Array.isArray(data?.members)
            ? data.members
            : [];
          setMembers(list);
        })
        .catch(() => {});

      fetch("/api/devices", { headers })
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          const list = Array.isArray(data)
            ? data
            : Array.isArray(data?.devices)
            ? data.devices
            : [];
          setDevices(list);
        })
        .catch(() => {});

      fetch("/api/settings", { headers })
        .then((r) => (r.ok ? r.json() : null))
        .then((data) => {
          if (data && typeof data === "object") setSettings(data);
        })
        .catch(() => {});
    };

    fetchWorkspaceData();
    const intervalId = window.setInterval(fetchWorkspaceData, 5000);
    return () => window.clearInterval(intervalId);
  }, [token, department, team, memberFilter]);

  const handleAuthSubmit = async (e) => {
    e.preventDefault();
    setAuthError("");
    setAuthLoading(true);

    const isRegisterFlow = authMode === "register" || authMode === "invite";
    const endpoint = isRegisterFlow ? "/api/register" : "/api/login";

    const payload =
      authMode === "register"
        ? {
            email,
            password,
            name: nameInput.trim(),
            organisation: orgInput.trim(),
          }
        : authMode === "invite"
        ? {
            email,
            password,
            name: nameInput.trim(),
            invite: inviteCode.trim(),
          }
        : {
            email,
            password,
          };

    try {
      const res = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const detail =
          typeof data.detail === "string"
            ? data.detail
            : Array.isArray(data.detail)
            ? data.detail
                .map((d) => d.msg || JSON.stringify(d))
                .join("; ")
            : safeText(data.message, "Authentication failed");
        setAuthError(detail);
        setAuthLoading(false);
        return;
      }
      const nextToken = safeText(data.token || data.access_token, "");
      if (nextToken) {
        sessionStorage.setItem("receipt_token", nextToken);
        localStorage.setItem("receipt_token", nextToken);
        setToken(nextToken);
      }
      if (data && typeof data === "object") setMeData(data);
    } catch {
      setAuthError("Could not reach backend server");
    } finally {
      setAuthLoading(false);
    }
  };

  const handleLogout = async () => {
    try {
      await fetch("/api/logout", {
        method: "POST",
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
    } catch {
      // ignore
    }
    sessionStorage.removeItem("receipt_token");
    localStorage.removeItem("receipt_token");
    localStorage.removeItem("ai_receipt_session");
    setToken("");
    setMeData(null);
    setDashboard(null);
  };

  const orgName =
    safeText(meData?.organisation, "") ||
    safeText(meData?.org?.name, "") ||
    safeText(meData?.org_name, "") ||
    safeText(dashboard?.org_name, "") ||
    safeText(dashboard?.organisation, "") ||
    "DT Labs";

  const userName =
    safeText(meData?.user?.name, "") ||
    safeText(meData?.name, "") ||
    safeText(meData?.user?.email, "") ||
    safeText(meData?.email, "") ||
    "RIYA";

  const userEmail =
    safeText(meData?.user?.email, "") || safeText(meData?.email, "");

  const deptLabel = safeText(meData?.user?.department || meData?.department, "");
  const roleLabel = safeText(meData?.user?.role || meData?.role, "");
  const userSubtitle =
    deptLabel && roleLabel
      ? `${deptLabel} / ${roleLabel}`
      : deptLabel || roleLabel || "Administration / admin";

  const receipts = useMemo(() => {
    if (Array.isArray(dashboard?.receipts)) return dashboard.receipts;
    if (Array.isArray(dashboard?.events)) return dashboard.events;
    return [];
  }, [dashboard]);

  const gridFactorGPerKwh = useMemo(() => {
    const raw = safeNum(settings?.grid_factor, 0.475);
    return raw > 10 ? raw : raw * 1000;
  }, [settings]);

  const enrichRecord = useMemo(() => {
    return (r, idx = 0) => {
      const tok =
        r?.tokens != null && safeNum(r.tokens, 0) > 0
          ? safeNum(r.tokens, 0)
          : safeNum(r?.input_tokens, 0) + safeNum(r?.output_tokens, 0);

      const rawKwh = safeNum(r?.electricity_kwh, 0);
      const kwh = rawKwh > 0 ? rawKwh : tok * 0.0000004;

      const rawCarbonG =
        r?.carbon_g != null && safeNum(r.carbon_g, 0) > 0
          ? safeNum(r.carbon_g, 0)
          : safeNum(r?.carbon_kg, 0) * 1000;
      const carbonG = rawCarbonG > 0 ? rawCarbonG : kwh * gridFactorGPerKwh;

      const rawCost = safeNum(r?.cost, 0);
      const cost = rawCost > 0 ? rawCost : tok * 0.0000015;

      return {
        ...r,
        id: safeText(r?.id, `op-${idx + 1}`),
        model: safeText(r?.model, "unknown"),
        tokens: tok,
        electricity_kwh: kwh,
        carbon_g: carbonG,
        carbon_kg: carbonG / 1000,
        cost,
      };
    };
  }, [gridFactorGPerKwh]);

  const enrichedReceipts = useMemo(
    () => receipts.map((r, idx) => enrichRecord(r, idx)),
    [receipts, enrichRecord]
  );

  const activeReceipt = useMemo(() => {
    if (selectedReceipt) {
      const freshMatch = enrichedReceipts.find(
        (r) => r.id === selectedReceipt.id
      );
      return freshMatch || enrichRecord(selectedReceipt);
    }
    const latestWithTokens = enrichedReceipts.find((r) => r.tokens > 0);
    return latestWithTokens || enrichedReceipts[0] || null;
  }, [selectedReceipt, enrichedReceipts, enrichRecord]);

  const stats = useMemo(() => {
    const s =
      dashboard?.summary && typeof dashboard.summary === "object"
        ? dashboard.summary
        : dashboard?.totals && typeof dashboard.totals === "object"
        ? dashboard.totals
        : {};

    const calls = safeNum(s.model_calls ?? s.calls, enrichedReceipts.length);
    const summedTokens = enrichedReceipts.reduce((a, b) => a + b.tokens, 0);
    const tokens = Math.max(
      safeNum(s.reported_tokens ?? s.tokens, 0),
      summedTokens
    );

    const summedBill = enrichedReceipts.reduce((a, b) => a + b.cost, 0);
    const rawBill = safeNum(s.estimated_bill ?? s.total_cost ?? s.cost, 0);
    const bill = rawBill > 0 ? rawBill : summedBill;

    const summedEnergy = enrichedReceipts.reduce(
      (a, b) => a + b.electricity_kwh,
      0
    );
    const rawEnergy = safeNum(s.electricity_kwh ?? s.energy_kwh, 0);
    const energy =
      rawEnergy > 0
        ? rawEnergy
        : summedEnergy > 0
        ? summedEnergy
        : tokens * 0.0000004;

    const summedCarbonG = enrichedReceipts.reduce((a, b) => a + b.carbon_g, 0);
    const rawCarbonG =
      s.carbon_g != null && safeNum(s.carbon_g, 0) > 0
        ? safeNum(s.carbon_g, 0)
        : safeNum(s.carbon_kg, 0) * 1000;
    const carbonG =
      rawCarbonG > 0
        ? rawCarbonG
        : summedCarbonG > 0
        ? summedCarbonG
        : energy * gridFactorGPerKwh;

    const toolCalls = safeNum(s.agent_tool_calls ?? s.tool_calls, 0);
    const failedCalls = safeNum(s.failed_model_calls ?? s.failed_calls, 0);
    const budget = s.monthly_budget ?? s.budget ?? null;
    const forecast = safeNum(s.forecast_cost ?? s.forecast, bill * 4);

    return {
      calls,
      tokens,
      bill,
      carbonG,
      toolCalls,
      failedCalls,
      budget,
      forecast,
      energy,
    };
  }, [dashboard, enrichedReceipts, gridFactorGPerKwh]);

  const carbonData = useMemo(() => {
    const allNormalized = enrichedReceipts.map((r) => {
      const model = r.model;
      const isHeavyModel =
        !model.toLowerCase().includes("flash") &&
        !model.toLowerCase().includes("mini") &&
        !model.toLowerCase().includes("haiku");
      const savingsFactor = isHeavyModel ? 0.55 : 0.15;
      const potentialSavingsG = r.carbon_g * savingsFactor;
      const potentialSavingsUsd = r.cost * savingsFactor;

      return {
        raw: r,
        id: r.id,
        model,
        tokens: r.tokens,
        energyKwh: r.electricity_kwh,
        carbonG: r.carbon_g,
        cost: r.cost,
        source: safeText(
          r?.source || r?.integration || r?.tool,
          "VS Code Copilot / OTLP"
        ),
        operation: safeText(
          r?.action || r?.operation || r?.span_name,
          "AI Inference Call"
        ),
        date: parseRecordDate(r),
        owner: safeText(
          r?.user_email || r?.member_email || r?.user || r?.member,
          ""
        ),
        potentialSavingsG,
        potentialSavingsUsd,
      };
    });

    const personalRecords = allNormalized.filter((item) => {
      if (!item.owner) return true;
      const o = item.owner.toLowerCase();
      return (
        (userEmail && o.includes(userEmail.toLowerCase())) ||
        (userName && o.includes(userName.toLowerCase()))
      );
    });

    const userItems =
      personalRecords.length > 0 ? personalRecords : allNormalized;

    const userCarbonG = userItems.reduce((acc, i) => acc + i.carbonG, 0);
    const userEnergyKwh = userItems.reduce((acc, i) => acc + i.energyKwh, 0);
    const userTokens = userItems.reduce((acc, i) => acc + i.tokens, 0);
    const optimisationSavingsG = userItems.reduce(
      (acc, i) => acc + i.potentialSavingsG,
      0
    );
    const optimisationSavingsUsd = userItems.reduce(
      (acc, i) => acc + i.potentialSavingsUsd,
      0
    );

    const orgTotalCarbonG = Math.max(
      userCarbonG,
      allNormalized.reduce((acc, i) => acc + i.carbonG, 0),
      stats.carbonG
    );

    const orgContributionPct =
      orgTotalCarbonG > 0
        ? Math.min(100, (userCarbonG / orgTotalCarbonG) * 100)
        : userItems.length > 0
        ? 100
        : 0;

    const modelMap = new Map();
    userItems.forEach((item) => {
      const prev = modelMap.get(item.model) || {
        model: item.model,
        calls: 0,
        tokens: 0,
        carbonG: 0,
        energyKwh: 0,
      };
      prev.calls += 1;
      prev.tokens += item.tokens;
      prev.carbonG += item.carbonG;
      prev.energyKwh += item.energyKwh;
      modelMap.set(item.model, prev);
    });
    const byModel = Array.from(modelMap.values()).sort(
      (a, b) => b.carbonG - a.carbonG
    );

    const trendMap = new Map();
    userItems.forEach((item, idx) => {
      const label = item.date
        ? item.date.toLocaleDateString(undefined, {
            month: "short",
            day: "numeric",
          })
        : `Call #${idx + 1}`;
      const prev = trendMap.get(label) || {
        label,
        carbonG: 0,
        energyKwh: 0,
        calls: 0,
      };
      prev.carbonG += item.carbonG;
      prev.energyKwh += item.energyKwh;
      prev.calls += 1;
      trendMap.set(label, prev);
    });
    const trendPoints = Array.from(trendMap.values()).slice(-10);

    return {
      userItems,
      userCarbonG,
      userEnergyKwh,
      userTokens,
      optimisationSavingsG,
      optimisationSavingsUsd,
      orgTotalCarbonG,
      orgContributionPct,
      byModel,
      trendPoints,
    };
  }, [enrichedReceipts, userEmail, userName, stats.carbonG]);

  const departmentsList = useMemo(() => {
    const set = new Set(["All"]);
    members.forEach((m) => {
      const v = safeText(m?.department, "");
      if (v) set.add(v);
    });
    enrichedReceipts.forEach((r) => {
      const v = safeText(r?.department, "");
      if (v) set.add(v);
    });
    return Array.from(set);
  }, [members, enrichedReceipts]);

  const teamsList = useMemo(() => {
    const set = new Set(["All"]);
    members.forEach((m) => {
      const v = safeText(m?.team, "");
      if (v) set.add(v);
    });
    enrichedReceipts.forEach((r) => {
      const v = safeText(r?.team, "");
      if (v) set.add(v);
    });
    return Array.from(set);
  }, [members, enrichedReceipts]);

  const membersList = useMemo(() => {
    const set = new Set(["All"]);
    members.forEach((m) => {
      const v = safeText(m?.name || m?.email, "");
      if (v) set.add(v);
    });
    return Array.from(set);
  }, [members]);

  const handleCreateInvite = async (e) => {
    e.preventDefault();
    setInviteStatus("");
    try {
      const res = await fetch("/api/invitations", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          email: inviteEmail,
          department: "Administration",
          team: "Core",
          role: inviteRole,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setInviteStatus(safeText(data.detail, "Could not create invitation"));
        return;
      }
      const code = safeText(data.invite || data.code || data.token, "");
      setInviteStatus(code ? `Invite created: ${code}` : "Invite created");
      setInviteEmail("");
    } catch {
      setInviteStatus("Network error creating invitation");
    }
  };

  if (!token) {
    const isRegisterFlow = authMode === "register" || authMode === "invite";
    return (
      <>
        <SnowBackground resolvedTheme={resolvedTheme} effectMode={bgEffect} />
        <div
          style={{
            position: "relative",
            zIndex: 1,
            minHeight: "100vh",
            display: "grid",
            placeItems: "center",
            padding: "1.5rem",
          }}
        >
          <div
            className="frost-card snow-rim"
            style={{ width: "100%", maxWidth: "430px", padding: "1.75rem" }}
          >
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.75rem",
                marginBottom: "1rem",
              }}
            >
              <div className="brand-header" style={{ padding: 0 }}>
                <div className="brand-badge">R</div>
                <div>
                  <div className="brand-title">AI Receipt</div>
                  <div className="brand-sub">Welcome back</div>
                </div>
              </div>
              <ThemeSwitcher themeMode={themeMode} setThemeMode={setThemeMode} />
            </div>

            <div
              style={{
                display: "flex",
                gap: "0.4rem",
                flexWrap: "wrap",
                marginBottom: "1.15rem",
              }}
            >
              <button
                type="button"
                className={authMode === "login" ? "btn-ice" : "btn-ghost"}
                onClick={() => {
                  setAuthMode("login");
                  setAuthError("");
                }}
              >
                Sign in
              </button>
              <button
                type="button"
                className={authMode === "register" ? "btn-ice" : "btn-ghost"}
                onClick={() => {
                  setAuthMode("register");
                  setAuthError("");
                }}
              >
                New organisation
              </button>
              <button
                type="button"
                className={authMode === "invite" ? "btn-ice" : "btn-ghost"}
                onClick={() => {
                  setAuthMode("invite");
                  setAuthError("");
                }}
              >
                Join with invite
              </button>
            </div>

            <form
              onSubmit={handleAuthSubmit}
              style={{ display: "flex", flexDirection: "column", gap: "0.85rem" }}
            >
              {isRegisterFlow && (
                <label
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.3rem",
                    fontSize: "0.82rem",
                  }}
                >
                  <span>Your name</span>
                  <input
                    className="frost-input"
                    value={nameInput}
                    onChange={(e) => setNameInput(e.target.value)}
                    required
                  />
                </label>
              )}

              {authMode === "register" && (
                <label
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.3rem",
                    fontSize: "0.82rem",
                  }}
                >
                  <span>Organisation name</span>
                  <input
                    className="frost-input"
                    value={orgInput}
                    onChange={(e) => setOrgInput(e.target.value)}
                    required
                  />
                </label>
              )}

              {authMode === "invite" && (
                <label
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    gap: "0.3rem",
                    fontSize: "0.82rem",
                  }}
                >
                  <span>Invite code</span>
                  <input
                    className="frost-input"
                    value={inviteCode}
                    onChange={(e) => setInviteCode(e.target.value)}
                    required
                  />
                </label>
              )}

              <label
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.3rem",
                  fontSize: "0.82rem",
                }}
              >
                <span>Email</span>
                <input
                  type="email"
                  className="frost-input"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </label>

              <label
                style={{
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.3rem",
                  fontSize: "0.82rem",
                }}
              >
                <span>Password (3+ characters for new accounts)</span>
                <input
                  type="password"
                  className="frost-input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </label>

              {authError && (
                <div style={{ color: "#dc2626", fontSize: "0.82rem" }}>
                  {authError}
                </div>
              )}

              <button
                type="submit"
                className="btn-ice"
                disabled={authLoading}
                style={{ marginTop: "0.25rem", width: "100%" }}
              >
                {authLoading
                  ? "Submitting..."
                  : authMode === "login"
                  ? "Sign in"
                  : "Create account"}
              </button>
            </form>
          </div>
        </div>
      </>
    );
  }

  const renderFilterBar = () => (
    <div className="filter-row">
      <div className="filter-field">
        <label>Department</label>
        <select
          className="frost-select"
          value={department}
          onChange={(e) => setDepartment(e.target.value)}
        >
          {departmentsList.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
      </div>
      <div className="filter-field">
        <label>Team</label>
        <select
          className="frost-select"
          value={team}
          onChange={(e) => setTeam(e.target.value)}
        >
          {teamsList.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </div>
      <div className="filter-field">
        <label>Member</label>
        <select
          className="frost-select"
          value={memberFilter}
          onChange={(e) => setMemberFilter(e.target.value)}
        >
          {membersList.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      </div>
      <button
        type="button"
        className="btn-ghost"
        onClick={() => {
          setDepartment("All");
          setTeam("All");
          setMemberFilter("All");
        }}
      >
        Clear filters
      </button>
    </div>
  );

  const renderOverview = () => (
    <>
      {renderFilterBar()}

      <div className="kpi-grid-6">
        <div className="frost-card">
          <div className="kpi-label">Model calls</div>
          <div className="kpi-value">{stats.calls}</div>
          <div className="kpi-sub">Reported usage records</div>
        </div>
        <div className="frost-card">
          <div className="kpi-label">Reported tokens</div>
          <div className="kpi-value">{stats.tokens.toLocaleString()}</div>
          <div className="kpi-sub">{stats.calls} complete calls</div>
        </div>
        <div className="frost-card">
          <div className="kpi-label">Estimated bill</div>
          <div className="kpi-value">${stats.bill.toFixed(6)}</div>
          <div className="kpi-sub">{stats.calls} priced calls</div>
        </div>
        <div className="frost-card">
          <div className="kpi-label">Carbon estimate</div>
          <div className="kpi-value">{stats.carbonG.toFixed(4)} g</div>
          <div className="kpi-sub">{stats.calls} calls estimated</div>
        </div>
        <div className="frost-card">
          <div className="kpi-label">Agent tool calls</div>
          <div className="kpi-value">{stats.toolCalls}</div>
          <div className="kpi-sub">Reported actions</div>
        </div>
        <div className="frost-card">
          <div className="kpi-label">Failed model calls</div>
          <div className="kpi-value">{stats.failedCalls}</div>
          <div className="kpi-sub">Reported failures</div>
        </div>
      </div>

      <div className="frost-card" style={{ marginBottom: "1.25rem" }}>
        <div style={{ fontWeight: 700, fontSize: "1.02rem" }}>Budget outlook</div>
        <div
          style={{
            fontSize: "0.82rem",
            color: "var(--text-secondary)",
            marginTop: "0.2rem",
          }}
        >
          Calendar-month run-rate forecast, not provider billing. Forecast requires all reported calls to have prices.
        </div>
        <div className="budget-grid-3">
          <div className="sub-stat-card">
            <div className="kpi-label">Budget</div>
            <div className="kpi-value">
              {stats.budget != null
                ? `$${safeNum(stats.budget, 0).toFixed(2)}`
                : "Unknown"}
            </div>
            <div className="kpi-sub">Monthly configuration</div>
          </div>
          <div className="sub-stat-card">
            <div className="kpi-label">Forecast</div>
            <div className="kpi-value">${stats.forecast.toFixed(6)}</div>
            <div className="kpi-sub">Estimated month end</div>
          </div>
          <div className="sub-stat-card">
            <div className="kpi-label">Energy</div>
            <div className="kpi-value">{stats.energy.toFixed(4)} kWh</div>
            <div className="kpi-sub">Captured telemetry estimate</div>
          </div>
        </div>
      </div>

      <div className="frost-card">
        <div
          style={{
            fontWeight: 700,
            fontSize: "1.02rem",
            marginBottom: "0.75rem",
          }}
        >
          Platform activity
        </div>
        {enrichedReceipts.length === 0 ? (
          <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
            No telemetry events recorded yet for this filter.
          </div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table className="frost-table">
              <thead>
                <tr>
                  <th>Receipt / Span</th>
                  <th>Model</th>
                  <th>Tokens</th>
                  <th>Energy</th>
                  <th>Carbon</th>
                  <th>Cost</th>
                </tr>
              </thead>
              <tbody>
                {enrichedReceipts.slice(0, 15).map((r, idx) => (
                  <tr
                    key={safeText(r?.id, `evt-${idx + 1}`)}
                    onClick={() => setSelectedReceipt(r)}
                    style={{ cursor: "pointer" }}
                  >
                    <td className="mono">{r.id.slice(0, 26)}</td>
                    <td>
                      <span className="badge-model mono">{r.model}</span>
                    </td>
                    <td className="mono">{r.tokens.toLocaleString()}</td>
                    <td className="mono">
                      {r.electricity_kwh.toFixed(4)} kWh
                    </td>
                    <td className="mono">{r.carbon_g.toFixed(4)} g</td>
                    <td className="mono">${r.cost.toFixed(6)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );

  const renderCarbonFootprint = () => {
    const modelFilterOptions = [
      "All",
      ...Array.from(new Set(carbonData.userItems.map((i) => i.model))),
    ];

    const filteredHistory = carbonData.userItems.filter((item) => {
      if (
        activityModelFilter !== "All" &&
        item.model !== activityModelFilter
      ) {
        return false;
      }
      if (!activitySearch.trim()) return true;
      const q = activitySearch.toLowerCase();
      return (
        item.id.toLowerCase().includes(q) ||
        item.model.toLowerCase().includes(q) ||
        item.operation.toLowerCase().includes(q) ||
        item.source.toLowerCase().includes(q)
      );
    });

    const now = new Date();
    const periodMs =
      reportPeriod === "daily"
        ? 24 * 60 * 60 * 1000
        : reportPeriod === "weekly"
        ? 7 * 24 * 60 * 60 * 1000
        : 30 * 24 * 60 * 60 * 1000;

    const reportItems = carbonData.userItems.filter((item) => {
      if (!item.date) return true;
      return now.getTime() - item.date.getTime() <= periodMs;
    });

    const reportTotalCarbonG = reportItems.reduce((a, b) => a + b.carbonG, 0);
    const reportTotalEnergyKwh = reportItems.reduce(
      (a, b) => a + b.energyKwh,
      0
    );
    const reportTotalTokens = reportItems.reduce((a, b) => a + b.tokens, 0);
    const reportTotalCost = reportItems.reduce((a, b) => a + b.cost, 0);

    const handleExportCsv = () => {
      const header = [
        "Report_Period",
        "User",
        "Organisation",
        "Activity_ID",
        "Source_Integration",
        "Operation",
        "Model",
        "Tokens",
        "Electricity_kWh",
        "Carbon_g_CO2e",
        "Estimated_Cost_USD",
      ];
      const rows = reportItems.map((item) => [
        reportPeriod,
        `"${userName.replace(/"/g, '""')}"`,
        `"${orgName.replace(/"/g, '""')}"`,
        `"${item.id}"`,
        `"${item.source}"`,
        `"${item.operation}"`,
        `"${item.model}"`,
        item.tokens,
        item.energyKwh.toFixed(6),
        item.carbonG.toFixed(6),
        item.cost.toFixed(6),
      ]);
      const csv = [header.join(","), ...rows.map((r) => r.join(","))].join("\n");
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `carbon-footprint-${reportPeriod}-report.csv`;
      a.click();
      URL.revokeObjectURL(url);
    };

    const handleExportJson = () => {
      const payload = {
        generated_at: new Date().toISOString(),
        period: reportPeriod,
        scope: "Captured integrations only",
        user: userName,
        organisation: orgName,
        summary: {
          captured_operations: reportItems.length,
          total_tokens: reportTotalTokens,
          electricity_kwh: Number(reportTotalEnergyKwh.toFixed(6)),
          carbon_g_co2e: Number(reportTotalCarbonG.toFixed(6)),
          organisation_share_percent: Number(
            carbonData.orgContributionPct.toFixed(2)
          ),
          estimated_cost_usd: Number(reportTotalCost.toFixed(6)),
        },
        activities: reportItems.map((i) => ({
          id: i.id,
          source: i.source,
          operation: i.operation,
          model: i.model,
          tokens: i.tokens,
          electricity_kwh: i.energyKwh,
          carbon_g_co2e: i.carbonG,
          cost_usd: i.cost,
        })),
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `carbon-footprint-${reportPeriod}-report.json`;
      a.click();
      URL.revokeObjectURL(url);
    };

    const maxTrendCarbon = Math.max(
      0.0001,
      ...carbonData.trendPoints.map((p) => p.carbonG)
    );
    const maxModelCarbon = Math.max(
      0.0001,
      ...carbonData.byModel.map((m) => m.carbonG)
    );

    return (
      <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "0.75rem",
          }}
        >
          <div
            className="subtab-bar"
            role="tablist"
            aria-label="Carbon Footprint sections"
          >
            <button
              type="button"
              role="tab"
              aria-selected={carbonSubTab === "dashboard"}
              className={`subtab-btn ${
                carbonSubTab === "dashboard" ? "active" : ""
              }`}
              onClick={() => setCarbonSubTab("dashboard")}
            >
              Dashboard
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={carbonSubTab === "history"}
              className={`subtab-btn ${
                carbonSubTab === "history" ? "active" : ""
              }`}
              onClick={() => setCarbonSubTab("history")}
            >
              Activity History
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={carbonSubTab === "reports"}
              className={`subtab-btn ${
                carbonSubTab === "reports" ? "active" : ""
              }`}
              onClick={() => setCarbonSubTab("reports")}
            >
              Reports
            </button>
          </div>

          <div className="scope-badge">
            Captured Integrations Only · {devices.length || 1} connected source
          </div>
        </div>

        <div className="frost-card scope-notice">
          <div style={{ fontSize: "0.82rem", color: "var(--text-secondary)" }}>
            <strong style={{ color: "var(--text-primary)" }}>
              Measurement Scope:
            </strong>{" "}
            This tracker measures environmental impact solely from AI operations
            captured via your connected integrations (such as VS Code Copilot
            hooks and OTLP telemetry collectors). External AI apps not connected
            to AI Receipt are excluded.
          </div>
        </div>

        {carbonSubTab === "dashboard" && (
          <>
            <div className="kpi-grid-4">
              <div className="frost-card carbon-accent-emerald">
                <div className="kpi-label">Captured Emissions</div>
                <div className="kpi-value">
                  {carbonData.userCarbonG.toFixed(4)} g
                </div>
                <div className="kpi-sub">
                  CO₂e across {carbonData.userItems.length} captured calls
                </div>
              </div>

              <div className="frost-card carbon-accent-cyan">
                <div className="kpi-label">Electricity Consumed</div>
                <div className="kpi-value">
                  {carbonData.userEnergyKwh.toFixed(4)} kWh
                </div>
                <div className="kpi-sub">
                  {carbonData.userTokens.toLocaleString()} captured tokens
                </div>
              </div>

              <div className="frost-card carbon-accent-violet">
                <div className="kpi-label">Your {orgName} Share</div>
                <div className="kpi-value">
                  {carbonData.orgContributionPct.toFixed(1)}%
                </div>
                <div className="kpi-sub">
                  Of {carbonData.orgTotalCarbonG.toFixed(4)} g org footprint
                </div>
              </div>

              <div className="frost-card carbon-accent-amber">
                <div className="kpi-label">Optimisation Savings</div>
                <div className="kpi-value">
                  -{carbonData.optimisationSavingsG.toFixed(4)} g
                </div>
                <div className="kpi-sub">
                  Est. CO₂e saved via compact routing
                </div>
              </div>
            </div>

            <div className="carbon-two-col">
              <div className="frost-card">
                <div
                  style={{
                    fontWeight: 700,
                    fontSize: "1.02rem",
                    marginBottom: "0.25rem",
                  }}
                >
                  Usage & Emissions Trend
                </div>
                <div
                  style={{
                    fontSize: "0.82rem",
                    color: "var(--text-secondary)",
                    marginBottom: "1rem",
                  }}
                >
                  Captured CO₂e trajectory across recent sessions
                </div>

                {carbonData.trendPoints.length === 0 ? (
                  <div
                    style={{
                      fontSize: "0.84rem",
                      color: "var(--text-secondary)",
                    }}
                  >
                    No captured telemetry points yet. Send a prompt through a
                    connected integration to populate trends.
                  </div>
                ) : (
                  <div className="trend-chart-wrap">
                    {carbonData.trendPoints.map((pt, idx) => {
                      const heightPct = Math.min(
                        100,
                        Math.max(12, (pt.carbonG / maxTrendCarbon) * 100)
                      );
                      return (
                        <div key={`${pt.label}-${idx}`} className="trend-col">
                          <div className="trend-val mono">
                            {pt.carbonG.toFixed(3)}g
                          </div>
                          <div className="trend-bar-shell">
                            <div
                              className="trend-bar"
                              style={{ height: `${heightPct}%` }}
                              title={`${pt.label}: ${pt.carbonG.toFixed(
                                4
                              )} g CO₂e (${pt.calls} calls)`}
                            />
                          </div>
                          <div className="trend-lbl">{pt.label}</div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="frost-card">
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    marginBottom: "0.25rem",
                  }}
                >
                  <div style={{ fontWeight: 700, fontSize: "1.02rem" }}>
                    Footprint by Connected Model
                  </div>
                  <span className="badge-model mono">
                    {carbonData.byModel.length} models
                  </span>
                </div>
                <div
                  style={{
                    fontSize: "0.82rem",
                    color: "var(--text-secondary)",
                    marginBottom: "1rem",
                  }}
                >
                  Individual contribution by model for {userName}
                </div>

                {carbonData.byModel.length === 0 ? (
                  <div
                    style={{
                      fontSize: "0.84rem",
                      color: "var(--text-secondary)",
                    }}
                  >
                    No model emissions recorded yet.
                  </div>
                ) : (
                  <div
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      gap: "0.7rem",
                    }}
                  >
                    {carbonData.byModel.map((m) => {
                      const pct = Math.min(
                        100,
                        Math.max(6, (m.carbonG / maxModelCarbon) * 100)
                      );
                      return (
                        <div key={m.model} className="sub-stat-card">
                          <div
                            style={{
                              display: "flex",
                              justifyContent: "space-between",
                              alignItems: "center",
                              fontSize: "0.82rem",
                              marginBottom: "0.35rem",
                            }}
                          >
                            <span className="mono" style={{ fontWeight: 650 }}>
                              {m.model}
                            </span>
                            <span className="mono">
                              {m.carbonG.toFixed(4)} g · {m.energyKwh.toFixed(4)}{" "}
                              kWh
                            </span>
                          </div>
                          <div className="carbon-bar-track">
                            <div
                              className="carbon-bar-fill"
                              style={{ width: `${pct}%` }}
                            />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          </>
        )}

        {carbonSubTab === "history" && (
          <div className="frost-card">
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.75rem",
                marginBottom: "0.95rem",
              }}
            >
              <div>
                <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>
                  Captured Activity History ({filteredHistory.length})
                </div>
                <div
                  style={{
                    fontSize: "0.82rem",
                    color: "var(--text-secondary)",
                  }}
                >
                  Every recorded AI operation from connected integrations and
                  its estimated environmental impact
                </div>
              </div>

              <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
                <select
                  className="frost-select"
                  value={activityModelFilter}
                  onChange={(e) => setActivityModelFilter(e.target.value)}
                >
                  {modelFilterOptions.map((m) => (
                    <option key={m} value={m}>
                      {m === "All" ? "All models" : m}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  className="frost-input"
                  placeholder="Search operation, source, ID..."
                  value={activitySearch}
                  onChange={(e) => setActivitySearch(e.target.value)}
                  style={{ minWidth: "220px" }}
                />
              </div>
            </div>

            {filteredHistory.length === 0 ? (
              <div
                style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}
              >
                No captured AI operations match your filter.
              </div>
            ) : (
              <div style={{ overflowX: "auto" }}>
                <table className="frost-table">
                  <thead>
                    <tr>
                      <th>Operation / Span</th>
                      <th>Connected Source</th>
                      <th>Model</th>
                      <th>Tokens</th>
                      <th>Electricity</th>
                      <th>Est. Carbon</th>
                      <th>Receipt</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredHistory.map((item) => (
                      <tr key={item.id}>
                        <td className="mono">{item.id.slice(0, 24)}</td>
                        <td>{item.source}</td>
                        <td>
                          <span className="badge-model mono">{item.model}</span>
                        </td>
                        <td className="mono">{item.tokens.toLocaleString()}</td>
                        <td className="mono">
                          {item.energyKwh.toFixed(4)} kWh
                        </td>
                        <td
                          className="mono"
                          style={{ color: "var(--ice-emerald)" }}
                        >
                          {item.carbonG.toFixed(4)} g CO₂e
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn-ghost"
                            style={{ padding: "0.28rem 0.65rem" }}
                            onClick={() => {
                              setSelectedReceipt(item.raw);
                              setActiveTab("receipts");
                            }}
                          >
                            Inspect
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {carbonSubTab === "reports" && (
          <div
            style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}
          >
            <div className="frost-card">
              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: "0.85rem",
                  marginBottom: "1rem",
                }}
              >
                <div>
                  <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>
                    Environmental Impact Reports
                  </div>
                  <div
                    style={{
                      fontSize: "0.82rem",
                      color: "var(--text-secondary)",
                    }}
                  >
                    Generate and export daily, weekly, or monthly summaries of
                    your captured AI footprint
                  </div>
                </div>

                <div
                  style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}
                >
                  <button
                    type="button"
                    className={
                      reportPeriod === "daily" ? "btn-ice" : "btn-ghost"
                    }
                    onClick={() => setReportPeriod("daily")}
                  >
                    Daily
                  </button>
                  <button
                    type="button"
                    className={
                      reportPeriod === "weekly" ? "btn-ice" : "btn-ghost"
                    }
                    onClick={() => setReportPeriod("weekly")}
                  >
                    Weekly
                  </button>
                  <button
                    type="button"
                    className={
                      reportPeriod === "monthly" ? "btn-ice" : "btn-ghost"
                    }
                    onClick={() => setReportPeriod("monthly")}
                  >
                    Monthly
                  </button>
                </div>
              </div>

              <div className="kpi-grid-4" style={{ marginBottom: "1.15rem" }}>
                <div className="sub-stat-card">
                  <div className="kpi-label">Report Window</div>
                  <div
                    className="kpi-value"
                    style={{ textTransform: "capitalize" }}
                  >
                    {reportPeriod}
                  </div>
                  <div className="kpi-sub">
                    {reportItems.length} captured operations
                  </div>
                </div>

                <div className="sub-stat-card">
                  <div className="kpi-label">Period Emissions</div>
                  <div
                    className="kpi-value"
                    style={{ color: "var(--ice-emerald)" }}
                  >
                    {reportTotalCarbonG.toFixed(4)} g
                  </div>
                  <div className="kpi-sub">CO₂e from connected tools</div>
                </div>

                <div className="sub-stat-card">
                  <div className="kpi-label">Period Electricity</div>
                  <div className="kpi-value">
                    {reportTotalEnergyKwh.toFixed(4)} kWh
                  </div>
                  <div className="kpi-sub">
                    {reportTotalTokens.toLocaleString()} tokens
                  </div>
                </div>

                <div className="sub-stat-card">
                  <div className="kpi-label">Org Contribution</div>
                  <div className="kpi-value">
                    {carbonData.orgContributionPct.toFixed(1)}%
                  </div>
                  <div className="kpi-sub">Share of {orgName} total</div>
                </div>
              </div>

              <div
                style={{
                  display: "flex",
                  flexWrap: "wrap",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: "0.75rem",
                  paddingTop: "0.85rem",
                  borderTop: "1px solid var(--card-border)",
                }}
              >
                <div
                  style={{
                    fontSize: "0.8rem",
                    color: "var(--text-secondary)",
                  }}
                >
                  Exports include user attribution, connected integration
                  source, electricity, and CO₂e estimates.
                </div>
                <div style={{ display: "flex", gap: "0.6rem" }}>
                  <button
                    type="button"
                    className="btn-ice"
                    onClick={handleExportCsv}
                  >
                    Export CSV
                  </button>
                  <button
                    type="button"
                    className="btn-ghost"
                    onClick={handleExportJson}
                  >
                    Export JSON
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    );
  };

  const renderReceipts = () => (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
      <Receipt
        receipt={activeReceipt}
        orgName={orgName}
        appName="AI Receipt"
        resolvedTheme={resolvedTheme}
        onDownload={(rec) =>
          downloadCompactReceiptPng({
            receipt: rec,
            orgName,
            appName: "AI Receipt",
            resolvedTheme,
          })
        }
      />
      <div className="frost-card" style={{ overflowX: "auto" }}>
        <table className="frost-table">
          <thead>
            <tr>
              <th>Receipt ID</th>
              <th>Model</th>
              <th>Tokens</th>
              <th>Electricity</th>
              <th>Carbon</th>
              <th>Cost</th>
            </tr>
          </thead>
          <tbody>
            {enrichedReceipts.map((r, idx) => {
              const isSelected = activeReceipt?.id === r.id;
              return (
                <tr
                  key={safeText(r?.id, `evt-${idx + 1}`)}
                  onClick={() => setSelectedReceipt(r)}
                  style={{
                    cursor: "pointer",
                    background: isSelected ? "var(--table-hover)" : undefined,
                  }}
                >
                  <td className="mono">{r.id}</td>
                  <td>
                    <span className="badge-model mono">{r.model}</span>
                  </td>
                  <td className="mono">{r.tokens.toLocaleString()}</td>
                  <td className="mono">{r.electricity_kwh.toFixed(4)} kWh</td>
                  <td className="mono">{r.carbon_g.toFixed(4)} g</td>
                  <td className="mono">${r.cost.toFixed(6)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );

  const renderOptimisation = () => {
    const rawFindings = Array.isArray(dashboard?.findings)
      ? dashboard.findings
      : [];

    const scopeFiltered = rawFindings.filter((item) => {
      if (department !== "All") {
        const d = safeText(item?.department || item?.dept, "");
        if (d && d !== department) return false;
      }
      if (team !== "All") {
        const t = safeText(item?.team, "");
        if (t && t !== team) return false;
      }
      if (memberFilter !== "All") {
        const m = safeText(item?.member || item?.user_email || item?.user, "");
        if (m && m !== memberFilter) return false;
      }
      return true;
    });

    // Exclude expired, rejected, dismissed, or ignored findings
    const nonRejectedFindings = scopeFiltered.filter((item) => {
      const st = safeText(item?.status, "offered").toLowerCase();
      return (
        st !== "expired" &&
        st !== "rejected" &&
        st !== "dismissed" &&
        st !== "ignored"
      );
    });

    // Deduplicate by recommendation kind (keep latest entry per rule)
    const latestByKindMap = new Map();
    nonRejectedFindings.forEach((item, idx) => {
      const key = safeText(item?.kind, `rec-${idx}`);
      latestByKindMap.set(key, item);
    });
    const activeFindings = Array.from(latestByKindMap.values());

    // Workspace-wide unoptimised vs. optimised bill figures
    const unoptimisedBill = stats.bill;
    const optimisedBill = Math.max(
      0,
      stats.bill - carbonData.optimisationSavingsUsd
    );
    const estBillSaved = Math.max(0, unoptimisedBill - optimisedBill);
    const estCo2Saved = carbonData.optimisationSavingsG;

    const decidedFindings = activeFindings.filter((item) => {
      const st = safeText(item?.status, "offered").toLowerCase();
      return st !== "offered";
    });

    return (
      <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
        {renderFilterBar()}

        <div className="frost-card">
          <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>
            Optimisation comparison bills
          </div>
          <div
            style={{
              fontSize: "0.82rem",
              color: "var(--text-secondary)",
              marginTop: "0.2rem",
              marginBottom: "1rem",
            }}
          >
            Potential prompt-input savings only. Offers may overlap; an acceptance is not verified execution or provider billing.
          </div>

          <div className="kpi-grid-4" style={{ marginBottom: "1.15rem" }}>
            <div className="sub-stat-card">
              <div className="kpi-label">Without Optimisation</div>
              <div className="kpi-value">${unoptimisedBill.toFixed(6)}</div>
              <div className="kpi-sub">
                {stats.tokens.toLocaleString()} tokens · {stats.calls} calls
              </div>
            </div>
            <div className="sub-stat-card">
              <div className="kpi-label">With Optimisation</div>
              <div
                className="kpi-value"
                style={{ color: "var(--ice-emerald)" }}
              >
                ${optimisedBill.toFixed(6)}
              </div>
              <div className="kpi-sub">Projected bill after optimisation</div>
            </div>
            <div className="sub-stat-card">
              <div className="kpi-label">Est. Bill Saved</div>
              <div
                className="kpi-value"
                style={{ color: "var(--ice-emerald)" }}
              >
                ${estBillSaved.toFixed(6)}
              </div>
              <div className="kpi-sub">Potential cost reduction</div>
            </div>
            <div className="sub-stat-card">
              <div className="kpi-label">Est. CO₂e Saved</div>
              <div
                className="kpi-value"
                style={{ color: "var(--ice-emerald)" }}
              >
                {estCo2Saved.toFixed(4)} g
              </div>
              <div className="kpi-sub">Potential carbon reduction</div>
            </div>
          </div>

          {activeFindings.length === 0 ? (
            <div
              className="sub-stat-card"
              style={{
                textAlign: "center",
                padding: "1.75rem 1.25rem",
                color: "var(--text-secondary)",
                fontSize: "0.86rem",
              }}
            >
              No active recommendations right now. Submit a new prompt in a connected workspace to generate comparison offers.
            </div>
          ) : (
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                gap: "0.85rem",
              }}
            >
              {activeFindings.map((item, idx) => {
                const cmp = item?.comparison || {};
                const before = cmp?.before || {};
                const after = cmp?.after || {};

                const rawBeforeTokens = safeNum(
                  before?.input_tokens ?? before?.tokens ?? before?.input,
                  0
                );
                const rawAfterTokens = safeNum(
                  after?.input_tokens ?? after?.tokens ?? after?.input,
                  0
                );

                const beforeTokens =
                  rawBeforeTokens > 0 ? rawBeforeTokens : stats.tokens;
                const afterTokens =
                  rawAfterTokens > 0
                    ? rawAfterTokens
                    : Math.round(beforeTokens * 0.65);

                const rawBeforeUsd = safeNum(before?.usd, 0);
                const rawAfterUsd = safeNum(after?.usd, 0);
                const beforeUsd =
                  rawBeforeUsd > 0 ? rawBeforeUsd : unoptimisedBill;
                const afterUsd =
                  rawAfterUsd > 0 ? rawAfterUsd : optimisedBill;
                const savedUsd =
                  cmp?.potential_usd_saved != null &&
                  safeNum(cmp.potential_usd_saved, 0) > 0
                    ? safeNum(cmp.potential_usd_saved, 0)
                    : Math.max(0, beforeUsd - afterUsd);

                const rawBeforeCo2 = safeNum(before?.co2_g, 0);
                const rawAfterCo2 = safeNum(after?.co2_g, 0);
                const beforeCo2 =
                  rawBeforeCo2 > 0 ? rawBeforeCo2 : stats.carbonG;
                const afterCo2 =
                  rawAfterCo2 > 0
                    ? rawAfterCo2
                    : Math.max(0, stats.carbonG - estCo2Saved);
                const savedCo2 =
                  cmp?.potential_co2_g_saved != null &&
                  safeNum(cmp.potential_co2_g_saved, 0) > 0
                    ? safeNum(cmp.potential_co2_g_saved, 0)
                    : Math.max(0, beforeCo2 - afterCo2);

                return (
                  <div
                    key={safeText(item?.id, `fnd-${idx + 1}`)}
                    className="sub-stat-card"
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: "0.5rem",
                        marginBottom: "0.3rem",
                      }}
                    >
                      <span style={{ fontWeight: 700, fontSize: "0.92rem" }}>
                        {safeText(item?.kind, "Recommendation").replace(/_/g, " ")}
                      </span>
                      <span className="badge-model mono">
                        {safeText(item?.status, "offered")}
                      </span>
                    </div>

                    <div
                      style={{
                        fontSize: "0.82rem",
                        color: "var(--text-secondary)",
                        marginBottom: "0.75rem",
                      }}
                    >
                      {safeText(item?.reason, "")}
                    </div>

                    <div
                      style={{
                        display: "grid",
                        gridTemplateColumns:
                          "repeat(auto-fit, minmax(220px, 1fr))",
                        gap: "0.75rem",
                      }}
                    >
                      <div className="frost-card" style={{ padding: "0.75rem" }}>
                        <div className="kpi-label">Without Optimisation</div>
                        <div
                          className="kpi-value"
                          style={{ fontSize: "1.05rem" }}
                        >
                          ${beforeUsd.toFixed(6)}
                        </div>
                        <div className="kpi-sub mono">
                          {beforeTokens.toLocaleString()} input tok ·{" "}
                          {beforeCo2.toFixed(4)} g CO₂e
                        </div>
                      </div>

                      <div className="frost-card" style={{ padding: "0.75rem" }}>
                        <div className="kpi-label">With Optimisation</div>
                        <div
                          className="kpi-value"
                          style={{
                            fontSize: "1.05rem",
                            color: "var(--ice-emerald)",
                          }}
                        >
                          ${afterUsd.toFixed(6)}
                        </div>
                        <div className="kpi-sub mono">
                          {afterTokens.toLocaleString()} input tok ·{" "}
                          {afterCo2.toFixed(4)} g CO₂e
                        </div>
                      </div>

                      <div className="frost-card" style={{ padding: "0.75rem" }}>
                        <div className="kpi-label">Estimated Savings</div>
                        <div
                          className="kpi-value"
                          style={{
                            fontSize: "1.05rem",
                            color: "var(--ice-emerald)",
                          }}
                        >
                          ${savedUsd.toFixed(6)}
                        </div>
                        <div className="kpi-sub mono">
                          -{savedCo2.toFixed(4)} g CO₂e
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="frost-card">
          <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>
            Decision history
          </div>
          <div
            style={{
              fontSize: "0.82rem",
              color: "var(--text-secondary)",
              marginTop: "0.2rem",
            }}
          >
            {decidedFindings.length === 0
              ? "Confirmed savings are not yet verified by the native integration."
              : `${decidedFindings.length} active decision(s) recorded (estimates only; not verified provider billing).`}
          </div>

          {decidedFindings.length > 0 && (
            <div style={{ overflowX: "auto", marginTop: "0.9rem" }}>
              <table className="frost-table">
                <thead>
                  <tr>
                    <th>Recommendation</th>
                    <th>Decision</th>
                    <th>Member</th>
                  </tr>
                </thead>
                <tbody>
                  {decidedFindings.map((item, idx) => (
                    <tr key={safeText(item?.id, `dec-${idx + 1}`)}>
                      <td>
                        {safeText(item?.kind, "Recommendation").replace(/_/g, " ")}
                      </td>
                      <td className="mono">{safeText(item?.status, "—")}</td>
                      <td>{safeText(item?.member, userName)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    );
  };

  const renderOrganisation = () => (
    <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
      <div className="frost-card">
        <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>{orgName}</div>
        <div
          style={{
            fontSize: "0.84rem",
            color: "var(--text-secondary)",
            marginTop: "0.25rem",
          }}
        >
          Workspace ID:{" "}
          <span className="mono">
            {safeText(meData?.org?.id || meData?.org_id, "active-org")}
          </span>
        </div>
      </div>
      <div className="frost-card">
        <div
          style={{ fontWeight: 700, fontSize: "1rem", marginBottom: "0.75rem" }}
        >
          Invite Member to Organisation
        </div>
        <form
          onSubmit={handleCreateInvite}
          className="filter-row"
          style={{ marginBottom: 0 }}
        >
          <input
            type="email"
            className="frost-input"
            placeholder="teammate@company.com"
            value={inviteEmail}
            onChange={(e) => setInviteEmail(e.target.value)}
            required
          />
          <select
            className="frost-select"
            value={inviteRole}
            onChange={(e) => setInviteRole(e.target.value)}
          >
            <option value="Member">Member</option>
            <option value="Admin">Admin</option>
          </select>
          <button type="submit" className="btn-ice">
            Generate invite
          </button>
        </form>
        {inviteStatus && (
          <div
            style={{
              marginTop: "0.75rem",
              fontSize: "0.84rem",
              color: "var(--ice-emerald)",
            }}
          >
            {inviteStatus}
          </div>
        )}
      </div>
    </div>
  );

  const renderDevices = () => (
    <div className="frost-card" style={{ overflowX: "auto" }}>
      <div
        style={{ fontWeight: 700, fontSize: "1.05rem", marginBottom: "0.75rem" }}
      >
        Connected Devices & Collectors
      </div>
      {devices.length === 0 ? (
        <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
          No companion devices registered yet. Run <code>Start-Companion.bat</code>{" "}
          to stream local telemetry.
        </div>
      ) : (
        <table className="frost-table">
          <thead>
            <tr>
              <th>Device</th>
              <th>Owner</th>
              <th>Status</th>
              <th>Last Seen</th>
            </tr>
          </thead>
          <tbody>
            {devices.map((d, idx) => (
              <tr key={safeText(d?.id, `dev-${idx + 1}`)}>
                <td className="mono">
                  {safeText(d?.hostname || d?.name || d?.id, "device")}
                </td>
                <td>{safeText(d?.user_email || d?.member, "—")}</td>
                <td>{safeText(d?.status, "Connected")}</td>
                <td className="mono">
                  {safeText(d?.last_seen || d?.updated_at, "Recent")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );

  const renderMembers = () => (
    <div className="frost-card" style={{ overflowX: "auto" }}>
      <div
        style={{ fontWeight: 700, fontSize: "1.05rem", marginBottom: "0.75rem" }}
      >
        Organisation Members ({members.length})
      </div>
      {members.length === 0 ? (
        <div style={{ fontSize: "0.84rem", color: "var(--text-secondary)" }}>
          Only your active administrator account is currently listed.
        </div>
      ) : (
        <table className="frost-table">
          <thead>
            <tr>
              <th>Name / Email</th>
              <th>Department</th>
              <th>Team</th>
              <th>Role</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m, idx) => (
              <tr key={safeText(m?.id, `mem-${idx + 1}`)}>
                <td>{safeText(m?.name || m?.email, "Member")}</td>
                <td>{safeText(m?.department, "Administration")}</td>
                <td>{safeText(m?.team, "Core")}</td>
                <td>{safeText(m?.role, "Member")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );

  const renderConfiguration = () => (
    <div className="frost-card">
      <div
        style={{ fontWeight: 700, fontSize: "1.05rem", marginBottom: "0.75rem" }}
      >
        Workspace & Telemetry Configuration
      </div>
      <div
        style={{
          fontSize: "0.84rem",
          color: "var(--text-secondary)",
          marginBottom: "0.75rem",
        }}
      >
        OTLP Endpoint: <code className="mono">http://localhost:8000/v1/traces</code>
      </div>
      <pre
        className="sub-stat-card mono"
        style={{ fontSize: "0.8rem", whiteSpace: "pre-wrap" }}
      >
        {JSON.stringify(
          settings || { grid_factor: 0.475, currency: "USD", otlp: "enabled" },
          null,
          2
        )}
      </pre>
    </div>
  );

  const activeNavObj = NAV_ITEMS.find((n) => n.id === activeTab) || NAV_ITEMS[0];

  return (
    <>
      <SnowBackground resolvedTheme={resolvedTheme} effectMode={bgEffect} />
      <div className="app-shell">
        <aside className="sidebar">
          <div className="sidebar-top">
            <div className="brand-header">
              <div className="brand-badge">R</div>
              <div>
                <div className="brand-title">AI Receipt</div>
                <div className="brand-sub">ORGANISATION / CONTROL</div>
              </div>
            </div>

            <div className="nav-section-label">WORKSPACE</div>
            <nav className="nav-list">
              {NAV_ITEMS.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className={`nav-btn ${activeTab === item.id ? "active" : ""}`}
                  onClick={() => setActiveTab(item.id)}
                >
                  <span>{item.label}</span>
                </button>
              ))}
            </nav>
          </div>

          <div className="sidebar-footer">
            <ThemeSwitcher themeMode={themeMode} setThemeMode={setThemeMode} />

            <div className="user-footer-box">
              <div>
                <div
                  style={{
                    fontSize: "0.78rem",
                    fontWeight: 700,
                    textTransform: "uppercase",
                  }}
                >
                  {userName}
                </div>
                <div
                  style={{ fontSize: "0.76rem", color: "var(--text-secondary)" }}
                >
                  {orgName}
                </div>
                <div style={{ fontSize: "0.72rem", color: "var(--text-dim)" }}>
                  {userSubtitle}
                </div>
              </div>
              <div>
                <button type="button" className="btn-ghost" onClick={handleLogout}>
                  Sign out
                </button>
              </div>
            </div>
          </div>
        </aside>

        <main className="main-content">
          <header className="page-header">
            <div>
              <div className="page-eyebrow">AI EFFICIENCY / ADMIN</div>
              <h1 className="page-title">{activeNavObj.label}</h1>
              <div className="page-subtitle">
                {orgName} · Current calendar month (UTC) · Organisation view
              </div>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: "0.55rem" }}>
              <div
                className="theme-switcher-group"
                style={{ gridTemplateColumns: "repeat(4, 1fr)" }}
                role="group"
                aria-label="Background effect"
              >
                {[
                  {
                    id: "aurora-snow",
                    icon: "🍃",
                    title: "Drifting Leaves & Sunbeams",
                  },
                  {
                    id: "shooting-stars",
                    icon: "✨",
                    title: "Forest Fireflies & Streaks",
                  },
                  {
                    id: "orbs",
                    icon: "🫧",
                    title: "Floating Dew Orbs",
                  },
                  {
                    id: "constellation",
                    icon: "🌿",
                    title: "Eco-Network Mesh",
                  },
                ].map((fx) => (
                  <button
                    key={fx.id}
                    type="button"
                    title={fx.title}
                    aria-label={fx.title}
                    className={`theme-symbol-btn ${
                      bgEffect === fx.id ? "active" : ""
                    }`}
                    onClick={() => setBgEffect(fx.id)}
                  >
                    {fx.icon}
                  </button>
                ))}
              </div>

              <div className="status-pill">
                <span>●</span>
                <span>{healthOk ? "Connected" : "Offline"}</span>
              </div>
            </div>
          </header>

          {activeTab === "overview" && renderOverview()}
          {activeTab === "carbon" && renderCarbonFootprint()}
          {activeTab === "receipts" && renderReceipts()}
          {activeTab === "optimisation" && renderOptimisation()}
          {activeTab === "organisation" && renderOrganisation()}
          {activeTab === "devices" && renderDevices()}
          {activeTab === "members" && renderMembers()}
          {activeTab === "configuration" && renderConfiguration()}
        </main>
      </div>

      <GuideCharacter
        userName={userName}
        triggerKey={token}
        onNavigateTab={(tabId) => setActiveTab(tabId)}
      />
    </>
  );
}