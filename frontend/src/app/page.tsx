import Link from "next/link";

const navigation = [
  { label: "Overview", icon: "◫", active: true, href: "/" },
  { label: "AI Agents", icon: "✳", href: "/agents" },
  { label: "Knowledge", icon: "▤", href: "/knowledge" },
  { label: "Conversations", icon: "◷", href: "/conversations" },
  { label: "Customers", icon: "♙", href: "/customers" },
  { label: "Tickets", icon: "▧", href: "/tickets" },
];

const metrics = [
  { label: "Total conversations", value: "1,284", change: "+12.8%", icon: "◷", color: "mint" },
  { label: "AI resolution rate", value: "72.4%", change: "+4.2%", icon: "✳", color: "violet" },
  { label: "Avg. response time", value: "1.8s", change: "−0.3s", icon: "↗", color: "blue" },
  { label: "Estimated AI usage", value: "$48.20", change: "This month", icon: "◈", color: "amber" },
];

const recentCalls = [
  { initials: "JD", name: "Jordan Davis", detail: "Order status · 4m 32s", status: "Resolved", tone: "green", time: "2 min ago" },
  { initials: "SM", name: "Sam Morgan", detail: "Billing question · 2m 18s", status: "Escalated", tone: "amber", time: "18 min ago" },
  { initials: "RL", name: "Riley Lee", detail: "Product support · 6m 05s", status: "Resolved", tone: "green", time: "34 min ago" },
  { initials: "AK", name: "Alex Kim", detail: "Return request · 3m 41s", status: "In progress", tone: "blue", time: "Just now" },
];

