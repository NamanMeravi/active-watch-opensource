<template lang="pug">
div.workforce-page
  header.wf-header
    div
      p.wf-eyebrow Workforce
      h1.wf-title Alerts
      p.wf-subtitle
        | IP mismatches, unregistered PCs, PCs waiting for approval, remote control during meetings
        | and PCs that are on while the agent is not running.
    div.wf-actions
      b-form-checkbox(v-model="showResolved" switch) Show resolved
      b-button(size="sm" variant="primary" @click="load") Refresh

  b-alert(v-if="error" show variant="danger") {{ error }}

  b-card.wf-card(no-body)
    b-table.wf-table.mb-0(
      :items="alerts"
      :fields="fields"
      :busy="loading"
      small
      responsive
      show-empty
      empty-text="No alerts. All good."
    )
      template(#cell(kind)="{ item }")
        b-badge(:variant="variant(item.kind)") {{ label(item.kind) }}
      template(#cell(message)="{ item }")
        div {{ item.message }}
        small.text-muted(v-if="item.count > 1") {{ item.count }} times
      template(#cell(employee_id)="{ item }")
        router-link(v-if="item.employee_id" :to="'/workforce/employees/' + encodeURIComponent(item.employee_id)") {{ item.employee_id }}
        span.text-muted(v-else) —
      template(#cell(last_at)="{ item }") {{ formatDateTime(item.last_at) }}
      template(#cell(actions)="{ item }")
        router-link.btn.btn-sm.btn-outline-success.mr-1(
          v-if="item.kind === 'device_pending' || item.kind === 'unregistered_pc'"
          to="/workforce/employees"
        ) {{ item.kind === 'device_pending' ? 'Approve…' : 'Register…' }}
        b-button(v-if="!item.resolved" size="sm" variant="outline-secondary" @click="resolve(item)") Resolve
        small.text-muted(v-else) resolved
</template>

<script lang="ts">
import { Alert, apiError, formatDateTime, workforce } from '~/util/workforce';

const LABELS: Record<string, [string, string]> = {
  ip_mismatch: ['IP mismatch', 'danger'],
  unregistered_pc: ['Unregistered PC', 'warning'],
  device_pending: ['Approval needed', 'warning'],
  device_reassigned: ['PC reassigned', 'info'],
  remote_during_meeting: ['Remote control in meeting', 'danger'],
  agent_not_running: ['Agent not running', 'warning'],
};

export default {
  name: 'AlertsView',
  data() {
    return {
      alerts: [] as Alert[],
      showResolved: false,
      loading: false,
      error: '',
      fields: [
        { key: 'kind', label: 'Type' },
        { key: 'message', label: 'Details' },
        { key: 'employee_id', label: 'Employee' },
        { key: 'last_at', label: 'Last seen' },
        { key: 'actions', label: '' },
      ],
    };
  },
  watch: { showResolved: 'load' },
  mounted() {
    this.load();
  },
  methods: {
    formatDateTime,
    label(kind: string) {
      return (LABELS[kind] || [kind])[0];
    },
    variant(kind: string) {
      return (LABELS[kind] || [kind, 'secondary'])[1];
    },
    async load() {
      this.loading = true;
      try {
        this.alerts = await workforce.alerts(this.showResolved);
        this.error = '';
      } catch (e) {
        this.error = apiError(e);
      } finally {
        this.loading = false;
      }
    },
    async resolve(alert: Alert) {
      try {
        await workforce.resolveAlert(alert.id);
        await this.load();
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
