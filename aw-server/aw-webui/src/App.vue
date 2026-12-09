<template lang="pug">
div#wrapper(v-if="loaded")
  aw-header(v-if="$route.path !== '/login'")

  div.app-body(:class="{ 'auth-page': $route.path === '/login' }")
    div.aw-content(:class="{ 'container': !fullContainer, 'container-fluid': fullContainer, 'auth-content': $route.path === '/login' }" :style="contentStyle").px-0.px-md-2
      main.aw-container.my-sm-3.mb-3.p-3(:class="{ 'auth-container': $route.path === '/login' }")
        error-boundary
          user-satisfaction-poll(v-if="$route.path !== '/login'")
          new-release-notification(v-if="isNewReleaseCheckEnabled && $route.path !== '/login'")
          router-view

    aw-footer(v-if="$route.path !== '/login'")
</template>

<style scoped>
.app-body {
  display: flex;
  flex-direction: column;
  margin-left: var(--aw-sidebar-width, 16rem);
  min-height: 100vh;
  padding-top: var(--aw-navbar-height, 4.25rem);
  transition: margin-left 150ms ease;
}

.aw-content {
  flex: 1 0 auto;
  margin-left: auto;
  margin-right: auto;
  max-width: 100%;
}

.aw-container {
  background: transparent;
  border: 0;
  border-radius: 0;
  padding: 1.75rem !important;
}

.app-body.auth-page {
  margin-left: 0;
  padding-top: 0;
}

.aw-content.auth-content {
  max-width: none;
  width: 100%;
}

.aw-container.auth-container {
  margin: 0 !important;
  max-width: none;
  padding: 0 !important;
}

@media (max-width: 991.98px) {
  .app-body {
    margin-left: 0;
  }
}

@media (max-width: 575.98px) {
  .aw-container {
    padding: 1rem !important;
  }
}

@media (prefers-reduced-motion: reduce) {
  .app-body {
    transition: none;
  }
}
</style>

<script lang="ts">
import { useSettingsStore } from '~/stores/settings';
import { useServerStore } from '~/stores/server';
import { DARK_THEME_HREF, detectPreferredTheme } from '~/util/theme';
// if vite is used, you can import css file as module
//import darkCssUrl from '../static/dark.css?url';
//import darkCssContent from '../static/dark.css?inline';

export default {
  data: function () {
    return {
      activityViews: [],
      isNewReleaseCheckEnabled: !process.env.VUE_APP_ON_ANDROID,
      loaded: false,
    };
  },

  computed: {
    fullContainer() {
      return this.$route.meta.fullContainer;
    },
    contentStyle() {
      if (this.$route.path === '/login') return {};
      const width = useSettingsStore().contentWidth;
      // A max-width plus 100% width cannot grow beyond the viewport. Keep
      // Bootstrap's route-specific breakpoints untouched in automatic mode.
      return width === 0 ? {} : { maxWidth: `${width}px`, width: '100%' };
    },
  },

  async beforeCreate() {
    // Get Theme From LocalStorage
    const settingsStore = useSettingsStore();
    try {
      await settingsStore.ensureLoaded();
    } catch (e) {
      // Before sign-in the hub refuses settings (401): render with defaults
      // so the login page still appears.
      console.warn('Settings failed to load; rendering with defaults', e);
    }
    const theme = settingsStore.theme;
    const detectedTheme = theme === 'auto' ? detectPreferredTheme() : theme;

    // Apply the dark theme if detected
    if (detectedTheme === 'dark') {
      const method: 'link' | 'style' = 'link';

      if (method === 'link') {
        // Method 1: Create <link> Element
        // Create Dark Theme Element
        const themeLink = document.createElement('link');
        themeLink.href = DARK_THEME_HREF; // darkCssUrl
        themeLink.rel = 'stylesheet';
        // Append Dark Theme Element
        document.querySelector('head').appendChild(themeLink);
      } else {
        // Not supported for Webpack due to not supporting ?inline import in a cross-compatible way (afaik)
        // Method 2: Create <style> Element
        //const style = document.createElement('style');
        //style.innerHTML = darkCssContent;
        //theme === 'dark' ? document.querySelector('head').appendChild(style) : '';
      }
    }
    this.loaded = true;
  },

  created() {
    const root = document.documentElement;
    const previousSize = root.style.getPropertyValue('font-size');
    const previousPriority = root.style.getPropertyPriority('font-size');
    const stop = this.$watch(
      () => useSettingsStore().textSize,
      value => root.style.setProperty('font-size', `${value}%`),
      { immediate: true }
    );
    this.$once('hook:beforeDestroy', () => {
      stop();
      if (previousSize) root.style.setProperty('font-size', previousSize, previousPriority);
      else root.style.removeProperty('font-size');
    });
  },

  mounted: async function () {
    const serverStore = useServerStore();
    try {
      await serverStore.getInfo();
    } catch (e) {
      // Before sign-in the hub answers 401; the login page doesn't need it.
    }
  },
};
</script>
