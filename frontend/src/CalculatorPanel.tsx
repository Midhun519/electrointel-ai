import { useState } from 'react';
import { nanocoulombsToCoulombs, kilohertzToHertz } from './calculationUnits';

export default function CalculatorPanel() {
  const [values,setValues]=useState({current:'5',resistance:'0.02',charge:'20',voltage:'10',frequency:'100'});
  const [result,setResult]=useState<any>(null), [error,setError]=useState('');
  async function calculate() {
    const n=Object.fromEntries(Object.entries(values).map(([k,v])=>[k,Number(v)]));
    if(Object.values(n).some(v=>!Number.isFinite(v)||v<0)||n.current<=0||n.resistance<=0) {setError('Enter positive current and resistance, and nonnegative values for the remaining fields.');setResult(null);return;}
    try {
      const response=await fetch('/api/calculations/mosfet',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({current_a:n.current,rds_on_ohm:n.resistance,gate_charge_c:nanocoulombsToCoulombs(n.charge),gate_voltage_v:n.voltage,switching_frequency_hz:kilohertzToHertz(n.frequency)})});
      const data=await response.json(); if(!response.ok) throw new Error('Calculation failed');
      setResult(data);setError('');
    } catch(e) {setError(e instanceof Error?e.message:'Calculation failed');setResult(null);}
  }
  const labels={current:'Current (A)',resistance:'RDS(on) (Ω)',charge:'Gate charge (nC)',voltage:'Gate voltage (V)',frequency:'Switching frequency (kHz)'};
  return <section id="calculator"><h2>MOSFET calculations</h2>
    {(Object.keys(labels) as (keyof typeof labels)[]).map(k=><label key={k}>{labels[k]}<input type="number" min="0" step="any" value={values[k]} onChange={e=>{setValues({...values,[k]:e.target.value});setResult(null)}}/></label>)}
    <button onClick={calculate}>Calculate losses</button>{error&&<p>{error}</p>}
    {result&&<div className="answer">{result.results.map((r:any)=><p key={r.name}><b>{r.name} · {r.value} {r.unit}</b><br/>{r.formula}</p>)}{result.assumptions.map((s:string)=><p key={s}>{s}</p>)}</div>}
  </section>;
}
