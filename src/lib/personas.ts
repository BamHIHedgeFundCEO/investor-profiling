// Example investors (安安、小晴、阿哲、子豪、凱文). Same fixture format as demo mode,
// scored by the same engine: their type and target volatility are derived on every
// run, never stored, so a persona cannot disagree with the questionnaire.
import file from '../data/personas.json';
import type { DemoScenario } from './demo';

interface PersonaFile {
  version: string;
  item_bank_version: string;
  note: string;
  scenarios: DemoScenario[];
}

const data = file as unknown as PersonaFile;
export const personaNote = data.note;
export const personas: DemoScenario[] = data.scenarios;
export const personaById = (id: string): DemoScenario | undefined => personas.find((p) => p.id === id);
