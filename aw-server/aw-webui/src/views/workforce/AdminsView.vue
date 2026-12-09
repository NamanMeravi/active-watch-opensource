<template lang="pug">
div.workforce-page
  header.wf-header
    div
      p.wf-eyebrow Workforce
      h1.wf-title Admins &amp; audit log
      p.wf-subtitle
        | Admins manage everything. Registrars (e.g. HR or managers) can register employees and see
        | reports, but cannot manage admins or read the audit log.

  b-alert(v-if="error" show variant="danger" dismissible @dismissed="error = ''") {{ error }}
  b-alert(v-if="notice" show variant="success" dismissible @dismissed="notice = ''") {{ notice }}

  b-tabs(content-class="mt-3")
    b-tab(title="Admins & registrars" active)
      b-card.wf-card(header="Add an admin or registrar")
        b-form.form-row(@submit.prevent="create")
          b-col(md="3")
            b-form-input(v-model.trim="form.name" placeholder="Full name" required)
          b-col(md="2")
            b-form-input(v-model.trim="form.username" placeholder="Username" required minlength="3")
          b-col(md="3")
            b-form-input(v-model="form.password" type="password" placeholder="Password (10+ chars)" required minlength="10" autocomplete="new-password")
          b-col(md="2")
            b-form-select(v-model="form.role" :options="['registrar', 'admin']")
          b-col(md="2")
            b-button(type="submit" variant="primary" block :disabled="saving") Add
      b-card.wf-card(no-body)
        b-table.wf-table.mb-0(:items="admins" :fields="adminFields" small responsive)
          template(#cell(role)="{ item }")
            b-badge(:variant="item.role === 'admin' ? 'primary' : 'info'") {{ item.role }}
          template(#cell(created_at)="{ item }") {{ formatDateTime(item.created_at) }}

    b-tab(title="Audit log" @click="loadAudit")
      b-card.wf-card(no-body)
        b-table.wf-table.mb-0(
          :items="audit"
          :fields="auditFields"
          small
          responsive
          show-empty
          empty-text="No audit entries yet."
        )
          template(#cell(at)="{ item }") {{ formatDateTime(item.at) }}
          template(#cell(who)="{ item }") {{ item.actor || (item.device ? 'PC ' + item.device : '—') }}
          template(#cell(details)="{ item }")
            small.text-muted {{ describe(item.details) }}
</template>

<script lang="ts">
import { AdminUser, AuditEntry, apiError, formatDateTime, workforce } from '~/util/workforce';

export default {
  name: 'AdminsView',
  data() {
    return {
      admins: [] as AdminUser[],
      audit: [] as AuditEntry[],
      form: { name: '', username: '', password: '', role: 'registrar' },
      saving: false,
      error: '',
      notice: '',
      adminFields: [
        { key: 'username', label: 'Username' },
        { key: 'name', label: 'Name' },
        { key: 'role', label: 'Role' },
        { key: 'created_by', label: 'Created by' },
        { key: 'created_at', label: 'Created' },
      ],
      auditFields: [
        { key: 'at', label: 'When' },
        { key: 'who', label: 'Who' },
        { key: 'action', label: 'Action' },
        { key: 'target', label: 'Target' },
        { key: 'details', label: 'Details' },
        { key: 'ip', label: 'From IP' },
      ],
    };
  },
  mounted() {
    this.loadAdmins();
  },
  methods: {
    formatDateTime,
    describe(details: Record<string, unknown>) {
      return Object.entries(details || {})
        .map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`)
        .join(', ');
    },
    async loadAdmins() {
      try {
        this.admins = await workforce.admins();
      } catch (e) {
        this.error = apiError(e);
      }
    },
    async loadAudit() {
      try {
        this.audit = await workforce.audit();
      } catch (e) {
        this.error = apiError(e);
      }
    },
    async create() {
      this.saving = true;
      try {
        const created = await workforce.createAdmin(this.form);
        this.notice = `Added ${created.role} ${created.username}.`;
        this.form = { name: '', username: '', password: '', role: 'registrar' };
        await this.loadAdmins();
      } catch (e) {
        this.error = apiError(e);
      } finally {
        this.saving = false;
      }
    },
  },
};
</script>

<style lang="scss">
@import './workforce.scss';
</style>
