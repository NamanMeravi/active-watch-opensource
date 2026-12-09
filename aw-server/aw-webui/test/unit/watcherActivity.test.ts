import { durationByLocalHour } from '~/util/watcherActivity';

describe('watcher activity duration aggregation', () => {
  test('clips durations to today and splits them across local hour boundaries', () => {
    const dayStart = new Date(2026, 11, 6, 0, 0, 0, 0);
    const start = new Date(2026, 11, 6, 9, 45, 0, 0);
    const end = new Date(2026, 11, 6, 10, 30, 0, 0);
    const events = [
      {
        timestamp: start.toISOString(),
        duration: 90 * 60,
        data: { status: 'not-afk' },
      },
      {
        timestamp: start.toISOString(),
        duration: 90 * 60,
        data: { status: 'afk' },
      },
      {
        timestamp: 'invalid',
        duration: 120,
        data: { status: 'not-afk' },
      },
    ];

    const values = durationByLocalHour(
      events,
      dayStart,
      end,
      event => event.data.status === 'not-afk'
    );

    expect(values[9]).toBe(15 * 60);
    expect(values[10]).toBe(30 * 60);
    expect(values.reduce((sum, duration) => sum + duration, 0)).toBe(45 * 60);
  });
});
