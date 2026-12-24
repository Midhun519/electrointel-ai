import { useState } from 'react';

export default function Comparison({docs}:{docs:{id:string;name:string}[]}) {
  const [a,setA]=useState(''), [b,setB]=useState('');
  const [pairs,setPairs]=useState<any[]|null>(null), [message,setMessage]=useState('');
  async function compare() {
    setMessage('Comparing…'); setPairs(null);
    try {
      const response=await fetch('/api/comparison?a='+encodeURIComponent(a)+'&b='+encodeURIComponent(b));
      const data=await response.json();
      if(!response.ok) throw new Error(data.detail || 'Comparison failed');
      setPairs(data.pairs); window.dispatchEvent(new CustomEvent('electrointel-comparison',{detail:{a,b,...data}}));
      setMessage(data.truncated?'Showing the first 100 matches.':'');
    } catch(error) { setMessage(error instanceof Error?error.message:'Comparison failed'); }
  }
  const select=(value:string, change:(v:string)=>void, label:string)=><label>{label}<select value={value} onChange={e=>{change(e.target.value);setPairs(null);setMessage('')}}><option value="">Select datasheet</option>{docs.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select></label>;
  return <section id="comparison"><h2>Component comparison</h2><p>Match candidate parameters by name, unit and limit.</p>
    {select(a,setA,'Component A')}{select(b,setB,'Component B')}
    <button disabled={!a||!b||a===b} onClick={compare}>Compare specifications</button>
    {message&&<p>{message}</p>}
    {pairs&&<div className="comparison-results">{!pairs.length?<p>No matching fields found. Re-upload older PDFs to extract table rows.</p>:pairs.map((pair,n)=><article key={n}>
      <b>{pair.a.symbol||pair.a.parameter} · {pair.a.limit} · {pair.a.rating_category||'unknown category'}</b>
      <p>A: {pair.a.value} {pair.a.unit} · Page {pair.a.page}<br/>B: {pair.b.value} {pair.b.unit} · Page {pair.b.page}</p>
      <p>{pair.conditions_match?'Same extracted conditions':'Conditions missing or different. Verify before comparing.'}</p>
      <details><summary>Source rows</summary><p>A: {pair.a.source}</p><p>B: {pair.b.source}</p></details>
    </article>)}</div>}
  </section>;
}
