<template lang="pug">
main.employee-dashboard
  b-alert(v-if="$isAndroid" show)
    | #[b {{ $t('home.note') }}] {{ $t('home.androidNote') }}

  b-alert.supporter-nudge(v-if="supporterNudgeVisible" show variant="success" dismissible @dismissed="snoozeSupporterNudge")
    span {{ $t('home.supporterNudge.message') }}
    b-button.ml-2(size="sm" variant="primary" :href="supporterNudgeHref" target="_blank" @click="onSupporterNudgeSupport") {{ $t('home.supporterNudge.support') }}
    b-button.ml-1(size="sm" variant="link" @click="snoozeSupporterNudge") {{ $t('home.supporterNudge.notNow') }}

  header.dashboard-header.mb-4
    div
      p.dashboard-eyebrow.mb-1 Your computer
      h1.dashboard-title.mb-2 Activity overview
      p.dashboard-subtitle.mb-0 See when your computer is active and which apps are in use.
    div.dashboard-actions
      span.dashboard-host(v-if="watcherHostname")
        icon(name="desktop")
        |  {{ watcherHostname }}
      b-button(variant="secondary" disabled title="Monitoring controls are not available yet.")
        | Monitoring unavailable
      b-button(variant="primary" :disabled="watcherRefreshInProgress" @click="refreshWatcherMonitoring(true)")
        | {{ watcherRefreshInProgress ? 'Refreshing…' : 'Refresh' }}
    b-alert.mt-3.mb-0(v-if="monitoringControlError" show variant="warning" role="alert")
      | {{ monitoringControlError }}

  section(aria-label="Current activity")
    div.row
      div.col-12.col-md-4.mb-3
        b-card.dashboard-card.metric-card
          div.metric-topline
            span.metric-mark(:class="watcherAfkStatus === 'not-afk' ? 'mark-active' : 'mark-afk'")
              icon(name="user-check")
            b-badge(:variant="watcherAfkReporting ? 'success' : 'light'")
              | {{ watcherAfkReporting ? 'Tracking' : 'Not tracking' }}
          h2.metric-value {{ watcherInteractionTimeLabel }}
          p.metric-label Active time today
          p.metric-note.mb-0
            | {{ watcherAfkStateLabel }} now
            | {{ watcherAfkUpdatedAt ? ' · Updated ' + watcherAfkUpdatedAt : ' · Waiting for activity data.' }}
          small.metric-footnote Estimated from the computer’s active and idle signals, not a keypress count.

      div.col-12.col-md-4.mb-3
        b-card.dashboard-card.metric-card
          div.metric-topline
            span.metric-mark.mark-window
              icon(name="desktop")
            b-badge(:variant="watcherWindowReporting ? 'success' : 'light'")
              | {{ watcherWindowReporting ? 'Tracking' : 'Not tracking' }}
          h2.metric-value.metric-app-value {{ watcherCurrentApp || '—' }}
          p.metric-label App currently in use
          p.metric-note.mb-0
            | {{ watcherWindowUpdatedAt ? 'Last updated ' + watcherWindowUpdatedAt : 'Waiting for app activity.' }}

      div.col-12.col-md-4.mb-3
        b-card.dashboard-card.metric-card
          div.metric-topline
            span.metric-mark.mark-watchers
              icon(name="heartbeat")
            b-badge(:variant="watcherReportingCount === watcherTotalCount ? 'success' : 'light'")
              | {{ watcherLoading ? 'Checking' : watcherReportingCount === watcherTotalCount ? 'All connected' : 'Check connection' }}
          h2.metric-value {{ watcherLoading ? '—' : watcherReportingCount + ' of ' + watcherTotalCount }}
          p.metric-label Data sources connected
          p.metric-note.mb-0 App use, activity, meetings, remote desktop, and VPN.

  section.mb-4(aria-labelledby="watcher-chart-title")
    div.panel-heading
      div
        h2.panel-title#watcher-chart-title Activity through the day
        p.panel-description.mb-0 Minutes recorded each hour. Categories may overlap.
      span.chart-range Local time · Today
    b-card.dashboard-card.chart-card
      b-alert(v-if="watcherChartError" show variant="warning" class="mb-3")
        | {{ watcherChartError }}
      div.chart-empty(v-if="watcherChartLoading")
        icon(name="chart-bar")
        small Loading today’s watcher activity…
      div.chart-empty(v-else-if="!watcherChartDatasets.length")
        icon(name="chart-bar")
        small No activity has been recorded today yet.
      div.monitoring-chart(v-else)
        Bar(
          :chart-data="watcherChartData"
          :chart-options="watcherChartOptions"
          :height="320"
        )

  section.mb-4(aria-labelledby="app-usage-title")
    div.panel-heading
      div
        h2.panel-title#app-usage-title App usage today
        p.panel-description.mb-0 Recognized sites are grouped from recorded window titles.
      span.chart-range(v-if="appUsageSlices.length") {{ appUsageTotalLabel }} total
    b-card.dashboard-card.chart-card.app-usage-card
      b-alert(v-if="watcherSummaryError" show variant="warning" class="mb-3")
        | {{ watcherSummaryError }}
      div.chart-empty(v-else-if="watcherSummaryLoading")
        icon(name="chart-pie")
        small Loading today’s app usage…
      div.chart-empty(v-else-if="!appUsageSlices.length")
        icon(name="chart-pie")
        small No app usage has been recorded today yet.
      div.app-usage-chart(v-else)
        Pie(
          :chart-data="appUsageChartData"
          :chart-options="appUsageChartOptions"
          :height="300"
        )

  section.mb-4(aria-label="Window title and category summaries")
    div.row
      div.col-12.col-lg-7.mb-3
        div.panel-heading
          div
            h2.panel-title Most-used window titles
            p.panel-description.mb-0 Ranked by time in each window today.
            small.panel-description(v-if="windowTitlesRedacted")
              | Some titles are privacy-redacted; application names are shown instead.
        b-card.dashboard-card.panel-card.summary-card
          b-alert(v-if="watcherSummaryError" show variant="warning" class="mb-3")
            | {{ watcherSummaryError }}
          div.chart-empty(v-else-if="watcherSummaryLoading")
            icon(name="window-maximize")
            small Loading today’s window-title summary…
          div.chart-empty(v-else-if="!topWindowTitles.length")
            icon(name="window-maximize")
            small No window-title activity is available for today yet.
          aw-summary(
            v-else
            :fields="topWindowTitles"
            :namefunc="event => windowTitleName(event)"
            :colorfunc="event => event.data['$category'] || event.data.app"
            with_limit
          )
      div.col-12.col-lg-5.mb-3
        div.panel-heading
          div
            h2.panel-title Time by category
            p.panel-description.mb-0 Categories come from your ActivityWatch rules.
        b-card.dashboard-card.panel-card.summary-card
          div.chart-empty(v-if="watcherSummaryLoading")
            icon(name="tags")
            small Loading today’s category summary…
          div.chart-empty(v-else-if="!topActivityCategories.length")
            icon(name="tags")
            small No categorized activity is available for today yet.
          aw-summary(
            v-else
            :fields="topActivityCategories"
            :namefunc="event => (event.data['$category'] || ['Uncategorized']).join(' > ')"
            :colorfunc="event => event.data['$category'] || ['Uncategorized']"
            with_limit
          )

  section(aria-labelledby="watcher-monitoring-title").mb-3
    div.panel-heading
      div
        h2.panel-title#watcher-monitoring-title Recent computer activity
        p.panel-description.mb-0 Latest changes in active time and app use.
      b-badge(:variant="watcherEvents.length ? 'success' : 'light'")
        | {{ watcherEvents.length ? watcherEvents.length + ' recent events' : 'Waiting for events' }}
    b-alert(v-if="watcherError" show variant="warning" class="mb-0")
      | {{ watcherError }}
    b-card.dashboard-card.panel-card
      div.watcher-event-list(v-if="watcherEvents.length")
        div.watcher-event(v-for="event in watcherEvents" :key="event.id")
          span.watcher-event-icon(:class="{ 'watcher-event-icon-afk': event.kind === 'afk' }")
            icon(:name="event.icon")
          div.watcher-event-copy
            p.watcher-event-label.mb-1 {{ event.label }}
            small.metric-note {{ event.detail }}
          time.watcher-event-time {{ event.time }}
      div.empty-state.empty-state-compact(v-else)
        span.empty-state-mark …
        h3.empty-state-title {{ watcherError ? 'Watcher data unavailable' : 'No watcher events yet' }}
        p.empty-state-copy.mb-0
          | {{ watcherError || 'Updates will appear here as your computer records activity.' }}

  p.dashboard-footer-copy.mt-2.mb-0
    small
      | {{ $t('home.subscribeIntro') }}
      |  #[a(:href="subscribeUrl") {{ $t('home.subscribeCta') }}]
