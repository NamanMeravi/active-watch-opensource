<template lang="pug">
section.login-page
  section.login-card(aria-labelledby="login-title")
    div.login-brand
      img(src="/logo.png" alt="")
      span ActivityWatch
    div.login-mark
      icon(name="shield-alt")
    p.login-eyebrow Workforce admin dashboard
    h1#login-title {{ configured ? 'Admin sign in' : 'Create the first admin' }}
    p.login-description(v-if="configured") Sign in to see your team's live status and reports.
    p.login-description(v-else) No admin exists yet. Create one here; this works only on the server PC itself.

    b-alert(v-if="error" show variant="danger" role="alert") {{ error }}
    div(v-if="loading" class="login-loading" role="status") Checking sign-in configuration…
    form(v-else @submit.prevent="submit")
      b-form-group(v-if="!configured" label="Your name" label-for="employee-name")
        b-form-input#employee-name(
          v-model.trim="name"
          autocomplete="name"
          required
          maxlength="120"
          placeholder="Enter your name"
        )
      b-form-group(label="Username" label-for="admin-username")
        b-form-input#admin-username(
          v-model.trim="username"
          autocomplete="username"
          required
          minlength="3"
          maxlength="64"
          placeholder="e.g. admin"
        )
      b-form-group(:label="configured ? 'Password' : 'Create a password'" label-for="employee-password")
        b-form-input#employee-password(
          v-model="password"
          type="password"
          :autocomplete="configured ? 'current-password' : 'new-password'"
          required
          minlength="10"
          maxlength="256"
          placeholder="At least 10 characters"
        )
      b-form-group(v-if="!configured" label="Confirm password" label-for="employee-password-confirm")
        b-form-input#employee-password-confirm(
          v-model="passwordConfirm"
          type="password"
          autocomplete="new-password"
          required
          minlength="10"
          maxlength="256"
          placeholder="Enter the password again"
        )
      b-button.login-submit(type="submit" variant="primary" block :disabled="submitting")
        | {{ submitting ? 'Please wait…' : configured ? 'Sign in' : 'Create account' }}
    p.login-footnote(v-if="!configured") Passwords are stored only as hashes in the server's MongoDB database. Further admins and HR registrars are added from the dashboard.
</template>

<style lang="scss" scoped>
.login-page {
  align-items: center;
  background: radial-gradient(ellipse at 18% 0, rgba(37, 99, 235, 0.1), transparent 38%), #f5f7fb;
  display: flex;
  justify-content: center;
  min-height: 100vh;
  padding: 1.5rem;
}

.login-card {
  background: #fff;
  border: 1px solid #e6eaf0;
  border-radius: 1.1rem;
  box-shadow: 0 1.25rem 3.5rem rgba(23, 37, 61, 0.09);
  max-width: 27rem;
  padding: 2.4rem;
  width: 100%;
}

.login-brand {
  align-items: center;
  color: #172338;
  display: flex;
  font-size: 0.95rem;
  font-weight: 700;
  gap: 0.6rem;
  margin-bottom: 2.2rem;
}

.login-brand img {
  height: 1.75rem;
  width: 1.75rem;
}

.login-mark {
  align-items: center;
  background: #edf3ff;
  border-radius: 0.8rem;
  color: #2563eb;
  display: flex;
  font-size: 1.15rem;
  height: 2.8rem;
  justify-content: center;
  margin-bottom: 1.1rem;
  width: 2.8rem;
}

.login-eyebrow {
  color: #64748b;
  font-size: 0.74rem;
  font-weight: 700;
  letter-spacing: 0.07em;
  margin-bottom: 0.45rem;
  text-transform: uppercase;
}

h1 {
  color: #182230;
  font-size: 1.65rem;
  font-weight: 750;
  letter-spacing: -0.035em;
  margin-bottom: 0.45rem;
}

.login-description,
.login-footnote {
  color: #637083;
  font-size: 0.88rem;
  line-height: 1.55;
}

.login-description {
  margin-bottom: 1.7rem;
}

.login-footnote {
  font-size: 0.76rem;
  margin: 1.1rem 0 0;
}

.login-submit {
  font-weight: 650;
  margin-top: 0.35rem;
  min-height: 2.8rem;
}

.login-loading {
  color: #637083;
  padding: 1rem 0;
}

@media (max-width: 575.98px) {
  .login-card {
    padding: 1.6rem;
  }
}
</style>

<script lang="ts">
import 'vue-awesome/icons/shield-alt';
import { getEmployeeAuthStatus, setupEmployeeAccount, signInEmployee } from '~/util/employeeAuth';

function errorMessage(error: any): string {
  return (
    error?.response?.data?.error ||
    'Could not reach the sign-in service. Check the server and database configuration.'
  );
}

export default {
  name: 'Login',
  data() {
    return {
      configured: false,
      loading: true,
      submitting: false,
      name: '',
      username: '',
      password: '',
      passwordConfirm: '',
      error: '',
    };
  },
  async created() {
    try {
      const authStatus = await getEmployeeAuthStatus();
      this.configured = authStatus.configured;
      if (authStatus.authenticated) await this.$router.replace('/workforce/live');
    } catch (error) {
      this.error = errorMessage(error);
    } finally {
      this.loading = false;
    }
  },
  methods: {
    async submit() {
      this.error = '';
      if (!this.configured && this.password !== this.passwordConfirm) {
        this.error = 'The passwords do not match.';
        return;
      }

      this.submitting = true;
      try {
        if (this.configured) await signInEmployee(this.username, this.password);
        else await setupEmployeeAccount(this.name, this.username, this.password);
        const redirect = this.$route.query.redirect;
        const target =
          typeof redirect === 'string' && redirect.startsWith('/') && !redirect.startsWith('//')
            ? redirect
            : '/workforce/live';
        await this.$router.replace(target);
      } catch (error) {
        this.error = errorMessage(error);
      } finally {
        this.submitting = false;
      }
    },
  },
};
</script>
