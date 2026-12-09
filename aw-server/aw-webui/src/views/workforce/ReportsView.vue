<template lang="pug">
div.workforce-page
  header.wf-header
    div
      p.wf-eyebrow Workforce
      h1.wf-title Reports
      p.wf-subtitle Time per employee: activity, meetings (per app, active vs idle), remote control and VPN.
    div.wf-actions
      b-form-radio-group(v-model="period" :options="periods" buttons size="sm" button-variant="outline-primary")
      b-form-input(type="date" v-model="day" size="sm" style="width: 10rem")
      b-button(size="sm" variant="outline-secondary" :disabled="!rows.length" @click="exportCsv") Export CSV

  b-alert(v-if="error" show variant="danger") {{ error }}
  p.text-muted.small {{ rangeLabel }}

  div.wf-tiles(v-if="rows.length")
    div.wf-tile.tile-meeting
      span.wf-tile-value {{ formatDuration(sum('meeting_seconds')) }}
      span.wf-tile-label Team time in meetings
    div.wf-tile.tile-meeting
      span.wf-tile-value {{ formatDuration(sum('meeting_active_seconds')) }}
      span.wf-tile-label Active in meetings
    div.wf-tile.tile-active
      span.wf-tile-value {{ formatDuration(sum('active_seconds')) }}
      span.wf-tile-label Team active time
    div.wf-tile.tile-remote
      span.wf-tile-value {{ formatDuration(sum('remote_seconds')) }}
      span.wf-tile-label Remote-controlled

  b-card.wf-card(v-if="appTotals.length" header="Meeting time by app (team)")
    div.d-flex.align-items-center.mb-2(v-for="a in appTotals" :key="a.app")
      span(style="width: 11rem") {{ appLabel(a.app) }}
      div.wf-bar.flex-grow-1.mr-2
        span(:style="{ width: a.pct + '%' }")
      small(style="width: 7rem") {{ formatDuration(a.seconds) }} ({{ a.pct }}%)

  b-card.wf-card(no-body)
    b-table.wf-table.mb-0(
      :items="rows"
      :fields="fields"
      :busy="loading"
      small
      responsive
      hover
      show-empty
      empty-text="No employees registered."
      sort-by="meeting_seconds"
      sort-desc
      @row-clicked="openEmployee"
    )
      template(#cell(employee)="{ item }")
        div.font-weight-bold {{ item.employee.name }}
        small.text-muted {{ item.employee.id }}{{ item.employee.department ? ' · ' + item.employee.department : '' }}
      template(#cell(active_seconds)="{ item }") {{ formatDuration(item.active_seconds) }}
      template(#cell(afk_seconds)="{ item }") {{ formatDuration(item.afk_seconds) }}
      template(#cell(meeting_seconds)="{ item }")
        b {{ formatDuration(item.meeting_seconds) }}
        div
          small.text-muted(v-for="(s, app) in item.meeting_apps" :key="app") {{ appLabel(app) }} {{ formatDuration(s) }}&nbsp;
      template(#cell(meeting_active_seconds)="{ item }") {{ formatDuration(item.meeting_active_seconds) }}
      template(#cell(remote_seconds)="{ item }")
        span(:class="{ 'text-danger font-weight-bold': item.remote_seconds > 0 }") {{ formatDuration(item.remote_seconds) }}
      template(#cell(vpn_seconds)="{ item }") {{ formatDuration(item.vpn_seconds) }}
</template>

<script lang="ts">
import {
  TeamRow,
  apiError,
  appLabel,
  dayRange,
  downloadText,
  formatDuration,
  todayString,
  toCsv,
  workforce,
} from '~/util/workforce';

export default {
  name: 'ReportsView',
  data() {
    return {
      period: 'day',
      periods: [
        { text: 'Day', value: 'day' },
        { text: 'Week', value: 'week' },
        { text: 'Month', value: 'month' },
      ],
      day: todayString(),
      rows: [] as TeamRow[],
      loading: false,
      error: '',
      fields: [
        { key: 'employee', label: 'Employee' },
        { key: 'active_seconds', label: 'Active', sortable: true },
        { key: 'afk_seconds', label: 'AFK', sortable: true },
        { key: 'meetings', label: 'Meetings', sortable: true },
        { key: 'meeting_seconds', label: 'Meeting time', sortable: true },
        { key: 'meeting_active_seconds', label: 'Active in meetings', sortable: true },
        { key: 'remote_seconds', label: 'Remote control', sortable: true },
        { key: 'vpn_seconds', label: 'VPN', sortable: true },
      ],
    };
  },
  computed: {
    range(): [Date, Date] {
      const [start, end] = dayRange(this.day);
      if (this.period === 'week') {
        const monday = (start.getDay() + 6) % 7;
        start.setDate(start.getDate() - monday);
        end.setTime(start.getTime());
        end.setDate(start.getDate() + 7);
      } else if (this.period === 'month') {
        start.setDate(1);
        end.setTime(start.getTime());
        end.setMonth(start.getMonth() + 1);
      }
      return [start, end];
    },
    rangeLabel(): string {
      const [start, end] = this.range;
      const last = new Date(end.getTime() - 1);
      return start.toDateString() === last.toDateString()
        ? start.toDateString()
        : `${start.toDateString()} – ${last.toDateString()}`;
    },
    appTotals(): { app: string; seconds: number; pct: number }[] {
      const totals: Record<string, number> = {};
      this.rows.forEach((r: TeamRow) =>
        Object.entries(r.meeting_apps).forEach(([app, s]) => (totals[app] = (totals[app] || 0) + s))
      );
      const all = Object.values(totals).reduce((a, b) => a + b, 0);
      return Object.entries(totals)
        .map(([app, seconds]) => ({ app, seconds, pct: all ? Math.round((seconds / all) * 100) : 0 }))
        .sort((a, b) => b.seconds - a.seconds);
    },
  },
  watch: {
    period: 'load',
    day: 'load',
  },
  mounted() {
    this.load();
  },
  methods: {
    appLabel,
    formatDuration,
    sum(key: keyof TeamRow): number {
      return this.rows.reduce((total: number, r: TeamRow) => total + (r[key] as number), 0);
    },
    async load() {
      this.loading = true;
      try {
        const [start, end] = this.range;
        this.rows = (await workforce.teamReport(start, end)).employees;
        this.error = '';
      } catch (e) {
        this.error = apiError(e);
      } finally {
        this.loading = false;
      }
    },
    openEmployee(row: TeamRow) {
      this.$router.push({
        path: '/workforce/employees/' + encodeURIComponent(row.employee.id),
        query: { day: this.day },
      });
    },
    exportCsv() {
      const apps = this.appTotals.map((a: { app: string }) => a.app);
      const hours = (s: number) => (s / 3600).toFixed(2);
      const header = ['Employee ID', 'Name', 'Department', 'Active h', 'AFK h', 'Meetings',
        'Meeting h', 'Active in meetings h', ...apps.map((a: string) => `${appLabel(a)} h`),
        'Remote control h', 'VPN h'];
      const body = this.rows.map((r: TeamRow) => [
        r.employee.id, r.employee.name, r.employee.department || '', hours(r.active_seconds),
        hours(r.afk_seconds), r.meetings, hours(r.meeting_seconds),
        hours(r.meeting_active_seconds), ...apps.map((a: string) => hours(r.meeting_apps[a] || 0)),
        hours(r.remote_seconds), hours(r.vpn_seconds),
      ]);
      const [start] = this.range;
      downloadText(`workforce-${this.period}-${start.toISOString().slice(0, 10)}.csv`,
        toCsv([header, ...body]));
    },
  },
};
</script>

<style lang="scss">
@import './workforce.scss';
</style>
