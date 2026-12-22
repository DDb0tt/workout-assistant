import catalog from '../../algorithm/data/catalog.json' with {type:'json'}
import defaults from '../../algorithm/data/defaults.json' with {type:'json'}

export const parts=catalog.body_part_options
export const items=catalog.items
export type CustomExercise={name:string,part:string}
export const linkedPairs=Object.keys(defaults.linked_days).map(k=>k.split('|'))
export function currentPart(value:string) {
  return value==='腿'||value==='臀'?'臀腿':value==='全身'?'有氧':value
}
export function allItems(custom:CustomExercise[]=[]) {
  return [...items,...custom.map(({name,part})=>({
    name,english:'',aliases:[] as string[],areas:[part],primary_body_part:part
  }))]
}
export function exerciseError(custom:CustomExercise[],name:string,except?:string) {
  const normalize=(n:string)=>n.normalize('NFKC').toLowerCase().replace(/\s/g,'')
  const input=normalize(name)
  if(!input) return '请填写动作名称。'
  const duplicate=allItems(custom).some(x=>x.name!==except &&
    [x.name,x.english,...x.aliases].some(text=>normalize(text)===input))
  return duplicate?'动作名称已存在，请检查名称或别名。':''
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
  travel_minutes:number
  part_minutes:Record<string,number>
  recovery_days:Record<string,number>
  linked_days:Record<string,number>
  custom_exercises:CustomExercise[]
  goals:Record<string,Goal>
  pairs:Record<string,boolean>
}

export function fresh():Profile {
  return {...structuredClone(defaults),selected:[],custom_exercises:[],rooms:true,goals:{},pairs:{}}
}
export function migrateProfile(saved:Partial<Profile>):Profile {
  const base=fresh()
  const times:Profile['part_minutes']=saved.part_minutes??{}
  const goals:Profile['goals']=saved.goals??{}
  // Profiles with the old three symmetric links stored even untouched defaults.
  const oldLinks=saved.linked_days
  const recovery={...base.recovery_days,...saved.recovery_days}
  const links:Profile['linked_days']={...base.linked_days}
  if(oldLinks && !('臀腿|有氧' in oldLinks)) {
    for(const part of ['肩','腹']) if(recovery[part]===0) recovery[part]=1
    for(const [a,b] of linkedPairs) {
      const key=a+'|'+b
      const old=oldLinks[pairKey(a,b)]
      if(old!=null && old!==(a==='臀腿'||b==='臀腿'?2:1)) links[key]=old
    }
  } else Object.assign(links,oldLinks)
  const pairs:Profile['pairs']={}
  const result:Profile={
    ...base,rooms:saved.rooms??base.rooms,selected:saved.selected??[],
    weekly_days:saved.weekly_days??base.weekly_days,
    daily_sessions:saved.daily_sessions??base.daily_sessions,
    max_parts:Math.min(parts.length,saved.max_parts??base.max_parts),
    travel_minutes:saved.travel_minutes??base.travel_minutes,
    warmup_minutes:saved.warmup_minutes??base.warmup_minutes,
    max_session_minutes:saved.max_session_minutes??base.max_session_minutes,
    recovery_days:recovery,
    linked_days:links,
    custom_exercises:saved.custom_exercises??[],pairs
  }
  for(const p of parts) {
    const previous=p==='有氧'?'全身':p
    result.part_minutes[p]=times[p]??times[previous]??base.part_minutes[p]
    if(goals[p]??goals[previous]) result.goals[p]=goals[p]??goals[previous]
  }
  // Old profiles stored all minutes. A value equal to its old default has no edit flag.
  if(times['臀腿']==null) {
    if(times['腿']!=null && times['腿']!==40) result.part_minutes['臀腿']=times['腿']
    else if(times['臀']!=null && times['臀']!==30) result.part_minutes['臀腿']=times['臀']
  }
  if(!goals['臀腿'] && (goals['臀']||goals['腿'])) {
    const merged={...goals['臀'],...goals['腿']}
    if(merged.target!=null && merged.max!=null && merged.target>merged.max) {
      if(goals['腿']?.target!=null) delete merged.max
      else delete merged.target
    }
    result.goals['臀腿']=merged
  }
  for(const [key,enabled] of Object.entries(saved.pairs??{})) {
    const old=key.split('|')
    const [a,b]=old.map(currentPart)
    if(a===b || !parts.includes(a) || !parts.includes(b)) continue
    const next=pairKey(a,b)
    if(old.includes('臀') && next in pairs) continue
    pairs[next]=enabled
  }
  return result
}
export function loadProfile():Profile {
  try {return migrateProfile(JSON.parse(localStorage.getItem(profileKey)??'{}'))}
  catch {return fresh()}
}
export function selectedParts(names:string[],custom:CustomExercise[]=[]) {
  const chosen=new Set(allItems(custom).filter(i=>names.includes(i.name)).map(i=>i.primary_body_part))
  return parts.filter(p=>chosen.has(p))
}
export function matches(q:string,custom:CustomExercise[]=[]) {
  const clean=(s:string)=>s.toLowerCase().replace(/[\s-]/g,'')
  return allItems(custom).filter(i=>[i.name,i.english,...i.aliases].some(n=>clean(n).includes(clean(q))))
}

export function pairKey(a:string,b:string) {
  return [a,b].sort().join('|')
}
const strong=[['胸','臂（三头）'],['背','臂（二头）']]
const common=[['胸','肩'],['肩','臂（二头）'],['肩','臂（三头）'],['臂（二头）','臂（三头）']]
export function permitted(p:Profile,a:string,b:string) {
  const key=pairKey(a,b)
  return p.pairs[key] ?? ([a,b].some(n=>n==='腹'||n==='有氧') ||
    [...strong,...common].some(([x,y])=>pairKey(x,y)===key))
}

// Match the planner's minimum-cover reference. Actual dates and recovery are solved later.
export function reference(p:Profile) {
  const active=selectedParts(p.selected,p.custom_exercises).filter(part=>p.goals[part]?.max!==0)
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
