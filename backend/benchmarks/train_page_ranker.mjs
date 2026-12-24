// Experimental supervised page relevance ranker. Requires extracted .pages.json files.
import {readFile, writeFile} from 'node:fs/promises';
const dir = new URL('./independent_pdfs/', import.meta.url);
const load = async name => JSON.parse(await readFile(new URL(`${name}.pdf.pages.json`, dir), 'utf8'));
const train = [
  ['LM358B wide supply range', [1,5]], ['LM358B recommended operating conditions', [5]],
  ['LM358B input offset voltage at 25 C', [6]], ['LM358B slew rate', [6]],
  ['LM358B gain bandwidth', [1,6]], ['LM358B quiescent current per amplifier', [7]],
  ['LM358B common mode voltage range', [5]], ['LM358B short circuit current', [6]],
  ['LM358B pin configuration and packages', [3]],
];
const holdout = [
  ['ATmega328P operating voltage', [2]], ['ATmega328P speed grade 16 MHz', [2,31]],
  ['ATmega328P programmable IO lines', [2]], ['ATmega328P ADC resolution', [5,205]],
  ['ATmega328P pin descriptions VCC ground', [4]], ['ATmega328P 16 bit timer counter', [1,89]],
  ['ATmega328P AVR RISC architecture processing speed', [6]], ['ATmega328P flash program memory size', [1,7,245]],
];
import { features } from './page_features.mjs';
function examples(pages, questions) {
  return questions.flatMap(([q, positives])=>pages.map(p=>({x:features(q,p,pages), y:Number(positives.includes(p.page))})));
}
const trainPages = await load('lm358b'), testPages = await load('atmega328p');
const samples = examples(trainPages,train); let weights = Array(6).fill(0);
for(let epoch=0;epoch<400;epoch++) {
  const gradient = Array(6).fill(0);
  for(const {x,y} of samples) {
    const z = x.reduce((a,v,i)=>a+v*weights[i],0), probability=1/(1+Math.exp(-z));
    const error=(probability-y)*(y?12:1);
    x.forEach((v,i)=>gradient[i]+=error*v);
  }
  weights=weights.map((w,i)=>w-0.15*(gradient[i]/samples.length+0.01*w));
}
function evaluate(pages, questions, learned) {
  return questions.map(([q, positive])=>{
    const ranked=pages.map(p=>{const x=features(q,p,pages);return {page:p.page, score:learned?x.reduce((a,v,i)=>a+v*weights[i],0):x[1]};}).sort((a,b)=>b.score-a.score);
    return {question:q, top3:ranked.slice(0,3).map(p=>p.page), hit:ranked.slice(0,3).some(p=>positive.includes(p.page))};
  });
}
const baseline=evaluate(testPages,holdout,false), learned=evaluate(testPages,holdout,true);
const report={trainingDocument:'LM358B', heldOutDocument:'ATmega328P', weights, featureVersion:1,
  baselineHits:baseline.filter(x=>x.hit).length, learnedHits:learned.filter(x=>x.hit).length, total:holdout.length, baseline, learned};
await writeFile(new URL('./page_ranker_experiment.json',import.meta.url),JSON.stringify(report,null,2));
await writeFile(new URL('../app/page_ranker.json',import.meta.url),JSON.stringify({featureVersion:1,weights},null,2));
console.log(`Held-out Recall@3: lexical ${report.baselineHits}/${report.total}, learned ${report.learnedHits}/${report.total}`);

