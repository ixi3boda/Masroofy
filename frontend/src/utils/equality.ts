/** Service reads are plain JSON data, so equal text means nothing changed. */
export const isSameData = (a: unknown, b: unknown) => a === b || JSON.stringify(a) === JSON.stringify(b);

/** A state update that keeps the current value when `next` holds the same data, so nothing re-renders. */
export const keepIfSame =
  <T>(next: T) =>
  (current: T): T =>
    isSameData(current, next) ? current : next;
