const smanjenoKretanje =
  typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

export const ANIMACIJA_GRAFA = smanjenoKretanje
  ? false
  : { duration: 250, onComplete: ({ chart }) => chart.resize() };
