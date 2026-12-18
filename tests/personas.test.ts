import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { runScenario, scenarioResponses, scenarios } from '../src/lib/demo';
import { personaById, personas } from '../src/lib/personas';
import { itemBank } from '../src/lib/scoring/data';
import type { ChoiceItem } from '../src/lib/scoring/types';

const scorable = itemBank.items.filter(
  (i): i is ChoiceItem => i.type === 'single_choice' || i.type === 'attention_check' || i.type === 'sub_choice',
);

// One example per investor type, in order. The engine decides the type; this test
// only checks that the stories still describe who the engine says they are.
const EXPECTED = [
  ['anan', 'Conservative'],
  ['xiaoqing', 'Moderately Conservative'],
  ['azhe', 'Balanced'],
  ['zihao', 'Growth'],
  ['kaiwen', 'Aggressive'],
] as const;

describe('example investors', () => {
  it('covers the five investor types, one each, in order', async () => {
    expect(personas.map((p) => p.id)).toEqual(EXPECTED.map(([id]) => id));
    for (const [id, type] of EXPECTED) {
      const s = (await runScenario(personaById(id)!)).scoring_layer;
      expect(s.investor_type, id).toBe(type);
    }
  });

  it.each(personas.map((p) => [p.id, p] as const))('%s answers every item, in range', (_id, p) => {
    const r = scenarioResponses(p);
    for (const item of scorable) {
      const a = r[item.item_id];
      expect(a, `${item.item_id} unanswered`).toBeDefined();
      const idx = (a as { selected_index: number }).selected_index;
      expect(idx).toBeGreaterThanOrEqual(0);
      expect(idx).toBeLessThan(item.options.length);
    }
    for (const id of ['Q13', 'Q14']) {
      expect((r[id] as { quality: string }).quality, id).not.toBe('invalid');
    }
  });

  it('does not collide with demo scenario ids', () => {
    const demo = new Set(scenarios.map((s) => s.id));
    expect(personas.filter((p) => demo.has(p.id))).toEqual([]);
  });

  // backtest/profiles/*.json is what the Python backtest reads. If a persona's answers
  // change and `npm run personas` was not rerun, the backtest would be stale.
  it.each(personas.map((p) => [p.id, p] as const))('%s export for the backtest is current', async (id, p) => {
    const exported = JSON.parse(readFileSync(new URL(`../backtest/profiles/${id}.json`, import.meta.url), 'utf8'));
    const s = (await runScenario(p)).scoring_layer;
    expect(exported.scoring_layer.effective_risk).toBe(s.effective_risk);
    expect(exported.scoring_layer.target_vol).toBe(s.target_vol);
  });
});
