<template lang="pug">
div.workforce-page
  header.wf-header
    div
      p.wf-eyebrow Workforce
      h1.wf-title Employees
      p.wf-subtitle
        | Register employees on their behalf with their PC's IP address. The agent on that PC
        | is recognised automatically - employees never sign in.
    div.wf-actions
      b-form-input.wf-search(v-model.trim="filter" placeholder="Search" size="sm")
      b-button(size="sm" variant="primary" @click="openCreate") + Add employee

  b-alert(v-if="error" show variant="danger" dismissible @dismissed="error = ''") {{ error }}
  b-alert(v-if="notice" show variant="success" dismissible @dismissed="notice = ''") {{ notice }}

  b-card.wf-card(no-body)
    div.wf-empty(v-if="!loading && !employees.length") No employees registered yet.
    b-table.wf-table.mb-0(
      v-else
      :items="filtered"
      :fields="fields"
      :busy="loading"
      hover
      responsive
      small
      primary-key="id"
    )
      template(#cell(id)="{ item }")
        router-link.font-weight-bold(:to="'/workforce/employees/' + encodeURIComponent(item.id)") {{ item.id }}
      template(#cell(name)="{ item }")
        div {{ item.name }}
        small.text-muted {{ item.department || '' }}
      template(#cell(pc)="{ item }")
        div {{ item.pc_ip }}
        small.text-muted {{ item.pc_name || '' }}
      template(#cell(devices)="{ item }")
        div(v-if="!item.devices.length")
          small.text-muted Agent not installed yet
        div.device-line(v-for="d in item.devices" :key="d.client_id")
          b-badge.mr-1(:variant="deviceVariant(d.status)") {{ d.status }}
          span {{ d.hostname }}
          small.text-muted  · {{ d.windows_user || '?' }} · last seen {{ formatDateTime(d.last_seen) }}
          span.ml-2
            b-button(v-if="d.status !== 'active'" size="sm" variant="outline-success" @click="approve(d)") Approve
            b-button(v-if="d.status !== 'revoked'" size="sm" variant="outline-danger" @click="revoke(d)") Revoke
      template(#cell(registered)="{ item }")
        div {{ item.registered_by || '—' }}
        small.text-muted {{ formatDateTime(item.registered_at) }}
      template(#cell(status)="{ item }")
        b-badge(:variant="item.status === 'active' ? 'success' : 'secondary'") {{ item.status }}
      template(#cell(actions)="{ item }")
        b-button(size="sm" variant="outline-primary" @click="openEdit(item)") Edit

  b-modal#employee-modal(
    v-model="modalOpen"
    :title="editing ? 'Edit ' + editing.id : 'Register an employee'"
    :ok-title="editing ? 'Save' : 'Register'"
    :ok-disabled="saving"
    @ok.prevent="save"
  )
    b-alert(v-if="formError" show variant="danger") {{ formError }}
    b-form(@submit.prevent="save")
      b-form-group(label="Employee ID" label-for="f-id" description="e.g. EMP-1023 (cannot be changed later)")
        b-form-input#f-id(v-model.trim="form.id" :disabled="!!editing" required maxlength="64")
      b-form-group(label="Full name" label-for="f-name")
        b-form-input#f-name(v-model.trim="form.name" required maxlength="120")
      b-form-group(label="Department" label-for="f-dept")
        b-form-input#f-dept(v-model.trim="form.department" maxlength="120")
      b-form-group(label="PC IP address" label-for="f-ip" description="The fixed IP of this employee's company PC, e.g. 192.168.1.23")
        b-form-input#f-ip(v-model.trim="form.pc_ip" required placeholder="192.168.1.23")
      b-form-group(label="PC name (optional)" label-for="f-pc")
        b-form-input#f-pc(v-model.trim="form.pc_name" maxlength="255")
      b-form-group(v-if="editing" label="Status")
        b-form-radio-group(v-model="form.status" :options="['active', 'disabled']")
</template>

<script lang="ts">
import { Device, Employee, apiError, formatDateTime, workforce } from '~/util/workforce';

const emptyForm = () => ({
  id: '',
  name: '',
  department: '',
  pc_ip: '',
  pc_name: '',
  status: 'active',
});

export default {
  name: 'EmployeesView',
  data() {
    return {
      employees: [] as Employee[],
      loading: false,
      error: '',
      notice: '',
      filter: '',
      modalOpen: false,
      editing: null as Employee | null,
      form: emptyForm(),
      formError: '',
      saving: false,
      fields: [
        { key: 'id', label: 'ID', sortable: true },
        { key: 'name', label: 'Name', sortable: true },
        { key: 'pc', label: 'PC IP / name' },
        { key: 'devices', label: 'Agent' },
        { key: 'registered', label: 'Registered by' },
        { key: 'status', label: 'Status' },
        { key: 'actions', label: '' },
      ],
    };
  },
  computed: {
    filtered(): Employee[] {
      const q = this.filter.toLowerCase();
      if (!q) return this.employees;
      return this.employees.filter((e: Employee) =>
        [e.id, e.name, e.department, e.pc_ip, e.pc_name]
          .filter(Boolean)
          .some(v => String(v).toLowerCase().includes(q))
      );
    },
  },
  mounted() {
    this.load();
  },
  methods: {
    formatDateTime,
    deviceVariant(status: string) {
      return status === 'active' ? 'success' : status === 'pending' ? 'warning' : 'danger';
    },
    async load() {
      this.loading = true;
      try {
        this.employees = await workforce.employees();
      } catch (e) {
        this.error = apiError(e);
      } finally {
        this.loading = false;
      }
    },
    openCreate() {
      this.editing = null;
      this.form = emptyForm();
      this.formError = '';
      this.modalOpen = true;
    },
    openEdit(employee: Employee) {
      this.editing = employee;
      this.form = {
        id: employee.id,
        name: employee.name,
        department: employee.department || '',
        pc_ip: employee.pc_ip,
        pc_name: employee.pc_name || '',
        status: employee.status,
      };
      this.formError = '';
      this.modalOpen = true;
    },
    async save() {
      this.saving = true;
      this.formError = '';
      try {
        if (this.editing) {
          const { name, department, pc_ip, pc_name, status } = this.form;
          await workforce.updateEmployee(this.editing.id, {
            name,
            department,
            pc_ip,
            pc_name,
            status,
          } as Partial<Employee>);
          this.notice = `Saved ${this.editing.id}.`;
        } else {
          const created = await workforce.createEmployee(this.form as Partial<Employee>);
          this.notice =
            `Registered ${created.id}. Install the agent on the PC with IP ${created.pc_ip}: ` +
            `aw-agent run --server ${window.location.origin}`;
        }
        this.modalOpen = false;
        await this.load();
      } catch (e) {
        this.formError = apiError(e);
      } finally {
        this.saving = false;
      }
    },
    async approve(device: Device) {
      try {
        await workforce.approveDevice(device.client_id);
        await this.load();
      } catch (e) {
        this.error = apiError(e);
      }
    },
    async revoke(device: Device) {
      if (!window.confirm(`Revoke ${device.hostname}? Its data will be rejected until approved again.`))
        return;
      try {
        await workforce.revokeDevice(device.client_id);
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
.device-line {
  white-space: nowrap;
}
.device-line .btn {
  padding: 0 0.4rem;
  font-size: 0.75rem;
  margin-left: 0.25rem;
}
</style>
