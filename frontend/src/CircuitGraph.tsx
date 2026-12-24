type Element={reference:string;nodes:string[]};
export default function CircuitGraph({elements}:{elements:Element[]}) {
  const nodes=[...new Set(elements.flatMap(e=>e.nodes))];
  const positions=Object.fromEntries(nodes.map((n,i)=>{const a=2*Math.PI*i/Math.max(nodes.length,1)-Math.PI/2;return [n,[220+145*Math.cos(a),150+105*Math.sin(a)]]}));
  return <svg viewBox="0 0 440 300" role="img" aria-label="Circuit connectivity graph" style={{width:'100%',maxHeight:320}}>
    {elements.map((e,i)=>{const [a,b]=e.nodes.map(n=>positions[n]);if(!a||!b)return null;return <g key={i}>
      <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke="#668ba5" strokeWidth="2"/>
      <text x={(a[0]+b[0])/2+5} y={(a[1]+b[1])/2-5} fill="#b5d9e5" fontSize="12">{e.reference}</text></g>})}
    {nodes.map(n=><g key={n}><circle cx={positions[n][0]} cy={positions[n][1]} r="9" fill="#1d826e"/><text x={positions[n][0]+12} y={positions[n][1]+4} fill="#d9f8ee" fontSize="12">{n}</text></g>)}
  </svg>;
}
