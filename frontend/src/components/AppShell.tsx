import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity,
  Atom,
  BarChart3,
  BookOpen,
  Boxes,
  BrainCircuit,
  Building2,
  ChevronDown,
  CircleUserRound,
  Compass,
  Database,
  FileText,
  FlaskConical,
  Gauge,
  GitBranch,
  Globe2,
  Layers,
  LayoutDashboard,
  Map,
  Menu,
  Network,
  Orbit,
  Radio,
  Satellite,
  ShieldCheck,
  Telescope,
  Users,
  X,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { api } from '../lib/api'
import { Badge, LiveDot } from './ui'

interface NavItem {
  to: string
  label: string
  icon: ReactNode
  tag?: string
  end?: boolean
}

interface NavGroup {
  title: string
  items: NavItem[]
}

const NAV: NavGroup[] = [
  {
    title: 'Command',
    items: [
      { to: '/', label: 'Dashboard', icon: <LayoutDashboard size={16} />, end: true },
      { to: '/earth', label: '3D Earth', icon: <Globe2 size={16} /> },
      { to: '/simulation', label: 'Meteor Center', icon: <Orbit size={16} />, tag: 'SIM' },
      { to: '/map', label: 'Geo Map', icon: <Map size={16} /> },
    ],
  },
  {
    title: 'Investigation',
    items: [
      { to: '/events', label: 'Event Explorer', icon: <Telescope size={16} /> },
      { to: '/signals', label: 'Signal Workspace', icon: <Activity size={16} /> },
      { to: '/sensors', label: 'Sensor Network', icon: <Radio size={16} /> },
      { to: '/fusion', label: 'Evidence Fusion', icon: <Network size={16} /> },
    ],
  },
  {
    title: 'Laboratory',
    items: [
      { to: '/labs', label: '24 Laboratories', icon: <FlaskConical size={16} />, tag: 'SYN' },
      { to: '/pipelines', label: 'Pipeline Builder', icon: <GitBranch size={16} /> },
    ],
  },
  {
    title: 'Models & Evidence',
    items: [
      { to: '/benchmark', label: 'Benchmark Center', icon: <BarChart3 size={16} />, tag: 'SYN' },
      { to: '/monitoring', label: 'Model Monitoring', icon: <Gauge size={16} /> },
      { to: '/competitors', label: 'Competitor Atlas', icon: <Building2 size={16} /> },
      { to: '/datasets', label: 'Data Provenance', icon: <Database size={16} /> },
      { to: '/connectors', label: 'Live Connectors', icon: <Satellite size={16} /> },
    ],
  },
  {
    title: 'Collaboration',
    items: [
      { to: '/research', label: 'Research Workspace', icon: <Users size={16} /> },
      { to: '/reports', label: 'Reports', icon: <FileText size={16} /> },
      { to: '/system', label: 'System Monitor', icon: <ShieldCheck size={16} /> },
    ],
  },
]

const ALL_ITEMS = NAV.flatMap((group) => group.items)

