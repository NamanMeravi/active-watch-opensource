import { IEvent } from '~/util/interfaces';

export function durationByLocalHour(
  events: IEvent[],
  dayStart: Date,
  end: Date,
  includeEvent: (event: IEvent) => boolean
): number[] {
  const secondsByHour = Array.from({ length: 24 }, () => 0);
  const dayStartMs = dayStart.getTime();
  const endMs = end.getTime();

  for (const event of events) {
    if (!includeEvent(event)) continue;
    const eventStart = new Date(event.timestamp).getTime();
    const durationMs = Number(event.duration) * 1000;
    if (!Number.isFinite(eventStart) || !Number.isFinite(durationMs) || durationMs <= 0) continue;

    let cursor = Math.max(eventStart, dayStartMs);
    const eventEnd = Math.min(eventStart + durationMs, endMs);
    while (cursor < eventEnd) {
      const current = new Date(cursor);
      const nextHour = new Date(current);
      nextHour.setHours(current.getHours() + 1, 0, 0, 0);
      const segmentEnd = Math.min(eventEnd, nextHour.getTime());
      if (segmentEnd <= cursor) break;
      secondsByHour[current.getHours()] += (segmentEnd - cursor) / 1000;
      cursor = segmentEnd;
    }
  }

  return secondsByHour;
}