export default function Home() {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <Link className="brand" href="/">
          <span className="brand-mark">v</span>
          <span>voicedesk<span className="brand-ai">.ai</span></span>
        </Link>
        <div className="workspace-switcher">
          <span className="workspace-avatar">A</span>
          <span className="workspace-copy"><strong>Acme Support</strong><small>Workspace</small></span>
          <span className="chevron">⌄</span>
        </div>
        <div className="nav-heading">WORKSPACE</div>
        <nav className="primary-nav" aria-label="Main navigation">
          {navigation.map((item) => (
            <Link className={`nav-link${item.active ? " active" : ""}`} href={item.href} key={item.label}>
              <span className="nav-icon" aria-hidden="true">{item.icon}</span>
              <span>{item.label}</span>
              {item.label === "Tickets" && <span className="nav-count">8</span>}
            </Link>
          ))}
        </nav>
        <div className="nav-heading tools-heading">MANAGE</div>
        <nav className="primary-nav" aria-label="Workspace management">
          <Link className="nav-link" href="/evaluations"><span className="nav-icon">⌁</span><span>Evaluations</span></Link>
          <Link className="nav-link" href="/settings"><span className="nav-icon">⚙</span><span>Settings</span></Link>
        </nav>
        <div className="sidebar-bottom">
          <div className="plan-card">
            <div className="plan-card-top"><span>Monthly usage</span><span>68%</span></div>
            <div className="usage-track"><span /></div>
            <small>68 of 100 voice minutes used</small>
            <Link href="/settings">Manage plan <span>→</span></Link>
          </div>
          <div className="profile-row">
            <span className="profile-avatar">PG</span>
            <span className="profile-copy"><strong>Pal Gabani</strong><small>Admin</small></span>
            <span className="chevron">···</span>
          </div>
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-slash">/</span><strong>Overview</strong></div>
          <div className="topbar-actions">
            <span className="environment-badge"><span /> Demo workspace</span>
            <button className="icon-button" aria-label="Notifications">♧<i /></button>
            <span className="topbar-divider" />
            <span className="help-link">Help center <span>↗</span></span>
          </div>
        </header>

        <div className="dashboard-content">
          <section className="welcome-row">
            <div>
              <div className="eyebrow"><span className="live-dot" /> LIVE OVERVIEW</div>
              <h1>Good morning, Pal <span>✦</span></h1>
              <p>Here&apos;s what&apos;s happening with your AI support team today.</p>
            </div>
            <div className="welcome-actions">
              <button className="button button-secondary"><span>⇩</span> Export report</button>
              <Link className="button button-primary" href="/agents/new"><span>＋</span> Create an agent</Link>
            </div>
          </section>

          <div className="demo-notice"><span>i</span><div><strong>Demo data is on</strong><span>Metrics below are sample data to help you explore VoiceDesk. Connect your workspace to see live activity.</span></div><Link href="/settings">Connect workspace <span>→</span></Link></div>

          <section className="metric-grid" aria-label="Key metrics">
            {metrics.map((metric) => (
              <article className="metric-card" key={metric.label}>
                <div className="metric-top"><span>{metric.label}</span><span className={`metric-icon ${metric.color}`}>{metric.icon}</span></div>
                <div className="metric-value">{metric.value}</div>
                <div className="metric-foot"><span className={metric.change === "This month" ? "muted" : "positive"}>{metric.change}</span><span>{metric.change === "This month" ? "estimated" : "vs. last month"}</span></div>
                <div className={`sparkline ${metric.color}`} aria-hidden="true"><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /></div>
              </article>
            ))}
          </section>

          <div className="dashboard-columns">
            <section className="panel activity-panel">
              <div className="panel-heading">
                <div><h2>Conversation activity</h2><p>Volume and resolution over time</p></div>
                <button className="select-button">Last 7 days <span>⌄</span></button>
              </div>
              <div className="chart-legend"><span><i className="legend-calls" /> Conversations</span><span><i className="legend-resolved" /> AI resolved</span></div>
              <div className="chart-area">
                <div className="chart-y-labels"><span>160</span><span>120</span><span>80</span><span>40</span><span>0</span></div>
                <div className="chart-plot">
                  <div className="chart-gridline line-one" /><div className="chart-gridline line-two" /><div className="chart-gridline line-three" /><div className="chart-gridline line-four" /><div className="chart-gridline line-five" />
                  <svg className="chart-svg" viewBox="0 0 640 190" preserveAspectRatio="none" role="img" aria-label="Sample conversation volume chart">
                    <defs><linearGradient id="chartFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#7667ee" stopOpacity=".16" /><stop offset="100%" stopColor="#7667ee" stopOpacity="0" /></linearGradient></defs>
                    <path d="M0 148 C24 138 38 143 58 128 S94 134 116 115 S151 126 174 102 S205 111 230 96 S267 111 290 80 S326 97 350 70 S386 82 408 62 S441 74 467 45 S500 60 523 48 S559 65 583 31 S616 46 640 19 V190 H0 Z" fill="url(#chartFill)" />
                    <path d="M0 148 C24 138 38 143 58 128 S94 134 116 115 S151 126 174 102 S205 111 230 96 S267 111 290 80 S326 97 350 70 S386 82 408 62 S441 74 467 45 S500 60 523 48 S559 65 583 31 S616 46 640 19" fill="none" stroke="#7667ee" strokeWidth="3" vectorEffect="non-scaling-stroke" />
                    <path d="M0 166 C24 156 38 160 58 147 S94 153 116 138 S151 145 174 128 S205 136 230 117 S267 130 290 104 S326 116 350 95 S386 103 408 87 S441 99 467 73 S500 86 523 73 S559 87 583 61 S616 73 640 52" fill="none" stroke="#bcb5ff" strokeWidth="2" strokeDasharray="5 6" vectorEffect="non-scaling-stroke" />
                  </svg>
                  <div className="chart-x-labels"><span>May 14</span><span>May 15</span><span>May 16</span><span>May 17</span><span>May 18</span><span>May 19</span><span>May 20</span></div>
                </div>
              </div>
            </section>

            <section className="panel agent-panel">
              <div className="panel-heading">
                <div><h2>Your AI agents</h2><p>Performance at a glance</p></div>
                <Link className="text-link" href="/agents">View all <span>→</span></Link>
              </div>
              <div className="agent-item">
                <span className="agent-avatar agent-purple">✳</span>
                <div className="agent-info"><strong>Customer Care</strong><span>English · Nova voice</span></div>
                <span className="agent-status"><i /> Live</span>
                <div className="agent-stat"><strong>89%</strong><span>resolved</span></div>
              </div>
              <div className="agent-item">
                <span className="agent-avatar agent-green">◈</span>
                <div className="agent-info"><strong>Order Assistant</strong><span>English · Alloy voice</span></div>
                <span className="agent-status"><i /> Live</span>
                <div className="agent-stat"><strong>76%</strong><span>resolved</span></div>
              </div>
              <div className="agent-item">
                <span className="agent-avatar agent-orange">✧</span>
                <div className="agent-info"><strong>Returns Helper</strong><span>English · Shimmer voice</span></div>
                <span className="agent-status paused"><i /> Paused</span>
                <div className="agent-stat"><strong>—</strong><span>resolved</span></div>
              </div>
              <Link className="add-agent-link" href="/agents/new"><span>＋</span> Create a new agent</Link>
            </section>
          </div>

          <section className="panel calls-panel">
            <div className="panel-heading">
              <div><h2>Recent conversations</h2><p>Your latest customer interactions</p></div>
              <div className="call-actions"><button className="select-button">All agents <span>⌄</span></button><Link className="text-link" href="/conversations">View all <span>→</span></Link></div>
            </div>
            <div className="table-scroll">
              <table>
                <thead><tr><th>CUSTOMER</th><th>AGENT</th><th>STATUS</th><th>WHEN</th><th /></tr></thead>
                <tbody>{recentCalls.map((call) => (
                  <tr key={call.name}>
                    <td><span className={`customer-avatar avatar-${call.initials.toLowerCase()}`}>{call.initials}</span><span className="customer-name">{call.name}<small>{call.detail}</small></span></td>
                    <td><span className="table-agent"><i /> Customer Care</span></td>
                    <td><span className={`status-pill ${call.tone}`}>{call.status}</span></td>
                    <td className="time-cell">{call.time}</td>
                    <td><button className="row-menu" aria-label={`More options for ${call.name}`}>···</button></td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </section>
          <footer className="dashboard-footer"><span>VoiceDesk AI <span>·</span> Demo environment</span><span><i /> All systems operational</span></footer>
        </div>
      </main>
    </div>
  );
}
