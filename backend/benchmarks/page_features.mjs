const stop = new Set(['the','of','and','at','for','in','a','to','with','what','is']);
const tokens = s => (s.toLowerCase().match(/[a-z]+|\d+(?:\.\d+)?/g) || []).filter(t => !stop.has(t));
const frequencies = new WeakMap();
function documentFrequency(pages) {
  if (!frequencies.has(pages)) {
    const counts = new Map();
    for (const page of pages) for (const term of new Set(tokens(page.text))) counts.set(term,(counts.get(term)||0)+1);
    frequencies.set(pages,counts);
  }
  return frequencies.get(pages);
}
export function features(question, page, pages) {
  const q = [...new Set(tokens(question))], words = tokens(page.text), set = new Set(words);
  const counts = documentFrequency(pages);
  const idf = t => Math.log(1 + (pages.length + 1) / (1 + (counts.get(t)||0)));
  const weights = q.map(idf), total = weights.reduce((a,b)=>a+b,0) || 1;
  const matched = q.reduce((a,t,i)=>a+(set.has(t)?weights[i]:0),0);
  const pairs = q.slice(1).map((t,i)=>`${q[i]} ${t}`);
  const normalized = words.join(' ');
  return [1, matched/total, q.filter(t=>set.has(t)).length/(q.length||1),
    pairs.filter(p=>normalized.includes(p)).length/(pairs.length||1),
    Math.min(1, matched/12), Math.min(1, words.length/1000)];
}

