// The journeys share one test account and one walker revision: their tests run one at a time (the journey
// tester's Q3 of eval-switch, «The run uses one worker … a seam outside the specs»). Under parallel workers the
// preview loop model answered ServerError on most phrases (walker log, 2026-11-19 run). Nothing else changes:
// the spec files, the reporter and the output come from the operator's command line as before.
import { defineConfig } from '@playwright/test';

export default defineConfig({
  workers: 1,
});
