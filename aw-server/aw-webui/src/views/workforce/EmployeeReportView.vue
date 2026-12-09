<template lang="pug">
div.workforce-page
  header.wf-header
    div
      p.wf-eyebrow
        router-link(to="/workforce/employees") Employees
        |  / {{ employeeId }}
      h1.wf-title {{ employee ? employee.name : employeeId }}
      p.wf-subtitle(v-if="employee")
        | {{ employee.department || 'No department' }} · PC {{ employee.pc_ip }}
        | {{ employee.pc_name ? '(' + employee.pc_name + ')' : '' }}
        | · registered by {{ employee.registered_by || '—' }} on {{ formatDateTime(employee.registered_at) }}
    div.wf-actions
      b-button(size="sm" variant="outline-secondary" @click="shiftDay(-1)") ‹
      b-form-input(type="date" v-model="day" size="sm" style="width: 10rem")
      b-button(size="sm" variant="outline-secondary" @click="shiftDay(1)") ›

  b-alert(v-if="error" show variant="danger") {{ error }}

  div.wf-tiles(v-if="report")
    div.wf-tile.tile-active
      span.wf-tile-value {{ formatDuration(report.activity.active_seconds) }}
      span.wf-tile-label Active time
    div.wf-tile.tile-afk
      span.wf-tile-value {{ formatDuration(report.activity.afk_seconds) }}
      span.wf-tile-label Away (AFK)
    div.wf-tile.tile-meeting
      span.wf-tile-value {{ formatDuration(report.meetings.total_seconds) }}
      span.wf-tile-label In meetings ({{ report.meetings.meetings }})
    div.wf-tile.tile-meeting
      span.wf-tile-value {{ formatDuration(report.meetings.active_seconds) }}
      span.wf-tile-label Active in meetings
    div.wf-tile.tile-remote
      span.wf-tile-value {{ formatDuration(report.remote.total_seconds) }}
      span.wf-tile-label Remote-controlled
    div.wf-tile
      span.wf-tile-value {{ formatDuration(report.vpn.total_seconds) }}
      span.wf-tile-label On VPN

  b-card.wf-card(v-if="report" header="Day timeline")
    div.mb-1(v-for="lane in lanes" :key="lane.label")
      small.text-muted {{ lane.label }}
      div.wf-timeline
        span(
          v-for="(seg, i) in lane.segments"
          :key="i"
          :style="{ left: seg.left + '%', width: seg.width + '%', background: seg.color }"
          :title="seg.title"
        )
    div.wf-timeline-scale
      span(v-for="h in [0, 3, 6, 9, 12, 15, 18, 21, 24]" :key="h") {{ String(h).padStart(2, '0') }}:00

  b-card.wf-card(v-if="report" no-body header="Meetings by app")
    div.wf-empty(v-if="!report.meetings.apps.length") No meetings on this day.
    b-table.wf-table.mb-0(v-else :items="report.meetings.apps" :fields="meetingFields" small responsive)
      template(#cell(app)="{ item }") {{ appLabel(item.app) }}
      template(#cell(total_seconds)="{ item }") {{ formatDuration(item.total_seconds) }}
      template(#cell(active_seconds)="{ item }") {{ formatDuration(item.active_seconds) }}
      template(#cell(idle_seconds)="{ item }") {{ formatDuration(item.idle_seconds) }}
      template(#cell(share)="{ item }")
        div.wf-bar(style="width: 8rem")
          span(:style="{ width: share(item.active_seconds, item.total_seconds) + '%' }")
        small.text-muted {{ share(item.active_seconds, item.total_seconds) }}% active
      template(#cell(sessions)="{ item }")
        small(v-for="(s, i) in item.sessions" :key="i") {{ formatTime(s.start) }}–{{ formatTime(s.end) }}{{ i < item.sessions.length - 1 ? ', ' : '' }}

  b-card.wf-card(v-if="report" no-body header="Remote control sessions")
    div.wf-empty(v-if="!report.remote.sessions.length") Nobody controlled this PC remotely on this day.
    b-table.wf-table.mb-0(v-else :items="report.remote.sessions" :fields="remoteFields" small responsive)
      template(#cell(time)="{ item }") {{ formatTime(item.start) }}–{{ formatTime(item.end) }}
      template(#cell(tool)="{ item }") {{ appLabel(item.tool) }}
      template(#cell(from)="{ item }") {{ [item.client_name, item.client_ip].filter(Boolean).join(' · ') || '—' }}
      template(#cell(seconds)="{ item }") {{ formatDuration(item.seconds) }}

  b-card.wf-card(v-if="employee" no-body header="PCs")
    b-table.wf-table.mb-0(:items="employee.devices" :fields="deviceFields" small responsive show-empty empty-text="The agent has not registered from this employee's PC yet.")
      template(#cell(last_seen)="{ item }") {{ formatDateTime(item.last_seen) }}
      template(#cell(status)="{ item }")
        b-badge(:variant="item.status === 'active' ? 'success' : item.status === 'pending' ? 'warning' : 'danger'") {{ item.status }}
</template>

<script lang="ts">
import {
  Employee,
  EmployeeReport,
  apiError,
  appLabel,
  dayRange,
  formatDateTime,
  formatDuration,
  formatTime,
  todayString,
  workforce,
} from '~/util/workforce';

const APP_COLORS: Record<string, string> = {
  zoom: '#2d8cff',
  teams: '#6264a7',
  webex: '#07c160',
  meet: '#00897b',
  'zoom-web': '#5fa8ff',
  'teams-web': '#8b8cc7',
};

export default {
  name: 'EmployeeReportView',
  props: { employeeId: { type: String, required: true } },
  data() {
    return {
      day: (this.$route.query.day as string) || todayString(),
      employee: null as Employee | null,
      report: null as EmployeeReport | null,
      error: '',
      meetingFields: [
        { key: 'app', label: 'App' },
        { key: 'meetings', label: 'Meetings' },
        { key: 'total_seconds', label: 'Total' },
        { key: 'active_seconds', label: 'Active' },
        { key: 'idle_seconds', label: 'Idle' },
        { key: 'share', label: '' },
        { key: 'sessions', label: 'Times' },
      ],
      remoteFields: [
        { key: 'time', label: 'Time' },
        { key: 'tool', label: 'Tool' },
        { key: 'from', label: 'From' },
        { key: 'confidence', label: 'Confidence' },
        { key: 'seconds', label: 'Duration' },
      ],
      deviceFields: [
        { key: 'hostname', label: 'PC' },
        { key: 'client_id', label: 'Client ID' },
        { key: 'last_ip', label: 'Last IP' },
        { key: 'windows_user', label: 'Windows user' },
        { key: 'last_seen', label: 'Last seen' },
        { key: 'status', label: 'Status' },
      ],
    };
  },
  computed: {
    lanes(): { label: string; segments: Record<string, unknown>[] }[] {
      if (!this.report) return [];
      const [start, end] = dayRange(this.day);
      const span = end.getTime() - start.getTime();
      const seg = (s: string, e: string, color: string, title: string) => {
        const a = Math.max(new Date(s).getTime(), start.getTime());
        const b = Math.min(new Date(e).getTime(), end.getTime());
        return {
          left: ((a - start.getTime()) / span) * 100,
          width: Math.max(((b - a) / span) * 100, 0.15),
          color,
          title,
        };
      };
      const meetings = this.report.meetings.apps.flatMap(app =>
        app.sessions.map(s =>
          seg(s.start, s.end, APP_COLORS[app.app] || '#2563eb', `${appLabel(app.app)} ${formatTime(s.start)}–${formatTime(s.end)}`)
        )
      );
      const remote = this.report.remote.sessions.map(s =>
        seg(s.start, s.end, '#dc2626', `${appLabel(s.tool)} ${formatTime(s.start)}–${formatTime(s.end)}`)
      );
      return [
        { label: 'Meetings', segments: meetings },
        { label: 'Remote control', segments: remote },
      ];
    },
  },
  watch: {
    day() {
      this.$router.replace({ query: { ...this.$route.query, day: this.day } }).catch(() => undefined);
      this.loadReport();
    },
  },
  mounted() {
    this.loadEmployee();
    this.loadReport();
  },
  methods: {
    appLabel,
    formatDateTime,
    formatDuration,
    formatTime,
    share(part: number, total: number) {
      return total ? Math.round((part / total) * 100) : 0;
    },
    shiftDay(delta: number) {
      const [start] = dayRange(this.day);
      start.setDate(start.getDate() + delta);
      const pad = (n: number) => String(n).padStart(2, '0');
      this.day = `${start.getFullYear()}-${pad(start.getMonth() + 1)}-${pad(start.getDate())}`;
    },
    async loadEmployee() {
      try {
        this.employee = await workforce.employee(this.employeeId);
      } catch (e) {
        this.error = apiError(e);
      }
    },
    async loadReport() {
      try {
        const [start, end] = dayRange(this.day);
        this.report = await workforce.employeeReport(this.employeeId, start, end);
        this.error = '';
      } catch (e) {
        this.error = apiError(e);
      }
    },
  },
};
</script>

<style lang="scss">
@import './workforce.scss';
</style>
