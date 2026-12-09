import { shallowMount } from '@vue/test-utils';
import { createTestingPinia } from '@pinia/testing';
import { useActivityStore } from '~/stores/activity';
import { useBucketsStore } from '~/stores/buckets';
import { useCategoryStore } from '~/stores/categories';
import { useServerStore } from '~/stores/server';
import { useSettingsStore } from '~/stores/settings';
import { getClient } from '~/util/awclient';
import HomeComponent from '~/views/Home.vue';

jest.mock('~/util/awclient', () => ({ getClient: jest.fn() }));
jest.mock('chart.js/auto', () => ({}));
jest.mock('vue-chartjs/legacy', () => ({
  Bar: { name: 'Bar', render: (createElement: any) => createElement('canvas') },
  Pie: { name: 'Pie', render: (createElement: any) => createElement('canvas') },
}));

// Tests call Options API members directly, which the Vue constructor type doesn't expose.
const Home: any = HomeComponent;

describe('Home supporter nudge', () => {
  test('does not show after another tab snoozes during async evaluation', () => {
    const vm = {
      isSupporter: jest.fn().mockReturnValue(false),
      isSupporterNudgeSnoozed: jest.fn().mockReturnValue(true),
      supporterNudgeSrc: '',
      supporterNudgeVisible: false,
    };

    Home.methods.showSupporterNudge.call(vm, 'inapp-tenure');

    expect(vm.supporterNudgeSrc).toBe('');
    expect(vm.supporterNudgeVisible).toBe(false);
  });

  test('hides a visible nudge when another tab snoozes it', () => {
    const listeners: Record<string, any> = {};
    const addEventListenerSpy = jest
      .spyOn(window, 'addEventListener')
      .mockImplementation((type, listener) => {
        listeners[type] = listener;
      });
    const removeEventListenerSpy = jest.spyOn(window, 'removeEventListener');
    const vm = {
      isSupporter: jest.fn().mockReturnValue(false),
      isSupporterNudgeSnoozed: jest.fn().mockReturnValue(true),
      supporterNudgeVisible: true,
    };

    Home.methods.startSupporterStorageSync.call(vm);
    listeners.storage({ key: 'aw-supporter-nudge-dismissed-until' });

    expect(vm.supporterNudgeVisible).toBe(false);

    Home.methods.stopSupporterStorageSync.call(vm);
    expect(removeEventListenerSpy).toHaveBeenCalledWith('storage', listeners.storage);

    addEventListenerSpy.mockRestore();
    removeEventListenerSpy.mockRestore();
  });
});

describe('Home subscribe CTA src', () => {
  let wrapper: any;

  afterEach(() => {
    if (wrapper) {
      wrapper.destroy();
      wrapper = null;
    }
  });

  function mountHome(isAndroid: boolean) {
    createTestingPinia();
    wrapper = shallowMount(Home, {
      mocks: { $isAndroid: isAndroid },
      stubs: ['b-alert', 'b-button', 'router-link'],
    });
    return wrapper;
  }

  function subscribeHref(vmWrapper: any): string {
    const link = vmWrapper
      .findAll('a')
      .wrappers.find((a: any) => a.text().includes('Support ActivityWatch'));
    expect(link).toBeTruthy();
    return link.attributes('href');
  }

  test('hides an already visible nudge when a pending supporter save completes', async () => {
    const mounted = mountHome(false);
    const store = useSettingsStore();
    await mounted.setData({ supporterNudgeVisible: true });
    expect(mounted.find('.supporter-nudge').exists()).toBe(true);

    store.$patch({ supporter: true });
    await mounted.vm.$nextTick();

    expect(mounted.find('.supporter-nudge').exists()).toBe(false);
  });

  test('desktop href uses inapp-home', () => {
    const mounted = mountHome(false);
    expect(mounted.vm.subscribeUrl).toBe('https://activitywatch.net/go/?src=inapp-home');
    expect(subscribeHref(mounted)).toBe('https://activitywatch.net/go/?src=inapp-home');
  });

  test('android href uses inapp-home-android', () => {
    const mounted = mountHome(true);
    expect(mounted.vm.subscribeUrl).toBe('https://activitywatch.net/go/?src=inapp-home-android');
    expect(subscribeHref(mounted)).toBe('https://activitywatch.net/go/?src=inapp-home-android');
  });
});

