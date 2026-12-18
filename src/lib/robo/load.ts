import type { RoboIndex, ScoreDoc } from './types';

const base = `${import.meta.env.BASE_URL}robo/`;

let indexPromise: Promise<RoboIndex> | null = null;
const scoreCache = new Map<number, Promise<ScoreDoc>>();

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(base + path);
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return (await res.json()) as T;
}

export function loadIndex(): Promise<RoboIndex> {
  indexPromise ??= getJson<RoboIndex>('index.json').catch((e) => {
    indexPromise = null;
    throw e;
  });
  return indexPromise;
}

export function loadScore(score: number): Promise<ScoreDoc> {
  const key = Math.min(Math.max(Math.round(score), 0), 100);
  let p = scoreCache.get(key);
  if (!p) {
    p = getJson<ScoreDoc>(`score/${String(key).padStart(2, '0')}.json`).catch((e) => {
      scoreCache.delete(key);
      throw e;
    });
    scoreCache.set(key, p);
  }
  return p;
}
