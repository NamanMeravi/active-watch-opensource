<template lang="pug">
mixin navNativeDropdown
  b-nav-item-dropdown(v-if="nativeMenuActions.length" right data-testid="navbar-native-menu")
    template(slot="button-content")
      div.d-inline.px-2.px-lg-1
        icon(name="mobile")
        | {{ $t('nav.app') }}
    b-dropdown-item(
      v-for="action in nativeMenuActions"
      :key="action.id"
      href="#"
      @click.prevent="runNativeAction(action.id)"
      :data-testid="'navbar-native-' + action.id"
    )
      icon(:name="action.icon")
      | {{ $t(action.label) }}

mixin navNative
  b-nav-item(
    v-for="action in nativeMenuActions"
    :key="action.id"
    href="#"
    @click.prevent="runNativeAction(action.id)"
    :data-testid="'nav-native-' + action.id"
  )
    div.px-2.px-lg-1
      icon(:name="action.icon")
      | {{ $t(action.label) }}

div.app-navigation
  header.app-topbar
    div.topbar-brand-group
      b-button.sidebar-toggle(
        variant="link"
        :aria-label="sidebarCollapsed ? 'Expand sidebar' : 'Toggle navigation'"
        aria-controls="nav-drawer"
        :aria-expanded="String(drawerOpen)"
        data-testid="nav-drawer-toggle"
        @click="toggleNavigation"
      )
        icon(name="bars")
      router-link.app-brand(to="/workforce/live")
        img(src="/logo.png" alt="")
        span {{ $t('app.name') }}
        b-badge.ml-2(v-if="researchEdition" variant="info" data-testid="research-edition-badge") {{ $t('app.researchEdition') }}

    div.topbar-actions
      b-dropdown.theme-menu(right no-caret variant="light" size="sm" aria-label="Theme options")
        template(slot="button-content")
          icon(:name="themeIcon")
          span.sr-only Theme
        b-dropdown-item(@click="setTheme('light')")
          icon(name="sun")
          |  Light theme
        b-dropdown-item(@click="setTheme('dark')")
          icon(name="moon")
          |  Dark theme
        b-dropdown-item(@click="setTheme('auto')")
          icon(name="desktop")
          |  Use system theme

      b-dropdown.profile-menu(right no-caret variant="light" size="sm")
        template(slot="button-content")
          span.profile-avatar
            icon(name="user")
            span.sr-only Signed-in admin
          span.d-none.d-lg-inline.ml-2 {{ adminName }}
        b-dropdown-text
          span.font-weight-bold {{ adminName }}
          br
          small.text-muted {{ adminRole }}
        b-dropdown-divider
        b-dropdown-item(to="/workforce/live")
          icon(name="home")
          |  Live status
        b-dropdown-item(to="/settings")
          icon(name="cog")
          |  Settings
        b-dropdown-divider
        b-dropdown-item(href="#" @click.prevent="signOut")
          icon(name="sign-out-alt")
          |  Sign out

  aside.app-sidebar.d-none.d-lg-flex(:class="{ 'is-collapsed': sidebarCollapsed }")
    div#nav-collapse.sidebar-content
      b-badge.sidebar-edition(v-if="researchEdition" variant="info" data-testid="research-edition-badge") {{ $t('app.researchEdition') }}
      p.sidebar-section-label Workforce
      nav.sidebar-primary(aria-label="Main navigation")
        router-link.sidebar-link(to="/workforce/live" exact-active-class="is-active")
          icon(name="stream")
          span Live status
        router-link.sidebar-link(to="/workforce/employees" active-class="is-active")
          icon(name="users")
          span Employees
        router-link.sidebar-link(to="/workforce/reports" active-class="is-active")
          icon(name="chart-bar")
          span Reports
        router-link.sidebar-link(to="/workforce/alerts" active-class="is-active")
          icon(name="bell")
          span Alerts
        router-link.sidebar-link(to="/workforce/admins" active-class="is-active" v-if="isAdmin")
          icon(name="user-shield")
          span Admins & audit
        router-link.sidebar-link(to="/buckets" active-class="is-active")
          icon(name="database")
          span Raw data
        router-link.sidebar-link(to="/settings" active-class="is-active")
          icon(name="cog")
          span Settings
      b-nav.sidebar-native-nav(v-if="nativeMenuActions.length" vertical)
        +navNativeDropdown

  b-sidebar#nav-drawer.app-mobile-drawer(
    v-model="drawerOpen"
    title="Navigation"
    backdrop
    lazy
    shadow
    width="min(86vw, 320px)"
    data-testid="nav-drawer"
  )
    div.sidebar-content
      p.sidebar-section-label Workforce
      nav.sidebar-primary(aria-label="Main navigation")
        router-link.sidebar-link(to="/workforce/live" exact-active-class="is-active" @click.native="drawerOpen = false")
          icon(name="stream")
          span Live status
        router-link.sidebar-link(to="/workforce/employees" active-class="is-active" @click.native="drawerOpen = false")
          icon(name="users")
          span Employees
        router-link.sidebar-link(to="/workforce/reports" active-class="is-active" @click.native="drawerOpen = false")
          icon(name="chart-bar")
          span Reports
        router-link.sidebar-link(to="/workforce/alerts" active-class="is-active" @click.native="drawerOpen = false")
          icon(name="bell")
          span Alerts
        router-link.sidebar-link(to="/workforce/admins" active-class="is-active" @click.native="drawerOpen = false" v-if="isAdmin")
          icon(name="user-shield")
          span Admins & audit
        router-link.sidebar-link(to="/buckets" active-class="is-active" @click.native="drawerOpen = false")
          icon(name="database")
          span Raw data
        router-link.sidebar-link(to="/settings" active-class="is-active" @click.native="drawerOpen = false")
          icon(name="cog")
          span Settings
      b-nav.sidebar-native-nav(v-if="nativeMenuActions.length" vertical)
        +navNative