describe('Home watcher dashboard', () => {
  test('monitoring control is disabled until it is available', () => {
    createTestingPinia();
    const wrapper = shallowMount(Home, {
      mocks: { $isAndroid: false },
      stubs: ['b-button'],
    });
    const monitoringButton = wrapper
      .findAll('b-button-stub')
      .wrappers.find((button: any) => button.text().includes('Monitoring unavailable'));

    expect(monitoringButton).toBeTruthy();
    expect(monitoringButton.attributes()).toHaveProperty('disabled');
    wrapper.destroy();
  });

  test('groups browser titles into recognized sites and groups the remaining apps', () => {
    createTestingPinia();
    const activityStore = useActivityStore();
    activityStore.window.top_apps = [
      { timestamp: '', duration: 1140, data: { app: 'chrome.exe' } },
      { timestamp: '', duration: 600, data: { app: 'Code.exe' } },
      { timestamp: '', duration: 300, data: { app: 'teams.exe' } },
      { timestamp: '', duration: 240, data: { app: 'Zoom.exe' } },
      { timestamp: '', duration: 60, data: { app: 'firefox.exe' } },
    ];
    activityStore.window.top_titles = [
      {
        timestamp: '',
        duration: 900,
        data: { app: 'chrome.exe', title: 'YouTube - Google Chrome' },
      },
      { timestamp: '', duration: 120, data: { app: 'chrome.exe', title: 'YouTube Music' } },
      { timestamp: '', duration: 600, data: { app: 'Code.exe', title: 'excluded' } },
      { timestamp: '', duration: 300, data: { app: 'teams.exe', title: 'Microsoft Teams' } },
      { timestamp: '', duration: 240, data: { app: 'Zoom.exe', title: 'Zoom Workplace' } },
      { timestamp: '', duration: 120, data: { app: 'chrome.exe', title: 'Spotify - Web Player' } },
      { timestamp: '', duration: 60, data: { app: 'firefox.exe', title: 'excluded' } },
      { timestamp: '', duration: 0, data: { app: 'Idle.exe', title: 'excluded' } },
    ];
    const appUsageSlices = Home.computed.appUsageSlices.call({ activityStore });

    const chart = Home.computed.appUsageChartData.call({ appUsageSlices });

    expect(chart.labels).toEqual([
      'YouTube',
      'Visual Studio Code',
      'Microsoft Teams',
      'Zoom',
      'Spotify',
      'Other apps',
    ]);
    expect(chart.datasets[0].data).toEqual([1020, 600, 300, 240, 120, 60]);
    expect(new Set(chart.datasets[0].backgroundColor).size).toBe(chart.labels?.length);
  });

  test('keeps unmatched and redacted app time in the app slice', () => {
    createTestingPinia();
    const activityStore = useActivityStore();
    activityStore.window.top_apps = [
      { timestamp: '', duration: 1000, data: { app: 'chrome.exe' } },
    ];
    activityStore.window.top_titles = [
      { timestamp: '', duration: 400, data: { app: 'chrome.exe', title: 'YouTube - Chrome' } },
      { timestamp: '', duration: 200, data: { app: 'chrome.exe', title: 'excluded' } },
    ];

    const slices = Home.computed.appUsageSlices.call({ activityStore });

    expect(slices.map(slice => [slice.label, slice.seconds])).toEqual([
      ['Google Chrome', 600],
      ['YouTube', 400],
    ]);
  });

  test('uses the app name when a window title was redacted', () => {
    expect(Home.methods.windowTitleName({ data: { app: 'chrome.exe', title: 'excluded' } })).toBe(
      'chrome'
    );
    expect(
      Home.methods.windowTitleName({ data: { app: 'chrome.exe', title: 'YouTube - Chrome' } })
    ).toBe('YouTube - Chrome');
  });

  test('loads today’s ranked title and category summaries with configured rules', async () => {
    createTestingPinia();
    const activityStore = useActivityStore();
    const categoryStore = useCategoryStore();
    const settingsStore = useSettingsStore();
    settingsStore.$patch({ startOfDay: '03:30', always_active_pattern: 'system.*' });
    const ensureLoaded = jest.spyOn(activityStore, 'ensure_loaded').mockResolvedValue();
    const loadCategories = jest.spyOn(categoryStore, 'load');
    const vm = {
      ...Home.data(),
      watcherHostname: 'DESKTOP-TEST',
    };

    await Home.methods.refreshActivitySummaries.call(vm, true);

    expect(loadCategories).toHaveBeenCalled();
    expect(ensureLoaded).toHaveBeenCalledWith(
      expect.objectContaining({
        host: 'DESKTOP-TEST',
        filter_afk: true,
        filter_categories: null,
        always_active_pattern: 'system.*',
        timeperiod: expect.objectContaining({ length: [1, 'day'] }),
      })
    );
    const queryOptions = ensureLoaded.mock.calls[0][0];
    expect(new Date(queryOptions.timeperiod.start).getHours()).toBe(3);
    expect(new Date(queryOptions.timeperiod.start).getMinutes()).toBe(30);
  });

  test('loads real watcher events and only displays the foreground app name', async () => {
    createTestingPinia();
    const hostname = 'DESKTOP-TEST';
    const bucketsStore = useBucketsStore();
    const serverStore = useServerStore();
    serverStore.$patch({
      info: {
        hostname,
        device_id: 'test-device',
        version: 'test',
        testing: true,
      },
    });
    bucketsStore.$patch({
      buckets: [
        {
          id: `aw-watcher-window_${hostname}`,
          hostname,
          device_id: 'test-device',
          type: 'currentwindow',
          data: {},
          last_updated: new Date(),
        },
        {
          id: `aw-watcher-afk_${hostname}`,
          hostname,
          device_id: 'test-device',
          type: 'afkstatus',
          data: {},
          last_updated: new Date(),
        },
      ],
    });
    jest.spyOn(bucketsStore, 'loadBuckets').mockResolvedValue();

    const getEvents = jest.fn(async (bucketId: string) =>
      bucketId.startsWith('aw-watcher-window')
        ? [
            {
              timestamp: new Date(Date.now() - 1000).toISOString(),
              duration: 1,
              data: { app: 'editor.exe', title: 'private window title' },
            },
          ]
        : [
            {
              timestamp: new Date(Date.now() - 1000).toISOString(),
              duration: 1,
              data: { status: 'not-afk' },
            },
          ]
    );
    (getClient as jest.Mock).mockReturnValue({ getEvents });

    const vm = {
      ...Home.data(),
      refreshWatcherChart: Home.methods.refreshWatcherChart,
      refreshActivitySummaries: Home.methods.refreshActivitySummaries,
      watcherAfkBucketFound: false,
      watcherAfkReporting: false,
      watcherAfkStatus: '',
      watcherCurrentApp: '',
      watcherError: '',
      watcherEvents: [],
      watcherHostname: '',
      watcherLoading: true,
      watcherRefreshInProgress: false,
      watcherWindowBucketFound: false,
      watcherWindowReporting: false,
    };

    await Home.methods.refreshWatcherMonitoring.call(vm);

    expect(vm.watcherAfkReporting).toBe(true);
    expect(vm.watcherWindowReporting).toBe(true);
    expect(vm.watcherAfkStatus).toBe('not-afk');
    expect(vm.watcherInteractionKnown).toBe(true);
    expect(vm.watcherInteractionSeconds).toBe(1);
    expect(vm.watcherChartDatasets.map((dataset: any) => dataset.label)).toContain(
      'Active on computer'
    );
    expect(vm.watcherCurrentApp).toBe('editor.exe');
    expect(vm.watcherEvents.map((event: any) => event.label)).toContain('editor.exe');
    expect(JSON.stringify(vm.watcherEvents)).not.toContain('private window title');
    expect(getEvents).toHaveBeenCalledTimes(4);
  });
});