</template>

<style scoped>
.employee-dashboard {
  padding: 0.25rem 0;
}

.dashboard-header,
.panel-heading,
.metric-topline {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
}

.dashboard-header {
  align-items: center;
}

.dashboard-eyebrow {
  color: inherit;
  font-size: 0.75rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  opacity: 0.7;
  text-transform: uppercase;
}

.dashboard-title {
  font-size: clamp(1.65rem, 3vw, 2.15rem);
  font-weight: 700;
  letter-spacing: -0.035em;
}

.dashboard-subtitle,
.panel-description,
.metric-note,
.empty-state-copy {
  color: inherit;
  opacity: 0.7;
}

.dashboard-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.5rem;
}

.dashboard-host {
  color: inherit;
  font-size: 0.85rem;
  opacity: 0.7;
}

.dashboard-card {
  border-color: rgba(100, 116, 139, 0.2);
  border-radius: 0.8rem;
  box-shadow: 0 0.2rem 0.8rem rgba(15, 23, 42, 0.035);
  transition: box-shadow 140ms ease, transform 140ms ease;
}

.dashboard-card:hover {
  box-shadow: 0 0.45rem 1.2rem rgba(15, 23, 42, 0.07);
  transform: translateY(-1px);
}

.metric-card {
  height: 100%;
}

.metric-topline {
  align-items: center;
}

.metric-mark,
.empty-state-mark {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 0.65rem;
  font-size: 0.65rem;
  font-weight: 800;
  height: 2.3rem;
  letter-spacing: 0.03em;
  width: 2.8rem;
}

.mark-employees {
  background: #e8efff;
  color: #3158a6;
}

.mark-active {
  background: #e5f6ef;
  color: #18764d;
}

.mark-afk {
  background: #fff1df;
  color: #9a5c14;
}

.mark-window {
  background: #e4f4f7;
  color: #207184;
}

.mark-watchers {
  background: #edf2ff;
  color: #4b5eaa;
}

.metric-mark .fa-icon {
  font-size: 0.95rem;
}

.metric-value {
  font-size: 2rem;
  font-weight: 700;
  letter-spacing: -0.04em;
  line-height: 1;
  margin: 1.15rem 0 0.4rem;
}

.metric-app-value {
  font-size: clamp(1.25rem, 2vw, 1.8rem);
  overflow-wrap: anywhere;
}

.metric-label {
  font-size: 0.95rem;
  font-weight: 600;
  margin-bottom: 0.35rem;
}

.metric-note {
  font-size: 0.8rem;
}

.metric-footnote {
  color: inherit;
  display: block;
  font-size: 0.72rem;
  line-height: 1.4;
  margin-top: 0.6rem;
  opacity: 0.62;
}

.panel-card {
  height: 100%;
}

.summary-card {
  min-height: 10rem;
}

.chart-card {
  padding: 0.75rem;
}

.monitoring-chart {
  min-height: 20rem;
  position: relative;
}

.app-usage-chart {
  height: 19rem;
  margin: 0 auto;
  max-width: 52rem;
  position: relative;
}

.watcher-event-list {
  display: flex;
  flex-direction: column;
}

.watcher-event {
  align-items: center;
  border-top: 1px solid rgba(100, 116, 139, 0.15);
  display: flex;
  gap: 0.8rem;
  padding: 0.8rem 0;
}

.watcher-event:first-child {
  border-top: 0;
  padding-top: 0;
}

.watcher-event-icon {
  align-items: center;
  background: #e8efff;
  border-radius: 0.6rem;
  color: #3158a6;
  display: inline-flex;
  flex: 0 0 2.25rem;
  height: 2.25rem;
  justify-content: center;
}

.watcher-event-icon-afk {
  background: #e5f6ef;
  color: #18764d;
}

.watcher-event-copy {
  flex: 1;
  min-width: 0;
}

