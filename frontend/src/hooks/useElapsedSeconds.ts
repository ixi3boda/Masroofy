import { useEffect, useState } from 'react';

/** Whole seconds since the calling component mounted, ticking once a second (e.g. a recording timer). */
export const useElapsedSeconds = () => {
  const [seconds, setSeconds] = useState(0);

  useEffect(() => {
    const interval = setInterval(() => setSeconds((value) => value + 1), 1000);
    return () => clearInterval(interval);
  }, []);

  return seconds;
};
