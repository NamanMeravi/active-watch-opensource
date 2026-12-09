// Client for the central server's /api/0/workforce endpoints (admin dashboard).
import { getClient } from '~/util/awclient';

export interface Device {
  client_id: string;
  employee_id: string;
  hostname: string;
  machine_guid?: string;
  local_ips?: string[];
  last_ip?: string;
  windows_user?: string | null;
  status: 'active' | 'pending' | 'revoked';
  first_seen?: string;
  last_seen?: string | null;
  registered_at?: string;
  matched_by?: string;
}

export interface Employee {
  id: string;
  name: string;
  department: string | null;
  pc_ip: string;
  pc_name: string | null;
  status: 'active' | 'disabled';
  registered_by: string | null;
  registered_at: string | null;
  updated_at: string | null;
  devices: Device[];
}

export interface LiveMeeting {
  app: string | null;
  platform: string | null;
  since: string | null;
  seconds: number | null;
}

export interface LiveRemote {
  type: string | null;
  tool: string;
  client_name: string | null;
  client_ip: string | null;
  confidence: string | null;
  since: string | null;
  seconds: number | null;
}

export interface LiveRow {
  employee: Pick<Employee, 'id' | 'name' | 'department' | 'pc_ip' | 'pc_name' | 'status'>;
  device: { client_id: string; hostname: string; last_ip: string; windows_user: string } | null;
  registered_devices: number;
  online: boolean;
  last_seen: string | null;
  activity: 'active' | 'afk' | 'offline' | 'unknown';
  activity_since?: string | null;
  meeting: LiveMeeting | null;
  remote: LiveRemote | null;
  vpn: { product: string; tunnel: string | null; approved: boolean; since: string } | null;
  pc_reachable: boolean | null;
}

export interface MeetingApp {
  app: string;
  meetings: number;
  total_seconds: number;
  active_seconds: number;
  idle_seconds: number;
  sessions: { start: string; end: string }[];
}

export interface EmployeeReport {
  employee: { id: string; name: string };
  start: string;
  end: string;
  activity: { active_seconds: number; afk_seconds: number };
  meetings: {
    total_seconds: number;
    active_seconds: number;
    idle_seconds: number;
    meetings: number;
    apps: MeetingApp[];
  };
  remote: {
    total_seconds: number;
    tools: Record<string, { sessions: number; total_seconds: number }>;
    sessions: {
      start: string;
      end: string;
      seconds: number;
      tool: string;
      client_name: string | null;
      client_ip: string | null;
      confidence: string | null;
    }[];
  };
  vpn: { total_seconds: number; approved_seconds: number; other_seconds: number };
}

export interface TeamRow {
  employee: { id: string; name: string; department: string | null };
  active_seconds: number;
  afk_seconds: number;
  meeting_seconds: number;
  meeting_active_seconds: number;
  meetings: number;
  meeting_apps: Record<string, number>;
  remote_seconds: number;
  vpn_seconds: number;
}

export interface Alert {
  id: string;
  kind: string;
  message: string;
  employee_id: string | null;
  client_id: string | null;
  first_at: string;
  last_at: string;
  count: number;
  resolved: boolean;
  details: Record<string, unknown>;
}

export interface AdminUser {
  id: string;
  username: string;
  name: string;
  role: 'admin' | 'registrar';
  status?: string;
  created_at?: string;
  created_by?: string | null;
}

export interface AuditEntry {
  at: string;
  actor: string | null;
  device: string | null;
  action: string;
  target: string;
  details: Record<string, unknown>;
  ip: string | null;
}

const req = () => getClient().req;

export function apiError(error: unknown): string {
  const e = error as { response?: { data?: { error?: string; message?: string } }; message?: string };
  return e?.response?.data?.error || e?.response?.data?.message || e?.message || 'Request failed';
}