function pathTitle(pathname: string): string {
  if (pathname === '/') return 'Dashboard'
  const match = ALL_ITEMS.filter((item) => item.to !== '/' && pathname.startsWith(item.to)).sort((a, b) => b.to.length - a.to.length)[0]
  if (match) {
    if (pathname.startsWith('/events/')) return 'Event Investigation'
    if (pathname.startsWith('/labs/')) return 'Laboratory'
    if (pathname.startsWith('/benchmark/')) return 'Benchmark Run'
    return match.label
  }
  return 'SKYQUAKE X'
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, isAdmin } = useAuth()
  const [open, setOpen] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)
  const [health, setHealth] = useState<{ status: string; version: string; synthetic_labs: number } | null>(null)
  const location = useLocation()
  const navigate = useNavigate()

  useEffect(() => {
    setOpen(false)
    setMenuOpen(false)
  }, [location.pathname])

  useEffect(() => {
    let active = true
    api
      .get<{ status: string; version: string; synthetic_labs: number }>('/system/health')
      .then((data) => active && setHealth(data))
      .catch(() => active && setHealth(null))
    return () => {
      active = false
    }
  }, [location.pathname])

  const initials = useMemo(() => {
    const name = user?.display_name ?? 'User'
    return name
      .split(/\s+/)
      .map((part) => part[0])
      .join('')
      .slice(0, 2)
      .toUpperCase()
  }, [user])

  return (
    <div className="app-shell">
      {open && <div className="sidebar-backdrop" onClick={() => setOpen(false)} />}
      <aside className={`sidebar ${open ? 'open' : ''}`}>
        <div className="brand">
          <div className="brand-mark">
            <Atom size={21} />
          </div>
          <div>
            <div className="brand-name">SKYQUAKE X</div>
            <div className="brand-sub">Multimodal observatory</div>
          </div>
          <button className="icon-btn" style={{ marginLeft: 'auto', display: open ? 'inline-flex' : 'none' }} onClick={() => setOpen(false)}>
            <X size={17} />
          </button>
        </div>
        <nav className="nav-scroll">
          {NAV.map((group) => (
            <div key={group.title}>
              <div className="nav-group-title">{group.title}</div>
              {group.items.map((item) => (
                <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
                  <span className="nav-icon">{item.icon}</span>
                  <span>{item.label}</span>
                  {item.tag && <span className="nav-tag">{item.tag}</span>}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="sidebar-footer">
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 5 }}>
            <LiveDot active={Boolean(health)} />
            <strong>{health ? 'API connected' : 'API unavailable'}</strong>
          </div>
          <div>{health ? `Build ${health.version} · 24 labs` : 'Start the FastAPI backend on port 8000'}</div>
          <div style={{ marginTop: 5 }}>Research software. Not an operational early-warning service.</div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <button className="icon-btn menu-btn" onClick={() => setOpen(true)} title="Open navigation">
            <Menu size={19} />
          </button>
          <div className="topbar-context">
            <Compass size={14} /> {pathTitle(location.pathname)}
          </div>
          <div className="topbar-spacer" />
          <div className="topbar-stat" title="Synthetic laboratory count">
            <FlaskConical size={12} /> <strong>{health?.synthetic_labs ?? 24}</strong> labs
          </div>
          <div className="topbar-stat" title="Scientific data honesty policy">
            <ShieldCheck size={12} /> Provenance enforced
          </div>
          {user && (
            <div style={{ position: 'relative' }}>
              <div className="user-chip">
                <div className="user-meta">
                  <span>{user.display_name}</span>
                  <span>{user.role}</span>
                </div>
                <div className="avatar">{initials}</div>
                <button className="user-menu-btn" onClick={() => setMenuOpen((value) => !value)} title="Account menu">
                  <ChevronDown size={13} />
                </button>
              </div>
              {menuOpen && (
                <div className="account-menu">
                  <div className="account-menu-head">
                    <CircleUserRound size={18} />
                    <div>
                      <strong>{user.display_name}</strong>
                      <span>{user.email}</span>
                    </div>
                  </div>
                  <Badge tone={user.role === 'viewer' ? 'warn' : 'ok'}>{user.role} access</Badge>
                  <div className="account-menu-links">
                    <button onClick={() => navigate('/system')}>
                      <Gauge size={13} /> System & audit
                    </button>
                    <button onClick={() => navigate('/datasets')}>
                      <BookOpen size={13} /> Data provenance
                    </button>
                    {isAdmin && (
                      <button onClick={() => navigate('/system?tab=audit')}>
                        <ShieldCheck size={13} /> Admin audit log
                      </button>
                    )}
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 10, fontSize: 11, color: 'var(--text-3, #8b96a5)' }}>
                    <ShieldCheck size={12} /> Local administrator session · sign-in disabled
                  </div>
                </div>
              )}
            </div>
          )}
        </header>
        <main className="main-content">{children}</main>
      </div>
    </div>
  )
}

export function SectionShortcuts() {
  return (
    <div className="pill-row">
      <Link to="/labs" className="chip"><FlaskConical size={11} /> Labs</Link>
      <Link to="/simulation" className="chip"><Orbit size={11} /> Meteor Center</Link>
      <Link to="/benchmark" className="chip"><BrainCircuit size={11} /> Benchmark</Link>
      <Link to="/map" className="chip"><Layers size={11} /> Map</Link>
      <Link to="/datasets" className="chip"><Boxes size={11} /> Provenance</Link>
    </div>
  )
}