</template>

<style lang="scss" scoped>
.app-navigation {
  --sidebar-width: var(--aw-sidebar-width, 16rem);
}

.app-sidebar.is-collapsed .sidebar-section-label,
.app-sidebar.is-collapsed .sidebar-native-nav {
  display: none;
}

.app-sidebar.is-collapsed .sidebar-link {
  justify-content: center;
  padding-left: 0;
  padding-right: 0;
}

.app-sidebar.is-collapsed .sidebar-link span {
  clip: rect(0, 0, 0, 0);
  clip-path: inset(50%);
  height: 1px;
  overflow: hidden;
  position: absolute;
  white-space: nowrap;
  width: 1px;
}

.app-topbar {
  align-items: center;
  background: #fff;
  border-bottom: 1px solid rgba(71, 85, 105, 0.13);
  box-shadow: 0 0.2rem 0.8rem rgba(15, 23, 42, 0.035);
  display: flex;
  gap: 1.5rem;
  height: var(--aw-navbar-height, 4.25rem);
  justify-content: space-between;
  left: 0;
  padding: 0 1.5rem;
  position: fixed;
  right: 0;
  top: 0;
  z-index: 1030;
}

.topbar-brand-group,
.app-brand,
.topbar-actions {
  align-items: center;
  display: flex;
}

.app-brand {
  color: #182230;
  font-size: 1rem;
  font-weight: 700;
  gap: 0.6rem;
  text-decoration: none;
  white-space: nowrap;
}

.app-brand img {
  height: 1.8rem;
  width: 1.8rem;
}

.sidebar-toggle,
.topbar-icon {
  align-items: center;
  color: #64748b;
  display: inline-flex;
  font-size: 1rem;
  justify-content: center;
  min-height: 2.5rem;
  min-width: 2.5rem;
}

.topbar-actions {
  gap: 0.35rem;
  white-space: nowrap;
}

.profile-avatar {
  align-items: center;
  background: #e8efff;
  border-radius: 50%;
  color: #3158a6;
  display: inline-flex;
  font-size: 0.8rem;
  font-weight: 700;
  height: 1.8rem;
  justify-content: center;
  width: 1.8rem;
}

.app-sidebar {
  background: #fff;
  border-right: 1px solid rgba(71, 85, 105, 0.13);
  bottom: 0;
  flex-direction: column;
  left: 0;
  overflow: hidden;
  padding: 1.5rem 0.85rem;
  position: fixed;
  top: var(--aw-navbar-height, 4.25rem);
  width: var(--sidebar-width);
  z-index: 1020;
  transition: width 150ms ease, padding 150ms ease;
}

.app-sidebar.is-collapsed {
  padding-left: 0.6rem;
  padding-right: 0.6rem;
  width: 4.5rem;
}

.sidebar-content {
  height: 100%;
  overflow-y: auto;
  padding: 0 0.2rem;
}

.sidebar-edition {
  margin: 0.2rem 0.5rem 0.5rem;
}

.sidebar-section-label {
  color: #7a8699;
  font-size: 0.68rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  margin: 0.5rem 0.65rem 0.55rem;
  text-transform: uppercase;
}

