// Run with Node 20+ and set ELECTROINTEL_URL to the deployment origin.
import { readFile } from 'node:fs/promises';
const cases = JSON.parse(await readFile(new URL('./multi_datasheet.json', import.meta.url), 'utf8'));
const questions = {
  mosfet_drain_source_voltage: 'What is the rated voltage between drain and source?',
  mosfet_continuous_drain_current: 'What continuous current can the drain carry?',
  mosfet_rds_condition: 'What is the on resistance at a gate voltage of 4.5 V?',
  mosfet_total_gate_charge: 'What is Qg for a 10 V gate drive?',
  mosfet_package: 'Which package style is specified for this device?',
  esp32_cpu_frequency: 'How fast can the ESP32-C3 processor run?',
  esp32_package: 'What QFN package is shown for ESP32-C3?',
  esp32_gpio_count: 'How many GPIOs does the ESP32-C3 provide?',
  esp32_sram_capacity: 'What is the SRAM size on ESP32-C3?',
  stm32_max_clock: 'How fast can the STM32F401RE CPU run?',
  stm32_flash_capacity: 'What is the flash size of STM32F401RE?',
  stm32_sram_capacity: 'What is the SRAM size of STM32F401RE?',
  stm32_supply_voltage: 'What is the VDD range with supervisor disabled?',
};
const ids = JSON.parse(process.env.ELECTROINTEL_DOCUMENT_IDS || '{}');
const base = (process.env.ELECTROINTEL_URL || 'https://electrointel.vercel.app').replace(/\/$/, '');
let passed = 0, total = 0;
for (const test of cases.cases) {
  if (!ids[test.document] || !questions[test.id]) throw new Error(`Missing binding for ${test.id}`);
  const response = await fetch(`${base}/api/documents/${ids[test.document]}/ask`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question: process.env.ELECTROINTEL_ORIGINAL === '1' ? test.question : questions[test.id] }), signal: AbortSignal.timeout(90000),
  });
  if (!response.ok) throw new Error(`Request failed: ${response.status}`);
  const { evidence = [] } = await response.json();
  const hit = evidence.slice(0, cases.top_k).some(item => test.expected_pages.includes(item.page) &&
    (test.expected_terms || []).every(term => item.excerpt.toLowerCase().includes(term.toLowerCase())));
  total++; passed += Number(hit);
  console.log(`${hit ? 'PASS' : 'MISS'} ${test.id}`);
}
console.log(`Recall@${cases.top_k}: ${passed}/${total}`);
process.exitCode = passed === total ? 0 : 1;
