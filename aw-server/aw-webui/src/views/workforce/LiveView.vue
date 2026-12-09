<template lang="pug">
div.workforce-page
  header.wf-header
    div
      p.wf-eyebrow Workforce
      h1.wf-title Live status
      p.wf-subtitle Who is online, active, in a meeting or being remote-controlled right now. Refreshes every 10 seconds.
    div.wf-actions
      b-form-input.wf-search(v-model.trim="filter" placeholder="Search name, ID, department, IP" size="sm")
      b-button(size="sm" variant="primary" :disabled="loading" @click="load") {{ loading ? 'Refreshing…' : 'Refresh' }}

  b-alert(v-if="error" show variant="danger") {{ error }}

  div.wf-tiles
    div.wf-tile(v-for="tile in tiles" :key="tile.key" :class="'tile-' + tile.key")
      span.wf-tile-value {{ tile.value }}
      span.wf-tile-label {{ tile.label }}

  b-card.wf-card(no-body)
    div.wf-empty(v-if="!loading && !rows.length")
      | No employees yet.
      router-link(to="/workforce/employees")  Register the first employee
      | .
    b-table.wf-table.mb-0(
      v-else
      :items="filteredRows"
      :fields="fields"
      :busy="loading && !rows.length"
      hover
      responsive
      small
      primary-key="employee.id"
      @row-clicked="row => $router.push('/workforce/employees/' + encodeURIComponent(row.employee.id))"
    )
      template(#cell(employee)="{ item }")
        div.font-weight-bold {{ item.employee.name }}
        small.text-muted {{ item.employee.id }}{{ item.employee.department ? ' · ' + item.employee.department : '' }}
      template(#cell(status)="{ item }")
        b-badge(:variant="statusOf(item).variant") {{ statusOf(item).label }}
        div
          small.text-muted(v-if="item.online && item.activity_since") since {{ formatTime(item.activity_since) }}
          small.text-muted(v-else-if="!item.online && item.last_seen") last seen {{ formatDateTime(item.last_seen) }}
      template(#cell(meeting)="{ item }")
        span(v-if="item.meeting")
          b 🎥 {{ appLabel(item.meeting.app) }}
          div
            small.text-muted {{ formatTime(item.meeting.since) }} · {{ formatDuration(elapsed(item.meeting.since)) }}
        span.text-muted(v-else) —
      template(#cell(remote)="{ item }")
        span(v-if="item.remote")
          b.text-danger 🖥 {{ appLabel(item.remote.tool) }}
          div
            small.text-muted
              | {{ item.remote.client_name || item.remote.client_ip || item.remote.confidence }}
              | · {{ formatDuration(elapsed(item.remote.since)) }}
        span.text-muted(v-else) —
      template(#cell(vpn)="{ item }")
        span(v-if="item.vpn")
          | 🔒 {{ item.vpn.product }}
          div
            small.text-muted {{ item.vpn.tunnel || '' }} {{ item.vpn.approved ? '· approved' : '· not approved' }}
        span.text-muted(v-else) —
      template(#cell(pc)="{ item }")
        div {{ item.device ? item.device.hostname : (item.employee.pc_name || '—') }}
        small.text-muted {{ item.employee.pc_ip }}
          span.text-danger(v-if="item.device && item.device.last_ip && item.device.last_ip !== item.employee.pc_ip")  (seen {{ item.device.last_ip }})
</template>

<script lang="ts">
import {
  LiveRow,
  apiError,
  appLabel,
  formatDateTime,
  formatDuration,
  formatTime,
  workforce,
} from '~/util/workforce';

export default {
  name: 'LiveView',
  data() {
    return {
      rows: [] as LiveRow[],
      loading: false,
      error: '',
      filter: '',
      now: Date.now(),
      timers: [] as number[],
      fields: [
        { key: 'employee', label: 'Employee' },
        { key: 'status', label: 'Status' },
        { key: 'meeting', label: 'Meeting' },
        { key: 'remote', label: 'Remote control' },
        { key: 'vpn', label: 'VPN' },
        { key: 'pc', label: 'PC' },
      ],
    };
  },
  computed: {
    filteredRows(): LiveRow[] {
      const q = this.filter.toLowerCase();
      if (!q) return this.rows;
      return this.rows.filter((r: LiveRow) =>
        [r.employee.id, r.employee.name, r.employee.department, r.employee.pc_ip]
          .filter(Boolean)
          .some(v => String(v).toLowerCase().includes(q))
      );
    },
    tiles(): { key: string; label: string; value: number }[] {
      const rows: LiveRow[] = this.rows;
      return [
        { key: 'online', label: 'Online', value: rows.filter(r => r.online).length },
        { key: 'active', label: 'Active', value: rows.filter(r => r.activity === 'active').length },
        { key: 'meeting', label: 'In a meeting', value: rows.filter(r => r.meeting).length },
        { key: 'remote', label: 'Remote-controlled', value: rows.filter(r => r.remote).length },
        { key: 'offline', label: 'Offline', value: rows.filter(r => !r.online).length },
      ];
    },
  },
  mounted() {
    this.load();
    this.timers.push(window.setInterval(() => this.load(), 10000));
    this.timers.push(window.setInterval(() => (this.now = Date.now()), 1000));
  },
  beforeDestroy() {
    this.timers.forEach((t: number) => window.clearInterval(t));
  },
  methods: {
    appLabel,
    formatDateTime,
    formatDuration,
    formatTime,
    async load() {
      this.loading = true;
      try {
        this.rows = (await workforce.live()).employees;
        this.error = '';
      } catch (e) {
        this.error = apiError(e);
      } finally {
        this.loading = false;
      }
    },
    elapsed(since: string | null): number | null {
      if (!since) return null;
      return (this.now - new Date(since).getTime()) / 1000;
    },
    statusOf(row: LiveRow): { label: string; variant: string } {
      if (row.employee.status === 'disabled') return { label: 'Disabled', variant: 'secondary' };
      if (!row.registered_devices) return { label: 'Agent not installed', variant: 'light' };
      if (!row.online) {
        if (row.pc_reachable === true) return { label: 'PC on, agent off', variant: 'warning' };
        return { label: 'Offline', variant: 'secondary' };
      }
      if (row.activity === 'active') return { label: 'Active', variant: 'success' };
      if (row.activity === 'afk') return { label: 'Away (AFK)', variant: 'info' };
      return { label: 'Online', variant: 'success' };
    },
  },
};
</script>

<style lang="scss">
@import './workforce.scss';
</style>