.sidebar-primary {
  display: flex;
  flex-direction: column;
  gap: 0.18rem;
}

.sidebar-link {
  align-items: center;
  border-radius: 0.5rem;
  color: #526074;
  display: flex;
  font-size: 0.87rem;
  font-weight: 500;
  gap: 0.75rem;
  min-height: 2.55rem;
  padding: 0.5rem 0.7rem;
  text-decoration: none;
  transition: background-color 120ms ease, color 120ms ease;
}

.sidebar-link .fa-icon {
  color: #8390a3;
  width: 1rem;
}

.sidebar-link:hover,
.sidebar-link.is-active {
  background: #f0f4fa;
  color: #1d4ed8;
  text-decoration: none;
}

.sidebar-link.is-active {
  background: #edf3ff;
  position: relative;
}

.sidebar-link.is-active::before {
  background: #3569d4;
  border-radius: 0 0.2rem 0.2rem 0;
  content: '';
  inset: 0.55rem auto 0.55rem 0;
  position: absolute;
  width: 3px;
}

.sidebar-link.is-active {
  font-weight: 650;
}

.sidebar-link.is-active .fa-icon {
  color: #2563eb;
}

.sidebar-native-nav {
  margin-left: -0.3rem;
}

.sidebar-native-nav ::v-deep .nav-item {
  border-radius: 0.5rem;
  font-size: 0.85rem;
}

.sidebar-native-nav ::v-deep .nav-item:hover,
.sidebar-native-nav ::v-deep .nav-item .nav-link:hover {
  background: #f0f4fa;
}

.sidebar-native-nav ::v-deep .nav-link {
  border-radius: 0.5rem;
  color: #526074;
  padding: 0.55rem 0.65rem;
}

.sidebar-native-nav ::v-deep .dropdown-menu {
  max-height: 65vh;
  overflow-y: auto;
}