export const workforce = {
  async live(): Promise<{ now: string; employees: LiveRow[] }> {
    return (await req().get('/0/workforce/live')).data;
  },
  async employees(): Promise<Employee[]> {
    return (await req().get('/0/workforce/employees')).data;
  },
  async employee(id: string): Promise<Employee> {
    return (await req().get(`/0/workforce/employees/${encodeURIComponent(id)}`)).data;
  },
  async createEmployee(body: Partial<Employee>): Promise<Employee> {
    return (await req().post('/0/workforce/employees', body)).data;
  },
  async updateEmployee(id: string, body: Partial<Employee>): Promise<Employee> {
    return (await req().patch(`/0/workforce/employees/${encodeURIComponent(id)}`, body)).data;
  },
  async approveDevice(clientId: string): Promise<Device> {
    return (await req().post(`/0/workforce/devices/${clientId}/approve`)).data;
  },
  async revokeDevice(clientId: string): Promise<Device> {
    return (await req().post(`/0/workforce/devices/${clientId}/revoke`)).data;
  },
  async employeeReport(id: string, start: Date, end: Date): Promise<EmployeeReport> {
    const params = { start: start.toISOString(), end: end.toISOString() };
    return (await req().get(`/0/workforce/employees/${encodeURIComponent(id)}/report`, { params }))
      .data;
  },
  async teamReport(start: Date, end: Date): Promise<{ employees: TeamRow[] }> {
    const params = { start: start.toISOString(), end: end.toISOString() };
    return (await req().get('/0/workforce/report', { params })).data;
  },
  async alerts(all = false): Promise<Alert[]> {
    return (await req().get('/0/workforce/alerts', { params: all ? { all: 1 } : {} })).data;
  },
  async resolveAlert(id: string): Promise<void> {
    await req().post(`/0/workforce/alerts/${id}/resolve`);
  },
  async admins(): Promise<AdminUser[]> {
    return (await req().get('/0/workforce/admins')).data;
  },
  async createAdmin(body: {
    name: string;
    username: string;
    password: string;
    role: string;
  }): Promise<AdminUser> {
    return (await req().post('/0/workforce/admins', body)).data;
  },
  async audit(): Promise<AuditEntry[]> {
    return (await req().get('/0/workforce/audit')).data;
  },
};

// --- formatting helpers ------------------------------------------------------

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !isFinite(seconds)) return '—';
  const total = Math.max(0, Math.round(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  if (h > 0) return `${h}h ${String(m).padStart(2, '0')}m`;
  if (m > 0) return `${m}m`;
  return `${total}s`;
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

const APP_LABELS: Record<string, string> = {
  zoom: 'Zoom',
  teams: 'Microsoft Teams',
  webex: 'Webex',
  meet: 'Google Meet',
  'zoom-web': 'Zoom (browser)',
  'teams-web': 'Teams (browser)',
  rdp: 'Remote Desktop (RDP)',
  teamviewer: 'TeamViewer',
  anydesk: 'AnyDesk',
  'chrome-remote-desktop': 'Chrome Remote Desktop',
  'quick-assist': 'Quick Assist',
  screenconnect: 'ScreenConnect',
  rustdesk: 'RustDesk',
  splashtop: 'Splashtop',
  logmein: 'LogMeIn',
};

export function appLabel(key: string | null | undefined): string {
  if (!key) return 'Unknown';
  return APP_LABELS[key] || key;
}

/** Local-time day range [start of day, start of next day) for a yyyy-mm-dd string. */
export function dayRange(day: string): [Date, Date] {
  const [y, m, d] = day.split('-').map(Number);
  const start = new Date(y, m - 1, d);
  const end = new Date(y, m - 1, d + 1);
  return [start, end];
}

export function todayString(): string {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

export function toCsv(rows: (string | number)[][]): string {
  return rows
    .map(row =>
      row
        .map(cell => {
          const text = String(cell ?? '');
          return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
        })
        .join(',')
    )
    .join('\n');
}

export function downloadText(filename: string, text: string, type = 'text/csv'): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
