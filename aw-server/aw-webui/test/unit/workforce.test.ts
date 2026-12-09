import { appLabel, dayRange, formatDuration, toCsv } from '~/util/workforce';

describe('workforce formatting helpers', () => {
  test('formats durations for the dashboard', () => {
    expect(formatDuration(null)).toBe('—');
    expect(formatDuration(42)).toBe('42s');
    expect(formatDuration(25 * 60)).toBe('25m');
    expect(formatDuration(3 * 3600 + 2 * 60)).toBe('3h 02m');
  });

  test('labels known meeting and remote-control apps', () => {
    expect(appLabel('zoom')).toBe('Zoom');
    expect(appLabel('teams-web')).toBe('Teams (browser)');
    expect(appLabel('anydesk')).toBe('AnyDesk');
    expect(appLabel('custom-app')).toBe('custom-app');
    expect(appLabel(null)).toBe('Unknown');
  });

  test('day range covers one local calendar day', () => {
    const [start, end] = dayRange('2026-12-09');
    expect(start.getDate()).toBe(9);
    expect(start.getHours()).toBe(0);
    expect(end.getDate()).toBe(10);
  });

  test('CSV escapes commas and quotes', () => {
    expect(toCsv([['a', 'b,c'], ['say "hi"', 2]])).toBe('a,"b,c"\n"say ""hi""",2');
  });
});
