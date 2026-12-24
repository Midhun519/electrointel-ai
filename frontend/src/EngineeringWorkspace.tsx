import { useEffect, useState } from 'react';
import CircuitGraph from './CircuitGraph';

const calculations:Record<string,string[]>={ohm:['current','resistance'],divider:['voltage','r1','r2'],series:['r1','r2'],parallel:['r1','r2'],rc:['resistance','capacitance'],reactance:['frequency','capacitance'],capacitor_energy:['capacitance','voltage'],diode:['current','forward_voltage'],rectifier:['peak_voltage','forward_voltage'],inverting:['rin','rf'],noninverting:['rin','rf'],summing:['input_a','input_b','r1','r2','rf'],switching:['voltage','current','rise','fall','frequency'],thermal:['ambient','power','thermal_resistance'],thermal_resistance:['temperature_rise','power']};
const units:Record<string,string>={current:'A',resistance:'Ω',voltage:'V',r1:'Ω',r2:'Ω',capacitance:'F',frequency:'Hz',forward_voltage:'V',rin:'Ω',rf:'Ω',rise:'s',fall:'s',ambient:'°C',power:'W',thermal_resistance:'°C/W',peak_voltage:'V',input_a:'V',input_b:'V',temperature_rise:'°C'};
const pretty=(s:string)=>s.replace(/_/g,' ');
async function post(path:string,body:unknown) {
  const response=await fetch('/api/engineering/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const data=await response.json(); if(!response.ok) throw new Error(typeof data.detail==='string'?data.detail:'Check the supplied inputs.');
  return data;
}

export default function EngineeringWorkspace({docs}:{docs:{id:string;name:string}[]}) {
  const [kind,setKind]=useState('ohm'),[values,setValues]=useState<Record<string,string>>({});
  const [check,setCheck]=useState<Record<string,string>>({}),[candidate,setCandidate]=useState<Record<string,string>>({});
  const [requirements,setRequirements]=useState<Record<string,string>>({}),[candidates,setCandidates]=useState<any[]>([]);
  const [question,setQuestion]=useState(''),[title,setTitle]=useState('Engineering report'),[notes,setNotes]=useState('');
  const [results,setResults]=useState<Record<string,any>>({}),[error,setError]=useState('');
  const [netlist,setNetlist]=useState('V1 in 0 5\nR1 in out 1000\nR2 out 0 1000\n.end');
  const [engine,setEngine]=useState('builtin'),[revA,setRevA]=useState(''),[revB,setRevB]=useState('');
  const [projects,setProjects]=useState<any[]>([]),[notice,setNotice]=useState('');
  const [catalogQuery,setCatalogQuery]=useState(''),[catalog,setCatalog]=useState<any[]>([]);
  const [manufacturer,setManufacturer]=useState(''),[lifecycle,setLifecycle]=useState('Unknown'),[lifecycleSource,setLifecycleSource]=useState('');
  const [graph,setGraph]=useState<any[]|null>(null);
  const [provider,setProvider]=useState(false),[external,setExternal]=useState(false),[image,setImage]=useState<File|null>(null),[imageConsent,setImageConsent]=useState(false);
  useEffect(()=>{fetch('/api/engineering/provider').then(r=>r.json()).then(d=>setProvider(!!d.configured)).catch(()=>{});},[]);
  const [compact,setCompact]=useState(()=>localStorage.getItem('electrointel-compact')==='1');
  useEffect(()=>{localStorage.setItem('electrointel-compact',compact?'1':'0');document.body.classList.toggle('compact',compact);},[compact]);
  useEffect(()=>{const receive=(e:Event)=>setResults(old=>({...old,comparison:(e as CustomEvent).detail}));
    window.addEventListener('electrointel-comparison',receive);return ()=>window.removeEventListener('electrointel-comparison',receive);},[]);
  const numeric=(obj:Record<string,string>,keys:string[])=>Object.fromEntries(keys.filter(k=>obj[k]!==undefined&&obj[k]!=='').map(k=>[k,Number(obj[k])]));
  async function run(name:string, body:unknown) {try{setError('');const execution=await post('assist',{tool:name,arguments:body});setResults(old=>({...old,[name]:execution.result}));}catch(e){setError(e instanceof Error?e.message:'Request failed');}}
  function fields(keys:string[], state:Record<string,string>, setter:(v:Record<string,string>)=>void, labels:Record<string,string>={}) {
    return keys.map(k=><label key={k}>{labels[k]||pretty(k)}<input type="number" step="any" value={state[k]||''} onChange={e=>setter({...state,[k]:e.target.value})}/></label>);
  }
  const checkKeys=['supply','supply_min','supply_max','load_current','current_limit','ambient','power','theta_ja','junction_max','output_high_min','input_high_min','output_low_max','input_low_max','regulator_output','regulator_dropout'];
  const candidateKeys=['page','vds','current_limit','vgs_limit','rds','rds_gate','theta_ja','junction_max'];
  const reqKeys=['voltage','current','gate','ambient'];
  const labels:Record<string,string>={supply:'Supply (V)',supply_min:'Recommended minimum (V)',supply_max:'Recommended maximum (V)',load_current:'Load (A)',current_limit:'Current limit (A)',ambient:'Ambient (°C)',power:'Power (W)',theta_ja:'θJA (°C/W)',junction_max:'Junction limit (°C)',page:'Source page',vds:'VDS rating (V)',vgs_limit:'Absolute VGS limit (V)',rds:'RDS(on) (Ω)',rds_gate:'RDS(on) test VGS (V)',voltage:'Bus voltage (V)',current:'Load (A)',gate:'Gate drive (V)'};
  function addCandidate() {
    if(!candidate.name||!candidate.document_id||candidateKeys.some(k=>!candidate[k])) {setError('Complete the candidate name, source and ratings.');return;}
    setCandidates([...candidates,{name:candidate.name,document_id:candidate.document_id,...numeric(candidate,candidateKeys)}]);setCandidate({});setError('');
  }
  async function saveCandidate() {
    if(!candidate.name||!candidate.document_id||candidateKeys.some(k=>!candidate[k])) {setError('Complete the candidate first.');return;}
    try {await post('catalog',{candidate:{name:candidate.name,document_id:candidate.document_id,...numeric(candidate,candidateKeys)},manufacturer,lifecycle,lifecycle_source:lifecycleSource});setNotice('Component saved to catalog');setError('');}
    catch(e){setError(e instanceof Error?e.message:'Catalog save failed');}
  }
  async function findCatalog() {
    try {const response=await fetch('/api/engineering/catalog?q='+encodeURIComponent(catalogQuery));if(!response.ok) throw new Error();setCatalog(await response.json());}
    catch {setError('Catalog search failed.');}
  }
  function reportBody() {
    const sections:Record<string,string>={'Requirements and notes':notes||'Not supplied'};
    for(const [name,result] of Object.entries(results)) sections[pretty(name)]=JSON.stringify(result,null,2).slice(0,30000);
    return {title,sections};
  }
  async function saveProject() {
    try {const saved=await post('projects',reportBody());setNotice('Saved '+saved.title);await listProjects();}
    catch(e){setError(e instanceof Error?e.message:'Save failed');}
  }
  async function listProjects() {
    try {const response=await fetch('/api/engineering/projects');if(!response.ok) throw new Error();setProjects(await response.json());}
    catch {setError('Could not load projects.');}
  }
  async function loadProject(id:string) {
    try {const response=await fetch('/api/engineering/projects/'+encodeURIComponent(id));if(!response.ok) throw new Error();
      const data=await response.json();setTitle(data.title);setNotes(data.sections['Requirements and notes']||'');
      const restored:Record<string,any>={};for(const [key,value] of Object.entries(data.sections as Record<string,string>)) {
        if(key==='Requirements and notes') continue;try{restored[key]=JSON.parse(value)}catch{restored[key]=value}
      }setResults(restored);setNotice('Project loaded');
    } catch {setError('Could not load project.');}
  }
  async function circuit() {
    try {setError('');const response=await fetch('/api/circuits/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({netlist,engine})});
      const data=await response.json();if(!response.ok) throw new Error(typeof data.detail==='string'?data.detail:'Circuit analysis failed');
      setResults(old=>({...old,circuit:data}));
    } catch(e){setError(e instanceof Error?e.message:'Circuit analysis failed');}
  }
  async function readSchematic() {
    if(!image||!imageConsent) return;
    if(image.size>2000000){setError('Image must be under 2 MB.');return;}
    try {
      const dataUrl=await new Promise<string>((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result));reader.onerror=reject;reader.readAsDataURL(image)});
      const response=await fetch('/api/circuits/schematic-draft',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({image:dataUrl,allow_external:true})});
      const data=await response.json();if(!response.ok) throw new Error(typeof data.detail==='string'?data.detail:'Schematic processing failed');
      if(data.draft.netlist) setNetlist(data.draft.netlist);setResults(old=>({...old,schematic:data.draft}));setError('');
    } catch(e){setError(e instanceof Error?e.message:'Schematic processing failed');}
  }
  async function revisions() {
    try {const response=await fetch('/api/engineering/revisions?a='+encodeURIComponent(revA)+'&b='+encodeURIComponent(revB));const data=await response.json();
      if(!response.ok) throw new Error('Revision comparison failed');setResults(old=>({...old,revisions:data}));setError('');
    } catch(e){setError(e instanceof Error?e.message:'Revision comparison failed');}
  }
  async function download() {
    try {setError('');
      const response=await fetch('/api/engineering/report',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(reportBody())});
      if(!response.ok) throw new Error('Report generation failed');
      const url=URL.createObjectURL(await response.blob());const link=document.createElement('a');link.href=url;link.download='electrointel-report.pdf';link.click();URL.revokeObjectURL(url);
    } catch(e) {setError(e instanceof Error?e.message:'Report generation failed');}
  }
  return <div className="engineering-workspace">
    {error&&<p role="alert">{error}</p>}
    <section id="calculations" className="panel"><h2>Engineering calculator</h2><select value={kind} onChange={e=>{setKind(e.target.value);setValues({});}}>{Object.keys(calculations).map(k=><option key={k} value={k}>{pretty(k)}</option>)}</select>
      {fields(calculations[kind],values,setValues,Object.fromEntries(calculations[kind].map(k=>[k,pretty(k)+' ('+units[k]+')'])))}
      <button onClick={()=>run('calculate',{kind,values:numeric(values,calculations[kind])})}>Calculate</button>
      {results.calculate&&<p>{results.calculate.value} {results.calculate.unit} · {results.calculate.formula}<br/>{results.calculate.substitution}<br/>{results.calculate.assumptions.join(' ')}</p>}
    </section>
    <section id="checks" className="panel"><h2>Compatibility and thermal checks</h2><p>Enter recommended operating limits from the datasheet.</p>
      {fields(checkKeys,check,setCheck,labels)}<button onClick={()=>run('check',numeric(check,checkKeys))}>Check constraints</button>
      {results.check?.checks.map((c:any,i:number)=><p key={i}><b>{c.severity}</b> · {c.description}<br/>{c.action}</p>)}
    </section>
    <section id="selection" className="panel"><h2>MOSFET selection</h2><p>Enter verified ratings and source pages for each candidate. Checks are preliminary.</p>
      <label>Catalog search<input value={catalogQuery} onChange={e=>setCatalogQuery(e.target.value)}/></label><button onClick={findCatalog}>Search catalog</button>
      {catalog.map(entry=><p key={entry.id}><button onClick={()=>{setCandidate(Object.fromEntries(Object.entries(entry.candidate).map(([k,v])=>[k,String(v)])));setManufacturer(entry.manufacturer);setLifecycle(entry.lifecycle);setLifecycleSource(entry.lifecycle_source)}}>{entry.candidate.name}</button> {entry.lifecycle}</p>)}
      <button onClick={async()=>{try{const r=await fetch('/api/engineering/knowledge');if(!r.ok) throw new Error();setGraph((await r.json()).edges)}catch{setError('Knowledge graph unavailable')}}}>View catalog links</button>
      {graph&&<details open><summary>Catalog relationships</summary>{graph.map((edge,i)=><p key={i}>{edge.from} · {edge.relation} · {edge.to}{edge.page?' · Page '+edge.page:''}</p>)}</details>}
      {fields(reqKeys,requirements,setRequirements,labels)}
      <label>Candidate name<input value={candidate.name||''} onChange={e=>setCandidate({...candidate,name:e.target.value})}/></label>
      <label>Source document<select value={candidate.document_id||''} onChange={e=>setCandidate({...candidate,document_id:e.target.value})}><option value="">Select</option>{docs.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select></label>
      {fields(candidateKeys,candidate,setCandidate,labels)}<button onClick={addCandidate}>Add candidate</button>
      <label>Manufacturer<input value={manufacturer} onChange={e=>setManufacturer(e.target.value)}/></label>
      <label>Lifecycle status<input value={lifecycle} onChange={e=>setLifecycle(e.target.value)}/></label>
      <label>Lifecycle source and date<input value={lifecycleSource} onChange={e=>setLifecycleSource(e.target.value)}/></label>
      <button onClick={saveCandidate}>Save candidate to catalog</button>
      {candidates.map((c,i)=><p key={i}>{c.name} <button onClick={()=>setCandidates(candidates.filter((_,j)=>i!==j))}>Remove</button></p>)}
      <button disabled={!candidates.length} onClick={()=>run('select',{...numeric(requirements,reqKeys),candidates})}>Evaluate shortlist</button>
      {results.select?.candidates.map((c:any,i:number)=><p key={i}><b>{c.name} · {c.status}</b><br/>{c.power_w} W · {c.junction_c} °C · Page {c.page}<br/>{c.issues.join(' ')}</p>)}
      {results.select?.assumptions.map((s:string)=><p key={s}>{s}</p>)}
    </section>
    <section id="research" className="panel"><h2>Research assistant</h2><p>Search across the indexed library for supporting evidence.</p>
      {provider?<label>Send retrieved excerpts to OpenAI for interpretation<input type="checkbox" checked={external} onChange={e=>setExternal(e.target.checked)}/></label>:<p>Local evidence mode. Configure the model provider to enable interpretation.</p>}
      <input className="wide" value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Engineering question"/>
      <button disabled={question.trim().length<2} onClick={()=>run('research',{question,use_model:provider&&external})}>Find evidence</button>
      {results.research?.interpretation&&<div><h3>Model interpretation</h3><p>{results.research.interpretation.interpretation}</p>
        {results.research.interpretation.citations.map((n:number)=><p key={n}>[{n}] {results.research.evidence[n]?.document} · Page {results.research.evidence[n]?.page}</p>)}
        {results.research.interpretation.limitations.map((s:string)=><p key={s}>{s}</p>)}</div>}
      {results.research?.evidence.map((e:any,i:number)=><blockquote key={i}>{e.document} · Page {e.page}<p>{e.excerpt}</p></blockquote>)}
    </section>
    <section id="circuit" className="panel"><h2>Circuit analysis</h2><p>Enter linear DC R, V and I elements in SI units. Node 0 is ground.</p>
      {provider&&<details><summary>Draft from schematic image</summary><input type="file" accept="image/png,image/jpeg" onChange={e=>setImage(e.target.files?.[0]||null)}/>
        <label>Send this image to OpenAI for analysis<input type="checkbox" checked={imageConsent} onChange={e=>setImageConsent(e.target.checked)}/></label>
        <button disabled={!image||!imageConsent} onClick={readSchematic}>Create draft for review</button></details>}
      {results.schematic&&<div><p>Review every connection before analysis.</p><pre>{JSON.stringify(results.schematic,null,2)}</pre></div>}
      <textarea value={netlist} onChange={e=>setNetlist(e.target.value)} rows={6}/>
      <select value={engine} onChange={e=>setEngine(e.target.value)}><option value="builtin">Built-in DC solver</option><option value="ngspice">ngspice if installed</option></select>
      <button onClick={circuit}>Analyze circuit</button>
      {results.circuit&&<><p>{results.circuit.engine}</p><CircuitGraph elements={results.circuit.bom}/><table><thead><tr><th>Node</th><th>Voltage (V)</th></tr></thead><tbody>{Object.entries(results.circuit.node_voltages).map(([n,v])=><tr key={n}><td>{n}</td><td>{String(v)}</td></tr>)}</tbody></table>
        <details><summary>Bill of materials</summary><pre>{JSON.stringify(results.circuit.bom,null,2)}</pre></details><p>{results.circuit.limitations}</p></>}
    </section>
    <section id="revisions" className="panel"><h2>Datasheet revision comparison</h2>
      {[revA,revB].map((v,i)=><label key={i}>Revision {i+1}<select value={v} onChange={e=>(i===0?setRevA:setRevB)(e.target.value)}><option value="">Select document</option>{docs.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select></label>)}
      <button disabled={!revA||!revB||revA===revB} onClick={revisions}>Compare revisions</button>
      {results.revisions&&<div className="answer"><p>{results.revisions.limitations}</p>{results.revisions.changes.slice(0,20).map((c:any,i:number)=><blockquote key={i}>{c.type}<p>{c.before.map((x:any)=>'Page '+x.page+': '+x.text).join('\n')}</p><p>{c.after.map((x:any)=>'Page '+x.page+': '+x.text).join('\n')}</p></blockquote>)}</div>}
    </section>
    <section id="reports" className="panel"><h2>Engineering report</h2><label>Title<input value={title} onChange={e=>setTitle(e.target.value)}/></label>
      <textarea value={notes} onChange={e=>setNotes(e.target.value)} placeholder="Requirements, assumptions and risks"/>
      <p>Includes the latest results from the tools above.</p><button disabled={!title.trim()} onClick={download}>Download PDF</button>
      <button disabled={!title.trim()} onClick={saveProject}>Save project</button><button onClick={listProjects}>Load projects</button>
      {notice&&<p>{notice}</p>}{projects.map(p=><p key={p.id}><button onClick={()=>loadProject(p.id)}>{p.title}</button></p>)}
    </section>{error&&<p role="alert">{error}</p>}
    <section id="settings" className="panel"><h2>Settings</h2><label>Compact workspace<input type="checkbox" checked={compact} onChange={e=>setCompact(e.target.checked)}/></label></section>
  </div>;
}
