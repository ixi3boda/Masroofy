import { useEffect, useState } from 'react';
import { dashboardService } from '@/services/dashboardService';
import { DashboardSummary } from '@/types/dashboard';

/**
 * The month's totals, loaded when the screen opens: `undefined` until they arrive (or if they can't
 * be loaded). Screens shown right after a save use it, since the cached summary predates the save.
 */
export const useDashboardSummary = () => {
  const [summary, setSummary] = useState<DashboardSummary>();

  useEffect(() => {
    let active = true;
    dashboardService.loadSummary().then(
      (loaded) => {
        if (active) setSummary(loaded);
      },
      () => {}, // No figure rather than one that leaves out the save.
    );
    return () => {
      active = false;
    };
  }, []);

  return summary;
};
