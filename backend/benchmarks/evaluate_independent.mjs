// Held-out evaluation. These documents were not used to fit the model.
import {readFile, writeFile} from 'node:fs/promises';
import {features} from './page_features.mjs';
const load = async n => JSON.parse(await readFile(new URL(`./independent_pdfs/${n}.pdf.pages.json`,import.meta.url),'utf8'));
const model = JSON.parse(await readFile(new URL('../app/page_ranker.json',import.meta.url),'utf8'));
const sets = [
  {name:'ne555', id:'5bae0337-da2d-4be3-8d29-0b86fd538a5d', cases:[
    ['NE555 timing range', [1]], ['NE555 output current capability', [1,6]],
    ['NE555 pin configuration', [3]], ['NE555 absolute maximum supply voltage', [4]],
    ['NE555 operating free air temperature', [4]], ['NE555 thermal resistance', [5]],
    ['NE555 control voltage open circuit', [6]], ['NE555 switching characteristics', [7]]]},
  {name:'sn74hc00', id:'d22bfdca-057f-42cc-986e-256c667ac788', cases:[
    ['SN74HC00 operating voltage range', [1]], ['SN74HC00 operating temperature range', [1]],
    ['SN74HC00 pin configuration', [3]], ['SN74HC00 absolute maximum supply voltage', [4]],
    ['SN74HC00 thermal resistance', [5]], ['SN74HC00 propagation delay', [6,8]],
    ['SN74HC00 input capacitance', [5,6]], ['SN74HC00 function table', [10]]]},
];
const results=[];
for(const set of sets) {
  const pages=await load(set.name);
  for(const [question, expected] of set.cases) {
    const scored=pages.map(p=>{const x=features(question,p,pages);return {page:p.page, lexical:x[1], learned:x.reduce((a,v,i)=>a+v*model.weights[i],0)};});
    const top=key=>[...scored].sort((a,b)=>b[key]-a[key]).slice(0,3).map(p=>p.page);
    const response=await fetch(`https://electrointel.vercel.app/api/documents/${set.id}/ask`,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({question}),signal:AbortSignal.timeout(90000)});
    if(!response.ok) throw new Error(`Production request failed ${response.status}`);
    const production=(await response.json()).evidence.slice(0,3).map(e=>e.page);
    const ranks={lexical:top('lexical'), learned:top('learned'), production};
    const hits=Object.fromEntries(Object.entries(ranks).map(([k,v])=>[k,v.some(p=>expected.includes(p))]));
    results.push({document:set.name,question,expected,ranks,hits});
    console.log(set.name,question,JSON.stringify(hits));
  }
}
const totals=Object.fromEntries(['lexical','learned','production'].map(k=>[k,results.filter(r=>r.hits[k]).length]));
await writeFile(new URL('./independent_results.json',import.meta.url),JSON.stringify({total:results.length,totals,results},null,2));
console.log('Recall@3',totals,'of',results.length);