.watcher-event-label {
  font-size: 0.9rem;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.watcher-event-time {
  color: inherit;
  font-size: 0.75rem;
  opacity: 0.65;
  white-space: nowrap;
}

.panel-heading {
  align-items: center;
  margin-bottom: 1rem;
}

.chart-heading {
  align-items: center;
  display: flex;
  justify-content: space-between;
  margin-bottom: 0.75rem;
}

.chart-title {
  font-size: 0.95rem;
  font-weight: 700;
  margin: 0;
}

.chart-range {
  color: inherit;
  font-size: 0.75rem;
  opacity: 0.65;
}

.chart-empty {
  align-items: center;
  background: rgba(100, 116, 139, 0.045);
  border-radius: 0.65rem;
  color: inherit;
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-height: 13rem;
  opacity: 0.8;
  padding: 1rem;
  text-align: center;
}

.chart-empty-compact {
  min-height: 9rem;
}

.chart-empty .fa-icon {
  color: #75839a;
  font-size: 1.15rem;
  margin-bottom: 0.65rem;
}

.chart-empty small {
  font-size: 0.78rem;
}

.panel-title {
  font-size: 1.05rem;
  font-weight: 700;
  margin: 0 0 0.25rem;
}

.panel-description {
  font-size: 0.82rem;
}

.empty-state {
  align-items: center;
  border: 1px dashed rgba(100, 116, 139, 0.3);
  border-radius: 0.65rem;
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-height: 15rem;
  padding: 1.5rem;
  text-align: center;
}

.empty-state-compact {
  min-height: 11rem;
}

.empty-state-mark {
  background: rgba(100, 116, 139, 0.1);
  color: #64748b;
  font-size: 1.1rem;
  height: 2.5rem;
  margin-bottom: 0.9rem;
  width: 2.5rem;
}

.empty-state-title {
  font-size: 0.95rem;
  font-weight: 700;
  margin-bottom: 0.4rem;
}

.empty-state-copy {
  font-size: 0.85rem;
  max-width: 32rem;
}

@media (max-width: 575.98px) {
  .dashboard-header,
  .panel-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  @media (prefers-reduced-motion: reduce) {
    .dashboard-card {
      transition: none;
    }

    .dashboard-card:hover {
      transform: none;
    }
  }

  .dashboard-actions {
    width: 100%;
  }

  .dashboard-actions .btn {
    flex: 1 1 auto;
  }
}
</style>

<script lang="ts">
import 'vue-awesome/icons/users';
import 'vue-awesome/icons/user-check';
import 'vue-awesome/icons/desktop';
import 'vue-awesome/icons/clock';
import 'vue-awesome/icons/heartbeat';
import 'vue-awesome/icons/chart-bar';
import 'vue-awesome/icons/chart-pie';
import 'vue-awesome/icons/tags';
import 'vue-awesome/icons/window-maximize';
import 'vue-awesome/icons/play';
import 'vue-awesome/icons/stop';

import moment from 'moment';
import type { ChartData, ChartOptions } from 'chart.js';
import 'chart.js/auto';
import { Bar, Pie } from 'vue-chartjs/legacy';
import { mapState } from 'pinia';
import { getClient } from '~/util/awclient';
import { useServerStore } from '~/stores/server';
import { useBucketsStore } from '~/stores/buckets';
import { useSettingsStore } from '~/stores/settings';
import { useActivityStore, QueryOptions } from '~/stores/activity';
import { useCategoryStore } from '~/stores/categories';
import { IBucket, IEvent } from '~/util/interfaces';
import { dateToTimeperiod } from '~/util/timeperiod';
import { get_today_with_offset, seconds_to_duration } from '~/util/time';
import { durationByLocalHour } from '~/util/watcherActivity';

// "Support ActivityWatch" nudge — engagement-gated, dismissable, never modal.
// Shown only to clearly-engaged users so casual/new users are never nagged.
// All computation stays local; the app phones home nothing.
const SUPPORTER_NUDGE_DISMISS_KEY = 'aw-supporter-nudge-dismissed-until';
// Legacy honor-system "I already support" flag. The real flag now lives in the
// server settings store (`supporter`), so every browser and the desktop clients
// agree; this key is still honoured for users who set it before that existed.
const SUPPORTER_FLAG_KEY = 'aw-supporter';
const SNOOZE_DAYS = 90;

// Signal 1 — install tenure.
const INSTALL_AGE_DAYS = 30;
// Signal 2 — power-user setup.
const POWER_USER_MIN_BUCKETS = 6;
const POWER_USER_MIN_HOSTS = 2;
// Signal 3 — retention / regular use: the user actively OPENS AND LOOKS AT the
// webui on several distinct days (real product engagement — they come back to
// check their data), tracked purely client-side (localStorage, no server query).
// NOTE: this accumulates only AFTER this feature ships (localStorage starts
// empty), so it is forward-looking: a brand-new install won't fire it for the
// first ~week of use. That's intended — install-age (tenure) and setup cover
// existing users retroactively; this one rewards ongoing engagement.
const ENGAGED_DAYS_KEY = 'aw-engaged-days'; // array of local YYYY-MM-DD dates
const ENGAGED_SECONDS_KEY = 'aw-engaged-seconds-today'; // partial accrual for today
const ENGAGED_DAY_MIN_SECONDS = 10; // active viewing today needed to count the day
const ENGAGED_DAYS_LOOKBACK_DAYS = 30;
const ENGAGED_DAYS_THRESHOLD = 5; // fire if >= this many engaged days in the lookback

// GA src tags, one per triggering signal, so the /go/ redirect reveals which
// indicator actually converts. Support-button src = the highest-priority
// matching signal (most -> least predictive of paying): regular > setup > tenure.
const SRC_TENURE = 'inapp-tenure';
const SRC_SETUP = 'inapp-setup';
const SRC_REGULAR = 'inapp-regular';
const WATCHER_REFRESH_INTERVAL_MS = 5000;
const WATCHER_CHART_REFRESH_INTERVAL_MS = 60 * 1000;
const WATCHER_STALE_THRESHOLD_MS = 5 * 60 * 1000;
const WATCHER_COUNT = 5;

type WatcherChartDataset = {
  label: string;
  data: number[];
  backgroundColor: string;
};

interface AppUsageSlice {
  label: string;
  seconds: number;
  color: string;
}

const APP_USAGE_LIMIT = 5;
const APP_USAGE_COLORS = ['#2563EB', '#16A34A', '#F59E0B', '#7C3AED', '#E11D48', '#0891B2'];

function appDisplayName(app: string): string {
  const knownNames: Record<string, string> = {
    'chrome.exe': 'Google Chrome',
    'msedge.exe': 'Microsoft Edge',
    'firefox.exe': 'Firefox',
    'code.exe': 'Visual Studio Code',
    'devenv.exe': 'Visual Studio',
    'ms-teams.exe': 'Microsoft Teams',
    'msteams.exe': 'Microsoft Teams',
    'teams.exe': 'Microsoft Teams',
    'zoom.exe': 'Zoom',
    'spotify.exe': 'Spotify',
  };
  return knownNames[app.toLowerCase()] || app.replace(/\.exe$/i, '');
}

function recognizedServiceName(title: string): string | null {
  const knownServices: Array<[RegExp, string]> = [
    [/\byoutube(?:\.com)?\b/i, 'YouTube'],
    [/\bspotify(?:\.com)?\b/i, 'Spotify'],
    [/\bnetflix(?:\.com)?\b/i, 'Netflix'],
    [/\btwitch(?:\.tv)?\b/i, 'Twitch'],
    [/\breddit(?:\.com)?\b/i, 'Reddit'],
    [/\binstagram(?:\.com)?\b/i, 'Instagram'],
    [/\bfacebook(?:\.com)?\b/i, 'Facebook'],
    [/\blinkedin(?:\.com)?\b/i, 'LinkedIn'],
  ];
  const service = knownServices.find(([pattern]) => pattern.test(title));
  return service ? service[1] : null;
}

interface DashboardWatcherEvent {
  id: string;
  kind: 'window' | 'afk';
  time: string;
  label: string;
  detail: string;
  icon: string;
  timestamp: number;
}

// Engagement-tracking state (module-scoped: only one Home is mounted at a time).
// "Active" = the webui tab is visible AND focused; we accumulate seconds while so.
let engagementActiveSince: number | null = null;
let engagementInterval: ReturnType<typeof setInterval> | null = null;
let engagementChangeHandler: (() => void) | null = null;
let supporterStorageHandler: ((event: StorageEvent) => void) | null = null;

function localDateStr(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export default {
  name: 'Home',
  components: { Bar, Pie },
  data() {
    return {
      supporterNudgeVisible: false,
      supporterNudgeSrc: '',
      watcherAfkBucketFound: false,
      watcherAfkReporting: false,
      watcherAfkStatus: '',
      watcherAfkUpdatedAt: '',
      watcherInteractionKnown: false,
      watcherInteractionSeconds: 0,
      watcherCurrentApp: '',
      watcherError: '',
      watcherEvents: [] as DashboardWatcherEvent[],
      watcherHostname: '',
      watcherLoading: true,
      watcherRefreshInProgress: false,
      watcherRefreshTimer: null as ReturnType<typeof setInterval> | null,
      monitoringEnabled: false,
      monitoringControlLoading: true,
      monitoringControlInProgress: false,
      monitoringControlError: '',
      watcherChartDatasets: [] as WatcherChartDataset[],
      watcherChartError: '',
      watcherChartLabels: [] as string[],
      watcherChartLastAttemptAt: 0,
      watcherChartLoaded: false,
      watcherChartLoading: true,
      watcherSummaryError: '',
      watcherSummaryLastAttemptAt: 0,
      watcherSummaryLoading: true,
      watcherWindowBucketFound: false,
      watcherWindowReporting: false,
      watcherWindowUpdatedAt: '',
      watcherMeetingReporting: false,
      watcherRdpReporting: false,
      watcherVpnReporting: false,
    };
  },
  computed: {
    ...mapState(useServerStore, ['info']),
    settingsStore() {
      return useSettingsStore();
    },
    activityStore() {
      return useActivityStore();
    },
    topWindowTitles(): IEvent[] {
      return this.activityStore.window.top_titles || [];
    },
    topActivityCategories(): IEvent[] {
      return this.activityStore.category.top || [];
    },
    windowTitlesRedacted(): boolean {
      return this.topWindowTitles.some(
        event => String(event.data?.title || '').toLowerCase() === 'excluded'
      );
    },
    homeIntro1() {
      const android = this.$isAndroid ? this.$t('home.introAndroid') : '';
      return this.$t('home.intro1', { android });
    },
    apiBrowserUrl(): string {
      const base = window.location.pathname.replace(/[^/]*$/, '');
      return base + 'api/';
    },
    supporterNudgeHref(): string {
      return `https://activitywatch.net/go/?src=${this.supporterNudgeSrc}`;
    },
    // $isAndroid is a build-time constant (VUE_APP_ON_ANDROID). Desktop stays
    // inapp-home; Android uses a distinct src so /go/ can attribute the two.
    subscribeUrl(): string {
      const src = this.$isAndroid ? 'inapp-home-android' : 'inapp-home';
      return `https://activitywatch.net/go/?src=${src}`;
    },
    watcherReportingCount(): number {
      return (
        Number(this.watcherAfkReporting) +
        Number(this.watcherWindowReporting) +
        Number(this.watcherMeetingReporting) +
        Number(this.watcherRdpReporting) +
        Number(this.watcherVpnReporting)
      );
    },
    watcherTotalCount(): number {
      return WATCHER_COUNT;
    },
    watcherInteractionTimeLabel(): string {
      if (!this.watcherInteractionKnown) return '—';
      const totalMinutes = Math.floor(this.watcherInteractionSeconds / 60);
      const hours = Math.floor(totalMinutes / 60);
      const minutes = totalMinutes % 60;
      return hours ? `${hours}h ${minutes}m` : `${minutes}m`;
    },
    watcherChartData(): ChartData<'bar'> {
      return {
        labels: this.watcherChartLabels,
        datasets: this.watcherChartDatasets,
      };
    },
    watcherChartOptions(): ChartOptions<'bar'> {
      return {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { position: 'bottom' },
          tooltip: {
            callbacks: {
              label: context =>
                `${context.dataset.label}: ${Number(context.parsed.y).toFixed(1)} min`,
            },
          },
        },
        scales: {
          x: { grid: { display: false } },
          y: {
            beginAtZero: true,
            suggestedMax: 60,
            title: { display: true, text: 'Minutes' },
            ticks: { callback: value => `${value}m` },
          },
        },
      };
    },
    appUsageChartData(): ChartData<'pie'> {
      const slices = this.appUsageSlices;
      return {
        labels: slices.map(slice => slice.label),
        datasets: [
          {
            data: slices.map(slice => slice.seconds),
            backgroundColor: slices.map(slice => slice.color),
            borderColor: 'rgba(255, 255, 255, 0.9)',
            borderWidth: 2,
            hoverOffset: 5,
          },
        ],
      };
    },
    appUsageChartOptions(): ChartOptions<'pie'> {
      return {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: 'right',
            labels: { usePointStyle: true, padding: 16 },
          },
          tooltip: {
            callbacks: {
              label: context => {
                const total = context.dataset.data.reduce(
                  (sum, value) => sum + Number(value || 0),
                  0
                );
                const percent = total ? Math.round((context.parsed / total) * 100) : 0;
                return `${context.label}: ${seconds_to_duration(context.parsed)} (${percent}%)`;
              },
            },
          },
        },
      };
    },
    appUsageSlices(): AppUsageSlice[] {
      const appTotals = new Map<string, number>();
      (this.activityStore.window.top_apps || []).forEach(event => {
        const app = String(event.data?.app || '').trim();
        const seconds = Number(event.duration);
        if (!app || !Number.isFinite(seconds) || seconds <= 0) return;
        appTotals.set(app, (appTotals.get(app) || 0) + seconds);
      });

      const servicesByApp = new Map<string, Map<string, number>>();
      (this.activityStore.window.top_titles || []).forEach(event => {
        const app = String(event.data?.app || '').trim();
        const service = recognizedServiceName(String(event.data?.title || '').trim());
        const seconds = Number(event.duration);
        if (!app || !service || !Number.isFinite(seconds) || seconds <= 0) return;
        const services = servicesByApp.get(app) || new Map<string, number>();
        services.set(service, (services.get(service) || 0) + seconds);
        servicesByApp.set(app, services);
      });

      const totals = new Map<string, number>();
      const addTotal = (label: string, seconds: number) => {
        if (seconds > 0) totals.set(label, (totals.get(label) || 0) + seconds);
      };
      appTotals.forEach((appSeconds, app) => {
        const services = servicesByApp.get(app) || new Map<string, number>();
        const serviceSeconds = Array.from(services.values()).reduce(
          (sum, seconds) => sum + seconds,
          0
        );
        const creditedServiceSeconds = Math.min(serviceSeconds, appSeconds);
        const serviceScale = serviceSeconds > appSeconds ? appSeconds / serviceSeconds : 1;
        services.forEach((seconds, service) => addTotal(service, seconds * serviceScale));
        addTotal(appDisplayName(app), appSeconds - creditedServiceSeconds);
        servicesByApp.delete(app);
      });
      servicesByApp.forEach(services => {
        services.forEach((seconds, service) => addTotal(service, seconds));
      });

      const events = Array.from(totals, ([label, seconds]) => ({ label, seconds })).sort(
        (a, b) => b.seconds - a.seconds
      );

      const visibleApps = events.slice(0, APP_USAGE_LIMIT).map((slice, index) => ({
        label: slice.label,
        seconds: slice.seconds,
        color: APP_USAGE_COLORS[index],
      }));
      const otherSeconds = events
        .slice(APP_USAGE_LIMIT)
        .reduce((total, event) => total + event.seconds, 0);
      if (otherSeconds > 0) {
        visibleApps.push({
          label: 'Other apps',
          seconds: otherSeconds,
          color: APP_USAGE_COLORS[visibleApps.length],
        });
      }
      return visibleApps;
    },
    appUsageTotalLabel(): string {
      const total = this.appUsageSlices.reduce((sum, slice) => sum + slice.seconds, 0);
      return seconds_to_duration(total);
    },
    watcherAfkStateLabel(): string {
      if (this.watcherError) return 'Unavailable';
      if (this.watcherLoading) return 'Checking watcher';
      if (!this.watcherAfkBucketFound) return 'Not connected';
      if (!this.watcherAfkReporting) return 'No recent status';
      if (this.watcherAfkStatus === 'afk') return 'Idle';
      if (this.watcherAfkStatus === 'not-afk') return 'Active';
      return 'Waiting for status';
    },
  },
  watch: {
    // A Settings save may complete after navigation has already shown the nudge.
    'settingsStore.supporter'(supporter: boolean) {
      if (supporter) this.supporterNudgeVisible = false;
    },
  },
  mounted() {
    // Best-effort: must never block or break the Home render.
    this.evaluateSupporterNudge();
    this.startSupporterStorageSync();
    // Track ongoing webui engagement (client-side only) for the retention signal.
    this.startEngagementTracking();
    void this.refreshMonitoringControl();
    void this.refreshWatcherMonitoring();
    this.watcherRefreshTimer = setInterval(
      () => void this.refreshWatcherMonitoring(),
      WATCHER_REFRESH_INTERVAL_MS
    );
  },
  beforeDestroy() {
    this.stopSupporterStorageSync();
    this.stopEngagementTracking();
    if (this.watcherRefreshTimer !== null) clearInterval(this.watcherRefreshTimer);
  },
  methods: {
    async refreshMonitoringControl(): Promise<void> {
      try {
        const response = await getClient().req.get('/0/settings/monitoring');
        this.monitoringEnabled = response.data === true;
      } catch (error) {
        this.monitoringControlError =
          error?.response?.data?.error || 'Could not load the monitoring status.';
      } finally {
        this.monitoringControlLoading = false;
      }
    },
    async toggleMonitoring(): Promise<void> {
      this.monitoringControlError = '';
      this.monitoringControlInProgress = true;
      const enabled = !this.monitoringEnabled;
      try {
        await getClient().req.post('/0/settings/monitoring', enabled);
        this.monitoringEnabled = enabled;
        if (enabled) void this.refreshWatcherMonitoring(true);
      } catch (error) {
        this.monitoringControlError =
          error?.response?.data?.error || 'Could not update the monitoring status.';
      } finally {
        this.monitoringControlInProgress = false;
      }
    },
    windowTitleName(event: IEvent): string {
      const title = String(event.data?.title || '').trim();
      if (title && title.toLowerCase() !== 'excluded') return title;

      const app = String(event.data?.app || '')
        .trim()
        .replace(/\.exe$/i, '');
      return app || 'Untitled window';
    },
    async refreshWatcherMonitoring(forceChart = false): Promise<void> {
      if (this.watcherRefreshInProgress) return;
      this.watcherRefreshInProgress = true;
      this.watcherError = '';

      try {
        const bucketsStore = useBucketsStore();
        await bucketsStore.loadBuckets();

        const serverStore = useServerStore();
        const hostname = serverStore.info?.hostname || bucketsStore.hosts[0] || '';
        this.watcherHostname = hostname;
        const hostBuckets = bucketsStore.buckets.filter(
          bucket => !hostname || bucket.hostname === hostname
        );
        const windowBucket = hostBuckets.find(
          bucket => bucket.type === 'currentwindow' && !bucket.id.startsWith('aw-watcher-android')
        );
        const afkBucket = hostBuckets.find(bucket => bucket.type === 'afkstatus');
        const meetingBucket = hostBuckets.find(bucket => bucket.type === 'meetingstatus');
        const rdpBucket = hostBuckets.find(bucket => bucket.type === 'rdpsession');
        const vpnBucket = hostBuckets.find(bucket => bucket.type === 'vpnstatus');
        this.watcherWindowBucketFound = Boolean(windowBucket);
        this.watcherAfkBucketFound = Boolean(afkBucket);

        const isReporting = (bucket?: IBucket): boolean => {
          if (!bucket?.last_updated) return false;
          const lastUpdated = new Date(bucket.last_updated as unknown as string).getTime();
          const age = Date.now() - lastUpdated;
          return Number.isFinite(lastUpdated) && age >= 0 && age < WATCHER_STALE_THRESHOLD_MS;
        };
        this.watcherWindowReporting = isReporting(windowBucket);
        this.watcherAfkReporting = isReporting(afkBucket);
        this.watcherMeetingReporting = isReporting(meetingBucket);
        this.watcherRdpReporting = isReporting(rdpBucket);
        this.watcherVpnReporting = isReporting(vpnBucket);

        const client = getClient();
        const [windowEvents, afkEvents]: [IEvent[], IEvent[]] = await Promise.all([
          windowBucket ? client.getEvents(windowBucket.id, { limit: 10 }) : Promise.resolve([]),
          afkBucket ? client.getEvents(afkBucket.id, { limit: 10 }) : Promise.resolve([]),
        ]);
        const latestEvent = (events: IEvent[]): IEvent | undefined =>
          [...events].sort(
            (a, b) => moment(b.timestamp).valueOf() - moment(a.timestamp).valueOf()
          )[0];
        const latestWindowEvent = latestEvent(windowEvents);
        const latestAfkEvent = latestEvent(afkEvents);
        this.watcherCurrentApp = String(latestWindowEvent?.data?.app || '');
        this.watcherAfkStatus = String(latestAfkEvent?.data?.status || '');
        this.watcherWindowUpdatedAt = latestWindowEvent
          ? moment(latestWindowEvent.timestamp).fromNow()
          : '';
        this.watcherAfkUpdatedAt = latestAfkEvent ? moment(latestAfkEvent.timestamp).fromNow() : '';

        this.watcherEvents = [
          ...windowEvents.map((event, index) => ({
            id: `window-${event.id || index}-${event.timestamp}`,
            kind: 'window' as const,
            time: moment(event.timestamp).format('HH:mm:ss'),
            label: String(event.data?.app || 'Unknown application'),
            detail: 'Foreground application',
            icon: 'desktop',
            timestamp: moment(event.timestamp).valueOf(),
          })),
          ...afkEvents.map((event, index) => {
            const afkStatus = String(event.data?.status || '');
            return {
              id: `afk-${event.id || index}-${event.timestamp}`,
              kind: 'afk' as const,
              time: moment(event.timestamp).format('HH:mm:ss'),
              label:
                afkStatus === 'afk' ? 'Idle' : afkStatus === 'not-afk' ? 'Active' : 'AFK status',
              detail: 'Keyboard and mouse activity status',
              icon: 'clock',
              timestamp: moment(event.timestamp).valueOf(),
            };
          }),
        ]
          .sort((a, b) => b.timestamp - a.timestamp)
          .slice(0, 8);

        if (
          forceChart ||
          Date.now() - this.watcherChartLastAttemptAt >= WATCHER_CHART_REFRESH_INTERVAL_MS
        ) {
          await this.refreshWatcherChart(
            { afkBucket, windowBucket, meetingBucket, rdpBucket, vpnBucket },
            new Date()
          );
          await this.refreshActivitySummaries(forceChart);
        }
      } catch (error) {
        console.error('Unable to refresh dashboard watcher data:', error);
        this.watcherError = 'Unable to load watcher data. Check the backend connection.';
        this.watcherWindowReporting = false;
        this.watcherAfkReporting = false;
        this.watcherMeetingReporting = false;
        this.watcherRdpReporting = false;
        this.watcherVpnReporting = false;
        this.watcherCurrentApp = '';
        this.watcherAfkStatus = '';
        this.watcherWindowUpdatedAt = '';
        this.watcherAfkUpdatedAt = '';
        this.watcherEvents = [];
      } finally {
        this.watcherLoading = false;
        this.watcherRefreshInProgress = false;
      }
    },
    async refreshWatcherChart(
      buckets: {
        afkBucket?: IBucket;
        windowBucket?: IBucket;
        meetingBucket?: IBucket;
        rdpBucket?: IBucket;
        vpnBucket?: IBucket;
      },
      now: Date
    ): Promise<void> {
      this.watcherChartLastAttemptAt = now.getTime();
      this.watcherChartError = '';
      this.watcherChartLoading = !this.watcherChartLoaded;
      try {
        const dayStart = new Date(now);
        dayStart.setHours(0, 0, 0, 0);
        const queryStart = new Date(dayStart);
        queryStart.setDate(queryStart.getDate() - 1);
        const sources = [
          { key: 'afk', bucket: buckets.afkBucket },
          { key: 'window', bucket: buckets.windowBucket },
          { key: 'meeting', bucket: buckets.meetingBucket },
          { key: 'rdp', bucket: buckets.rdpBucket },
          { key: 'vpn', bucket: buckets.vpnBucket },
        ];
        const eventsBySource = await Promise.all(
          sources.map(({ bucket }) =>
            bucket
              ? getClient().getEvents(bucket.id, {
                  start: queryStart,
                  end: now,
                  limit: 5000,
                })
              : Promise.resolve([])
          )
        );
        const eventMap: Record<string, IEvent[]> = {};
        sources.forEach(({ key }, index) => {
          eventMap[key] = eventsBySource[index];
        });
        const series = [
          {
            key: 'active',
            source: 'afk',
            label: 'Active on computer',
            color: '#198754',
            include: (event: IEvent) => event.data?.status === 'not-afk',
          },
          {
            key: 'idle',
            source: 'afk',
            label: 'Idle',
            color: '#f0ad4e',
            include: (event: IEvent) => event.data?.status === 'afk',
          },
          {
            key: 'window',
            source: 'window',
            label: 'App in use',
            color: '#2b90a8',
            include: () => true,
          },
          {
            key: 'meeting',
            source: 'meeting',
            label: 'Meeting apps open',
            color: '#6f63c2',
            include: (event: IEvent) => event.data?.status === 'active',
          },
          {
            key: 'rdp',
            source: 'rdp',
            label: 'RDP sessions',
            color: '#db8a36',
            include: (event: IEvent) => event.data?.status === 'connected',
          },
          {
            key: 'vpn',
            source: 'vpn',
            label: 'VPN connected',
            color: '#3182ce',
            include: (event: IEvent) => event.data?.status === 'connected',
          },
        ];

        this.watcherChartLabels = Array.from({ length: 24 }, (_, hour) =>
          moment(dayStart).hour(hour).format('ha')
        );
        const activeSecondsByHour = durationByLocalHour(
          eventMap.afk,
          dayStart,
          now,
          event => event.data?.status === 'not-afk'
        );
        this.watcherChartDatasets = series
          .filter(({ source }) => Boolean(sources.find(item => item.key === source)?.bucket))
          .filter(({ source }) => eventMap[source].length > 0)
          .map(({ source, label, color, include }) => {
            const seconds = durationByLocalHour(eventMap[source], dayStart, now, include);
            return {
              label,
              data: seconds.map(value => Math.round((value / 60) * 10) / 10),
              backgroundColor: color,
            };
          });
        this.watcherInteractionKnown = Boolean(buckets.afkBucket && eventMap.afk.length);
        this.watcherInteractionSeconds = activeSecondsByHour.reduce(
          (total, seconds) => total + seconds,
          0
        );
        this.watcherChartLoaded = true;
      } catch (error) {
        console.error('Unable to load watcher activity chart:', error);
        this.watcherChartError =
          'Unable to load today’s watcher graph. Check the backend connection.';
      } finally {
        this.watcherChartLoading = false;
      }
    },
    async refreshActivitySummaries(force = false): Promise<void> {
      const now = Date.now();
      if (
        !force &&
        this.watcherSummaryLastAttemptAt &&
        now - this.watcherSummaryLastAttemptAt < WATCHER_CHART_REFRESH_INTERVAL_MS
      ) {
        return;
      }
      this.watcherSummaryLastAttemptAt = now;
      this.watcherSummaryError = '';

      try {
        const activityStore = useActivityStore();
        this.watcherSummaryLoading = !activityStore.loaded;
        const settingsStore = useSettingsStore();
        await settingsStore.ensureLoaded();
        useCategoryStore().load();
        const queryOptions: QueryOptions = {
          host: this.watcherHostname,
          timeperiod: dateToTimeperiod(
            get_today_with_offset(settingsStore.startOfDay),
            settingsStore.startOfDay
          ),
          filter_afk: true,
          include_audible: false,
          include_stopwatch: false,
          include_category_history: false,
          filter_categories: null,
          skip_active_history: true,
          always_active_pattern: settingsStore.always_active_pattern,
        };
        await activityStore.ensure_loaded(queryOptions);
      } catch (error) {
        console.error('Unable to load dashboard activity summaries:', error);
        this.watcherSummaryError =
          'Unable to load activity summaries. Check the backend connection.';
      } finally {
        this.watcherSummaryLoading = false;
      }
    },

    async evaluateSupporterNudge(): Promise<void> {
      try {
        // The supporter flag is a server setting, so refresh it before deciding:
        // `ensureLoaded()` keeps a stale `false` in a tab that was opened before
        // another tab (or the Settings switch) set it, and the storage-event
        // listener below only covers the legacy localStorage flag.
        // Best-effort: a failed load falls back to the legacy flag in isSupporter().
        await useSettingsStore()
          .load()
          .catch(() => undefined);

        // Someone may have enabled the flag while this prompt was on screen.
        if (this.isSupporterNudgeSnoozed() || this.isSupporter()) {
          this.supporterNudgeVisible = false;
          return;
        }

        const bucketsStore = useBucketsStore();
        await bucketsStore.ensureLoaded();
        const buckets = bucketsStore.buckets as IBucket[];
        if (!buckets || buckets.length === 0) return;

        // Cheap, synchronous signals first (setup checked before tenure, since
        // setup ranks higher when both match).
        const syncTag = this.syncEngagementTag(buckets);
        if (syncTag) {
          this.showSupporterNudge(syncTag);
          return;
        }

        // Retention signal — client-side localStorage check, never errors render.
        if (this.hasRegularEngagement()) this.showSupporterNudge(SRC_REGULAR);
      } catch (e) {
        // Swallow: the nudge is entirely optional, Home must still render.
        console.warn('Supporter nudge evaluation skipped:', e);
      }
    },

    showSupporterNudge(src: string): void {
      // Re-read shared state after async evaluation: another tab may have
      // snoozed the nudge or marked this user as a supporter in the meantime.
      if (this.isSupporterNudgeSnoozed() || this.isSupporter()) return;
      this.supporterNudgeSrc = src;
      this.supporterNudgeVisible = true;
    },

    isSupporterNudgeSnoozed(): boolean {
      try {
        const raw = localStorage.getItem(SUPPORTER_NUDGE_DISMISS_KEY);
        if (!raw) return false;
        const until = new Date(raw).getTime();
        return !isNaN(until) && until > Date.now();
      } catch {
        return false;
      }
    },

    isSupporter(): boolean {
      try {
        if (useSettingsStore().supporter) return true;
      } catch {
        // No active store (e.g. an isolated unit test) — use the legacy flag.
      }
      try {
        return localStorage.getItem(SUPPORTER_FLAG_KEY) === 'true';
      } catch {
        return false;
      }
    },

    startSupporterStorageSync(): void {
      supporterStorageHandler = (event: StorageEvent) => {
        if (
          event.key === SUPPORTER_NUDGE_DISMISS_KEY ||
          event.key === SUPPORTER_FLAG_KEY ||
          event.key === null
        ) {
          if (this.isSupporterNudgeSnoozed() || this.isSupporter()) {
            this.supporterNudgeVisible = false;
          }
        }
      };
      window.addEventListener('storage', supporterStorageHandler);
    },

    stopSupporterStorageSync(): void {
      if (supporterStorageHandler) {
        window.removeEventListener('storage', supporterStorageHandler);
        supporterStorageHandler = null;
      }
    },

    // Signals 1 & 2 — derivable synchronously from getBuckets().
    // Returns the winning src tag (setup outranks tenure) or null.
    syncEngagementTag(buckets: IBucket[]): string | null {
      // Signal 2: power-user setup — many buckets OR multi-host/multi-watcher.
      // Checked first: outranks tenure when both match.
      const hostnames = new Set(buckets.map(b => b.hostname).filter(Boolean));
      if (buckets.length >= POWER_USER_MIN_BUCKETS || hostnames.size >= POWER_USER_MIN_HOSTS) {
        return SRC_SETUP;
      }

      // Signal 1 (cheapest): install age >= 30 days, from the earliest
      // `created` timestamp across all buckets.
      const createds = buckets
        .map(b => (b.created ? new Date(b.created as unknown as string).getTime() : NaN))
        .filter(t => !isNaN(t));
      if (createds.length > 0) {
        const earliest = Math.min(...createds);
        const ageDays = (Date.now() - earliest) / (1000 * 60 * 60 * 24);
        if (ageDays >= INSTALL_AGE_DAYS) return SRC_TENURE;
      }

      return null;
    },

    // Signal 3 — retention / regular use. Purely client-side: fires if the
    // user has actively opened+viewed the webui on >= ENGAGED_DAYS_THRESHOLD
    // distinct days within the lookback window. No server query.
    hasRegularEngagement(): boolean {
      try {
        return this.readEngagedDaysWithinLookback().length >= ENGAGED_DAYS_THRESHOLD;
      } catch {
        return false;
      }
    },

    // Read the recorded engaged-day dates, pruned to the lookback window.
    readEngagedDaysWithinLookback(): string[] {
      let days: string[] = [];
      try {
        const raw = localStorage.getItem(ENGAGED_DAYS_KEY);
        if (raw) {
          const parsed = JSON.parse(raw);
          if (Array.isArray(parsed)) days = parsed.filter(d => typeof d === 'string');
        }
      } catch {
        return [];
      }
      const cutoff = new Date();
      cutoff.setDate(cutoff.getDate() - ENGAGED_DAYS_LOOKBACK_DAYS);
      const cutoffStr = localDateStr(cutoff);
      // YYYY-MM-DD sorts lexicographically by date; keep unique in-window dates.
      return [...new Set(days)].filter(d => d >= cutoffStr).sort();
    },

    // --- Client-side engagement tracking -------------------------------------
    // "Active" = the webui tab is visible (Page Visibility API) AND focused.
    // We accumulate active seconds for today; once past ENGAGED_DAY_MIN_SECONDS
    // we record today's date. localStorage-only, cannot error the render.

    startEngagementTracking(): void {
      if (typeof document === 'undefined') return;
      engagementChangeHandler = () => this.updateEngagementActive();
      document.addEventListener('visibilitychange', engagementChangeHandler);
      window.addEventListener('focus', engagementChangeHandler);
      window.addEventListener('blur', engagementChangeHandler);
      // Periodic flush so long, uninterrupted visits still get recorded.
      engagementInterval = setInterval(() => this.flushEngagement(), 5000);
      engagementActiveSince = null;
      this.updateEngagementActive();
    },

    stopEngagementTracking(): void {
      this.flushEngagement();
      if (engagementInterval !== null) {
        clearInterval(engagementInterval);
        engagementInterval = null;
      }
      if (engagementChangeHandler) {
        document.removeEventListener('visibilitychange', engagementChangeHandler);
        window.removeEventListener('focus', engagementChangeHandler);
        window.removeEventListener('blur', engagementChangeHandler);
        engagementChangeHandler = null;
      }
      engagementActiveSince = null;
    },

    isEngagementActive(): boolean {
      return document.visibilityState === 'visible' && document.hasFocus();
    },

    updateEngagementActive(): void {
      const active = this.isEngagementActive();
      if (active && engagementActiveSince === null) {
        engagementActiveSince = Date.now();
      } else if (!active && engagementActiveSince !== null) {
        this.flushEngagement();
        engagementActiveSince = null;
      }
    },

    // Add elapsed active time to today's accrual; record the day past threshold.
    flushEngagement(): void {
      try {
        if (engagementActiveSince === null) return;
        const now = Date.now();
        const elapsed = (now - engagementActiveSince) / 1000;
        engagementActiveSince = now;
        if (elapsed <= 0) return;

        const today = localDateStr(new Date());
        let seconds = 0;
        const raw = localStorage.getItem(ENGAGED_SECONDS_KEY);
        if (raw) {
          const rec = JSON.parse(raw);
          if (rec && rec.date === today && typeof rec.seconds === 'number') {
            seconds = rec.seconds;
          }
        }
        seconds += elapsed;
        localStorage.setItem(ENGAGED_SECONDS_KEY, JSON.stringify({ date: today, seconds }));

        if (seconds >= ENGAGED_DAY_MIN_SECONDS) this.recordEngagedDay(today);
      } catch {
        // Tracking is best-effort; ignore storage/parse failures.
      }
    },

    recordEngagedDay(today: string): void {
      const days = this.readEngagedDaysWithinLookback();
      if (days.includes(today)) return;
      days.push(today);
      // Already pruned to the lookback window by readEngagedDaysWithinLookback.
      localStorage.setItem(ENGAGED_DAYS_KEY, JSON.stringify([...new Set(days)].sort()));
    },

    onSupporterNudgeSupport(): void {
      // They've engaged with the ask — snooze so we don't re-nag on return.
      this.snoozeSupporterNudge();
    },

    snoozeSupporterNudge(): void {
      this.supporterNudgeVisible = false;
      try {
        const until = moment().add(SNOOZE_DAYS, 'days').toISOString();
        localStorage.setItem(SUPPORTER_NUDGE_DISMISS_KEY, until);
      } catch {
        // localStorage unavailable — nudge simply reappears next load.
      }
    },
  },
};
</script>
