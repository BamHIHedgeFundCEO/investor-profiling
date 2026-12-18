// Score every example investor with the real engine and write each ProfileRecord to
// backtest/profiles/<id>.json, where the Python backtest picks it up.
//
//   npm run personas            # print the table and write the files
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { runScenario } from '../src/lib/demo';
import { personas } from '../src/lib/personas';
import { weights } from '../src/lib/scoring/data';

const out = join(dirname(fileURLToPath(import.meta.url)), '..', 'backtest', 'profiles');
mkdirSync(out, { recursive: true });

const zh = (id: string) => weights.investor_types.find((t) => t.id === id)?.zh ?? id;

for (const p of personas) {
  const rec = await runScenario(p);
  const s = rec.scoring_layer;
  // A fixed timestamp keeps the file byte-identical between runs.
  writeFileSync(
    join(out, `${p.id}.json`),
    JSON.stringify({ persona_name: p.name, ...rec, timestamp: '2026-09-30T00:00:00.000Z' }, null, 2) + '\n',
  );
  console.log(
    `${p.name.padEnd(4, '　')} cap ${s.capacity.toFixed(1).padStart(5)}  will ${s.willingness.toFixed(1).padStart(5)}  ` +
      `comp_cap ${s.competence_cap.toFixed(1).padStart(5)}  → baseline ${s.baseline_risk.toFixed(1).padStart(5)} ` +
      `×${s.emotion_mult.toFixed(3)} −${s.bias_penalty.toFixed(1)} = ${s.effective_risk.toFixed(1).padStart(5)}  ` +
      `${zh(s.investor_type)}  σ* ${(s.target_vol * 100).toFixed(1)}%  護欄 ${s.guardrails.join(',') || '—'}  flags ${s.flags.join(',') || '—'}`,
  );
}