@media (max-width: 767.98px) {
  .app-topbar {
    gap: 0.5rem;
    padding: 0 0.75rem;
  }

  .app-brand {
    font-size: 0.9rem;
  }

  .topbar-actions {
    gap: 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .sidebar-link,
  .app-sidebar {
    transition: none;
  }
}
</style>

<script lang="ts">
// only import the icons you use to reduce bundle size
import 'vue-awesome/icons/calendar-day';
import 'vue-awesome/icons/stream';
import 'vue-awesome/icons/cog';
import 'vue-awesome/icons/mobile';
import 'vue-awesome/icons/desktop';
import 'vue-awesome/icons/sync';
import 'vue-awesome/icons/key';
import 'vue-awesome/icons/external-link-alt';
import 'vue-awesome/icons/bars';
import 'vue-awesome/icons/home';
import 'vue-awesome/icons/user';
import 'vue-awesome/icons/shield-alt';
import 'vue-awesome/icons/sun';
import 'vue-awesome/icons/moon';
import 'vue-awesome/icons/sign-out-alt';
import 'vue-awesome/icons/users';
import 'vue-awesome/icons/chart-bar';
import 'vue-awesome/icons/bell';
import 'vue-awesome/icons/user-shield';
import 'vue-awesome/icons/database';

import { mapState } from 'pinia';
import { useSettingsStore } from '~/stores/settings';
import { getCurrentAdmin, getEmployeeAuthStatus, signOutEmployee } from '~/util/employeeAuth';
import { connectNativeBridge, NATIVE_MENU_ACTIONS, NativeBridge } from '~/util/nativeBridge';
import { DARK_THEME_HREF, detectPreferredTheme } from '~/util/theme';

export default {
  name: 'Header',
  data() {
    return {
      researchEdition: typeof AW_RESEARCH_EDITION !== 'undefined' && AW_RESEARCH_EDITION,
      drawerOpen: false,
      sidebarCollapsed: false,
      desktopQuery: null,
      nativeBridge: null as NativeBridge | null,
      nativeActions: [] as string[],
      admin: getCurrentAdmin(),
    };
  },
  computed: {
    adminName(): string {
      return this.admin?.name || this.admin?.username || 'Admin';
    },
    adminRole(): string {
      return this.admin?.role === 'registrar' ? 'Registrar' : 'Administrator';
    },
    isAdmin(): boolean {
      return !this.admin || this.admin.role === 'admin';
    },
    ...mapState(useSettingsStore, ['theme']),
    nativeMenuActions() {
      return NATIVE_MENU_ACTIONS.filter(a => this.nativeActions.includes(a.id));
    },
    themeIcon() {
      if (this.theme === 'dark') return 'moon';
      if (this.theme === 'light') return 'sun';
      return 'desktop';
    },
  },
  watch: {
    drawerOpen(isOpen: boolean) {
      // Lets Android Back dismiss the drawer before leaving the page.
      this.nativeBridge?.reportMenu(isOpen);
    },
    $route() {
      this.drawerOpen = false;
    },
  },
  created() {
    if (!this.admin) {
      getEmployeeAuthStatus()
        .then(status => (this.admin = status.user))
        .catch(() => undefined);
    }
    this.nativeBridge = connectNativeBridge({
      onCapabilities: (actions: string[]) => {
        this.nativeActions = actions;
      },
      onCloseMenu: () => {
        this.drawerOpen = false;
      },
    });
  },
  mounted() {
    // The drawer only exists below the lg breakpoint: close it (and its backdrop)
    // when the viewport grows to desktop width.
    if (typeof window !== 'undefined' && window.matchMedia) {
      this.desktopQuery = window.matchMedia('(min-width: 992px)');
      // Safari < 14 and old WebViews only have the legacy addListener API.
      if (typeof this.desktopQuery.addEventListener === 'function') {
        this.desktopQuery.addEventListener('change', this.onDesktopQueryChange);
      } else if (typeof this.desktopQuery.addListener === 'function') {
        this.desktopQuery.addListener(this.onDesktopQueryChange);
      }
    }
  },
  beforeDestroy() {
    this.nativeBridge?.disconnect();
    if (this.desktopQuery) {
      if (typeof this.desktopQuery.removeEventListener === 'function') {
        this.desktopQuery.removeEventListener('change', this.onDesktopQueryChange);
      } else if (typeof this.desktopQuery.removeListener === 'function') {
        this.desktopQuery.removeListener(this.onDesktopQueryChange);
      }
    }
  },
  methods: {
    async signOut() {
      try {
        await signOutEmployee();
      } catch (_error) {
        // The local token is cleared even when the server cannot be reached.
      }
      await this.$router.replace('/login');
    },
    async setTheme(theme: 'light' | 'dark' | 'auto') {
      await useSettingsStore().update({ theme });

      const detectedTheme = theme === 'auto' ? detectPreferredTheme() : theme;
      document.querySelector(`link[href="${DARK_THEME_HREF}"]`)?.remove();
      if (detectedTheme === 'dark') {
        const themeLink = document.createElement('link');
        themeLink.href = DARK_THEME_HREF;
        themeLink.rel = 'stylesheet';
        document.head.appendChild(themeLink);
      }
    },
    toggleNavigation() {
      if (window.matchMedia && window.matchMedia('(min-width: 992px)').matches) {
        this.sidebarCollapsed = !this.sidebarCollapsed;
        document.documentElement.style.setProperty(
          '--aw-sidebar-width',
          this.sidebarCollapsed ? '4.5rem' : '16rem'
        );
      } else {
        this.drawerOpen = !this.drawerOpen;
      }
    },
    runNativeAction(id: string) {
      this.drawerOpen = false;
      this.nativeBridge?.runAction(id);
    },
    onDesktopQueryChange(e: MediaQueryListEvent) {
      if (e.matches) {
        this.drawerOpen = false;
        this.sidebarCollapsed = false;
        document.documentElement.style.setProperty('--aw-sidebar-width', '16rem');
      }
    },
  },
};
</script>

<style lang="scss" scoped>
.app-navigation ::v-deep .dropdown-toggle::after {
  display: none;
}

.app-navigation ::v-deep .dropdown-menu {
  border: 1px solid rgba(71, 85, 105, 0.14);
  border-radius: 0.65rem;
  box-shadow: 0 0.5rem 1.5rem rgba(15, 23, 42, 0.12);
  font-size: 0.85rem;
}

.app-navigation ::v-deep .dropdown-item {
  min-height: 2.4rem;
}

.app-navigation ::v-deep .dropdown-item .fa-icon {
  color: #778499;
  width: 1rem;
}

.app-mobile-drawer ::v-deep .b-sidebar {
  background: #fff;
}

.app-mobile-drawer ::v-deep .b-sidebar-body {
  padding: 1rem 0.85rem;
}

.app-mobile-drawer ::v-deep .nav-item .nav-link {
  align-items: center;
  display: flex;
  min-height: 2.5rem;
}

@media (max-width: 575.98px) {
  .date-range-menu {
    display: none;
  }
}
</style>
