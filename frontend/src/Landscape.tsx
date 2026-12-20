function Landscape() {
  // Fixed seed keeps ridge lines, trees and paper details stable across week changes.
  let seed = 231
  const rand = () => ((seed = seed * 16807 % 2147483647) / 2147483647)
  function ridge(values: number[], color: string, detail: number, forest = false) {
    const points: number[] = []
    for (let i = 0; i <= 240; i++) {
      const x = i * (values.length-1) / 240
      const j = Math.floor(x)
      points.push(values[j]+((values[j+1] ?? values[j])-values[j])*(x-j)
        + detail*(Math.sin(i*.41)+Math.cos(i*.17)*1.4+rand()*2))
    }
    return <g fill={color}>
      <path d={'M0,260 L'+points.map((y,x) => x+','+y.toFixed(1)).join(' ')+'L240 260Z'}/>
      {forest && points.map((y,x) => {
        const height = (3+rand()**3*18)*(0.6+Math.abs(x-120)/120)
        return <use key={x} href="#fir" transform={'translate('+x+' '+(y+2)+') scale('+height/40+')'}/>
      })}
    </g>
  }

  return <svg viewBox="0 0 240 260" aria-hidden="true" className="landscape">
    <defs>
      <path id="fir" d="M-1 1V-6L-9 -4 -6 -8 -8 -7 -4 -14 -7 -12 -3 -20 -5 -18 -2 -26 -3 -24 0 -40 3 -25 2 -26 5 -18 3 -19 7 -12 4 -13 8 -6 5 -8 9 -4 1 -6V1Z"/>
      <linearGradient id="mist" x2="0" y2="1">
        <stop stopColor="#f7f4eb" stopOpacity="0"/><stop offset="1" stopColor="#f7f4eb" stopOpacity=".66"/>
      </linearGradient>
      <filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".67" numOctaves="3" stitchTiles="stitch"/></filter>
    </defs>
    <circle cx="155" cy="69" r="22" fill="#e4c99c"/>
    <g fill="none" stroke="#8f886e" strokeLinecap="round" strokeWidth="1.2">
      <path d="M49 54q5 -2 9 2 2 -5 7 -6M70 43q4 -1 6 2 3 -4 6 -4M84 60q3 -1 6 2 2 -4 5 -4"/>
    </g>
    {ridge([80,89,110,108,117,105,97,80,94,101,90,80,91,66,73], '#e4dece',1.45)}
    {ridge([86,104,116,122,108,116,137,131,117,122,109,114,105,111,86], '#d1cbb5',1.2)}
    <path fill="url(#mist)" d="M0 102H240V160H0z"/>
    {ridge([113,126,130,144,147,160,169,141,147,146,130,118,126,110,100], '#c3bda2',1.35)}
    {ridge([121,135,144,152,157,170,179,192,190,174,161,146,155,153,134], '#aaa78b',.8,true)}
    <path fill="url(#mist)" d="M0 134H240V208H0z"/>
    {ridge([163,178,184,192,187,193,204,200,195,185,183,168,155], '#919478',.85,true)}
    {ridge([178,189,203,199,209,223,225,215,208,197,188], '#73785f',.7,true)}
    {ridge([192,202,218,224,237,240,246,238,231,212], '#575f4a',.6,true)}
    <g fill="#575f4a">
      <use href="#fir" transform="translate(14 213) scale(1.85)" />
      <use href="#fir" transform="translate(34 225) scale(1.42)" />
      <use href="#fir" transform="translate(220 236) scale(1.31)" />
      <use href="#fir" transform="translate(236 224) scale(1.92)" />
    </g>
    <path filter="url(#grain)" opacity=".11" d="M0 0H240V260H0z"/>
  </svg>
}

export const scenery = <Landscape />
