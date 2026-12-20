import catalog from '../../algorithm/data/catalog.json' with {type:'json'}
import defaults from '../../algorithm/data/defaults.json' with {type:'json'}

export const parts=catalog.body_part_options
export const items=catalog.items
export const groups:Record<string,string>={
  '胸':'chest','背':'back','腿':'legs','肩':'shoulders','腹':'core','臀':'glutes',
  '臂（二头）':'biceps','臂（三头）':'triceps','全身':'full_body',
}
export const profileKey='lianxu.profile.v1'
export type Goal={target?:number,max?:number}
export type Profile={
  selected:string[]
  rooms:boolean
  weekly_days:number
  max_session_minutes:number
  daily_sessions:number
  max_parts:number
  warmup_minutes:number
  part_minutes:Record<string,number>
  recovery_hours_by_group:Record<string,number>
  goals:Record<string,Goal>
  pairs:Record<string,boolean>
}

export function fresh():Profile {
  return {...structuredClone(defaults),selected:[],rooms:true,goals:{},pairs:{}}
}
export function loadProfile():Profile {
  try {
    const base=fresh()
    const saved=JSON.parse(localStorage.getItem(profileKey)??'{}')
    return {...base,...saved,part_minutes:{...base.part_minutes,...saved.part_minutes}}
  }
  catch {return fresh()}
}
export function selectedParts(names:string[]) {
  const chosen=new Set(items.filter(i=>names.includes(i.name)).map(i=>i.primary_body_part))
  return parts.filter(p=>chosen.has(p))
}
export function matches(q:string) {
  const clean=(s:string)=>s.toLowerCase().replace(/[\s-]/g,'')
  return items.filter(i=>[i.name,i.english,...i.aliases].some(n=>clean(n).includes(clean(q))))
}

export function pairKey(a:string,b:string) {
  return [a,b].sort().join('|')
}
const strong=[['胸','臂（三头）'],['背','臂（二头）'],['腿','臀']]
const common=[['胸','肩'],['肩','臂（二头）'],['肩','臂（三头）'],['臂（二头）','臂（三头）']]
export function permitted(p:Profile,a:string,b:string) {
  const key=pairKey(a,b)
  return p.pairs[key] ?? ([a,b].some(n=>n==='腹'||n==='全身') ||
    [...strong,...common].some(([x,y])=>pairKey(x,y)===key))
}

// Match the planner's minimum-cover reference. Actual dates and recovery are solved later.
export function reference(p:Profile) {
  const active=selectedParts(p.selected).filter(part=>p.goals[part]?.max!==0)
  const size=1<<active.length
  const choices:number[]=[]
  let full=0
  for(let mask=1;mask<size;mask++) {
    const set=active.filter((_,i)=>mask & (1<<i))
    if(set.length>p.max_parts || set.reduce((s,n)=>s+p.part_minutes[n],p.warmup_minutes)>p.max_session_minutes) continue
    if(!set.every((a,i)=>set.slice(i+1).every(b=>permitted(p,a,b)))) continue
    choices.push(mask)
    full|=mask
  }
  const cost=Array<number>(size).fill(Infinity)
  cost[0]=0
  for(let i=0;i<size;i++) for(const c of choices) cost[i|c]=Math.min(cost[i|c],cost[i]+1)
  const ratio=cost[full]?Math.max(1,p.daily_sessions*p.weekly_days/cost[full]):0
  const missing=active.filter((_,i)=>!(full & (1<<i)))
  function label(part:string) {
    const cap=p.goals[part]?.max??Infinity
    if(cap===0) return '停用'
    if(missing.includes(part)) return '时长不足'
    const lo=Math.min(cap,Math.floor(ratio)),hi=Math.min(cap,Math.ceil(ratio))
    return String(lo)+(lo===hi?'':'–'+hi)+' 次'
  }
  return {minimum:cost[full],missing,label}
}
