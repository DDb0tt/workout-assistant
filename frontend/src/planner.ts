import { addWeeks, format } from 'date-fns'
import { dateKey, days, monday, travelBounds, weekRules, weekdays, type Entry, type Rule } from './calendar.ts'
import { allItems, items, currentPart, parts, selectedParts, type Profile, type CustomExercise } from './profile.ts'

export type Outcome='completed'|'missed'
export type Session={combo:string,start:string}
export type Workout=Session & {
  end:string, occupied_start?:string, training_end?:string, label:string, fixed:boolean, exercises:{part:string,name:string}[]
}
type Selection={selected:string[],recommendation_seed:number,offered:Record<string,string[]>}
export type ResponsePlan={
  strategy?:'weighted'
  status:'OPTIMAL'|'FEASIBLE'
  selection:Selection, plan:Workout[], sessions:Session[], metrics:{D:number,U:number,M:number,G:number,C:number,R:number}
}
export type WeekPlan={
  anchor?:string
  result?:Pick<ResponsePlan,'selection'|'plan'|'sessions'>
  locked:string[]
  past:Workout[]
  marks:Record<string,Outcome>
}
export type Card=Entry & {workout:Workout}
export const emptyPlan=():WeekPlan=>({locked:[],marks:{},past:[]})
const planPrefix='lianxu.plan.v1.'
export const weekKey=(date:Date)=>planPrefix+dateKey(monday(date))
export const key=(s:Session)=>s.combo+'@'+s.start
export const minute=(d:Date)=>format(d,"yyyy-MM-dd'T'HH:mm")

// Fixed labels retain the exercise order. Automatic labels use the catalog order.
function currentCombo(combo:string) {
  const i=combo.indexOf('｜')+1
  const names=[...new Set(combo.slice(i).split('＋').map(currentPart))]
  if(!i) names.sort((a,b)=>parts.indexOf(a)-parts.indexOf(b))
  return combo.slice(0,i)+names.join('＋')
}
function currentKey(id:string) {
  const i=id.lastIndexOf('@')
  return i<0?id:currentCombo(id.slice(0,i))+id.slice(i)
}
function currentWorkout(w:Workout):Workout {
  const combo=currentCombo(w.combo)
  return {...w,combo,label:combo.slice(combo.indexOf('｜')+1),
    exercises:w.exercises.map(a=>({...a,part:currentPart(a.part)}))}
}
function migrateWeek(w:WeekPlan):WeekPlan {
  const result=w.result
  const offered:Record<string,string[]>={}
  if(result) for(const [part,names] of Object.entries(result.selection.offered??{})) {
    const p=currentPart(part)
    offered[p]=[...new Set([...(offered[p]??[]),...names])].slice(0,2)
  }
  return {...w,locked:w.locked.map(currentKey),past:w.past.map(currentWorkout),
    marks:Object.fromEntries(Object.entries(w.marks).map(([k,v])=>[currentKey(k),v])),
    result:result?{selection:{...result.selection,offered},plan:result.plan.map(currentWorkout),
      sessions:result.sessions.map(s=>({...s,combo:currentCombo(s.combo)}))}:undefined}
}
export function readWeek(date:Date):WeekPlan {
  try {
    const raw=localStorage.getItem(weekKey(date))
    return raw?migrateWeek(JSON.parse(raw)):emptyPlan()
  } catch {return emptyPlan()}
}

// Each dated key holds one week's generated sessions, locks and execution history.
export function savedPlanKeys(storage:Storage) {
  return Object.keys(storage).filter(k=>k.startsWith(planPrefix) &&
    /^\d{4}-\d{2}-\d{2}$/.test(k.slice(planPrefix.length)))
}

export function inSavedPlan(name:string) {
  const first=weekKey(new Date())
  try {
    return Object.keys(localStorage).some(k=>{
      if(!k.startsWith(planPrefix) || k<first) return false
      const week:WeekPlan=JSON.parse(localStorage.getItem(k)??'{}')
      return week.result?.selection.selected.includes(name) ||
        week.result?.plan.some(w=>w.exercises.some(e=>e.name===name))
    })
  } catch {return true}
}

// Completed dates seed soft objectives. Last date per part carries hard recovery across horizons.
export function priorTraining(start:Date,storage:Storage) {
  const before=weekKey(start)
  const dates=new Set<string>()
  const byPart:Record<string,string>={}
  for(const k of Object.keys(storage).filter(k=>k.startsWith(planPrefix) && k<before)) {
    try {
      const saved:WeekPlan=JSON.parse(storage.getItem(k)??'{}')
      for(const [id,outcome] of Object.entries(saved.marks??{})) {
        const day=/@(\d{4}-\d{2}-\d{2})T\d{2}:\d{2}$/.exec(id)?.[1]
        if(outcome!=='completed' || !day || planPrefix+day>=before) continue
        dates.add(day)
        const combo=currentCombo(id.slice(0,id.lastIndexOf('@')))
        for(const p of combo.slice(combo.indexOf('｜')+1).split('＋')) {
          if(parts.includes(p) && (!byPart[p] || byPart[p]<day)) byPart[p]=day
        }
      }
    } catch {continue}
  }
  return {days:[...dates].sort().slice(-2),byPart}
}

export function priorTrainingDays(start:Date,storage:Storage) {
  return priorTraining(start,storage).days
}

export function resolveFixedRules(rules:Rule[],custom:CustomExercise[],travel=0) {
  const lookup=new Map(allItems(custom).map(x=>[x.name,x.primary_body_part]))
  return rules.map(r=>{
    if(r.tone!=='training') return r
    const exerciseParts=(r.exercises??[]).map(n=>lookup.get(n)??'未知部位')
    return {...r,...travelBounds(r,travel),exerciseParts,title:[...new Set(exerciseParts)].join(' + ')}
  })
}

export function fixedWorkout(rule:Rule,date:string):Workout {
  const exercises=(rule.exercises??[]).map((name,i)=>({name,part:rule.exerciseParts?.[i]??items.find(x=>x.name===name)?.primary_body_part??"未知部位"}))
  const label=[...new Set(exercises.map(i=>i.part))].join('＋')
  return {label,combo:'固定'+(rule.day+1)+'@'+rule.start+'｜'+label,exercises,
    start:date+'T'+rule.start,training_end:date+'T'+rule.end,
    occupied_start:date+'T'+(rule.depart||rule.start),end:date+'T'+(rule.returnAt||rule.end),fixed:true}
}

export function cards(focus:Date,rules:Rule[],plan:WeekPlan):Card[] {
  const dates=days(focus).map(dateKey)
  const fixed=weekRules(rules,focus).filter(r=>r.tone==='training').map(r=>fixedWorkout(r,dates[r.day]))
  const scheduled=(plan.result?.plan??[]).filter(w=>!w.fixed)
  const unique=new Map([...fixed,...scheduled,...plan.past].map(w=>[key(w),w]))
  return [...unique.values()].map(w=>({
    day:dates.indexOf(w.start.slice(0,10)), start:w.start.slice(11), end:(w.training_end??w.end).slice(11),
    depart:w.occupied_start?.slice(11),returnAt:w.end.slice(0,10)>w.start.slice(0,10)?'24:00':w.end.slice(11),
    title:w.label.replaceAll('＋',' + ').replace(/臂（(二头|三头)）/g,'$1'), location:'',
    tone:'training',workout:w, locked:plan.locked.includes(key(w)), outcome:plan.marks[key(w)],
  }))
}

export function conflictMessage(date:Date,rules:Rule[],plan:WeekPlan,now:string) {
  const current=weekRules(rules,date)
  for(const c of cards(date,rules,plan)) {
    if (c.workout.start<now || c.workout.fixed) continue
    const lo=c.depart??c.start, hi=c.returnAt??c.end
    const event=current.find(r=>r.day===c.day&&r.tone==='sand'&&r.start<hi&&r.end>lo)
    const fits=current.some(r=>r.day===c.day&&r.tone==='window'&&r.start<=lo&&r.end>=hi)
    const fixed=current.find(r=>r.day===c.day&&r.tone==='training'&&(r.depart||r.start)<hi&&(r.returnAt||r.end)>lo)
    if(event||fixed||!fits) return weekdays[c.day]+' '+c.start+' 的'+c.title+
      (event||fixed?'与「'+(event??fixed)!.title+'」冲突。':'超出可用时间。')+
      (c.locked?'请先解锁该场训练。':'')
  }
  return ''
}

export function planDates(focus:Date):[Date,Date] {
  const start=monday(focus)
  return [start,addWeeks(start,1)]
}

export type Pair=[WeekPlan,WeekPlan]
export function readPair(start:Date):Pair {
  const [first,second]=planDates(start)
  return [readWeek(first),readWeek(second)]
}

// Use actual saved cards, including recurring fixed training, for the week switcher.
export function weekPreview(date:Date,rules:Rule[],plan:WeekPlan) {
  const first=cards(date,rules,plan).filter(c=>c.day>=0 && !c.outcome)
    .sort((a,b)=>a.workout.start.localeCompare(b.workout.start))[0]
  if(first) {
    const when=format(days(date)[first.day],'M月d日')+' '+first.start
    return {ready:true,detail:when+' '+first.title}
  }
  if(!weekRules(rules,date).some(r=>r.tone==='window'))
    return {ready:false,detail:'没有可用时间。请在第 2 步添加时段，或勾选每周重复。'}
  if(!plan.result)
    return {ready:false,detail:'尚未生成计划。可回到今天，点击「重新规划」补排。'}
  return {ready:false,detail:'未排入训练，请检查时段长度、日程冲突和恢复间隔。'}
}

// From the second tab, keep the original joint horizon until its first week expires.
export function replanStart(focus:Date,clock:Date,visible:WeekPlan,prior:WeekPlan) {
  const start=monday(focus)
  const prev=addWeeks(start,-1)
  return clock<start && visible.anchor===dateKey(prev) && prior.anchor===visible.anchor &&
    prior.result && visible.result ? prev : start
}

export function storePair(start:Date,pair:Pair,storage:Storage=localStorage) {
  const keys=planDates(start).map(weekKey)
  const previous=storage.getItem(keys[0])
  const values=pair.map(w=>JSON.stringify(w))
  storage.setItem(keys[0],values[0])
  try {
    storage.setItem(keys[1],values[1])
  } catch(error) {
    if(previous===null) storage.removeItem(keys[0])
    else storage.setItem(keys[0],previous)
    throw error
  }
}

export function requestFor(focus:Date,clock:Date,rules:Rule[],profile:Profile,week:WeekPlan,stable:boolean,next:WeekPlan=emptyPlan(),priorDays:string[]=[],priorParts:Record<string,string>={}) {
  rules=resolveFixedRules(rules,profile.custom_exercises,profile.travel_minutes)
  const weeks=planDates(focus)
  const plans=[week,next]
  const origin=dateKey(weeks[0])+'T00:00'
  if(clock>=weeks[1]) throw Error('这周已经结束，请切换到本周或未来一周。')
  const now=minute(clock)<origin?origin:minute(clock)
  const rows=weeks.flatMap(date=>{
    const dates=days(date).map(dateKey)
    return weekRules(rules,date).map(r=>({r, start:dates[r.day]+'T'+r.start,end:dates[r.day]+'T'+r.end}))
  })
  const windows=rows.filter(({r})=>r.tone==='window').map(({r,start,end})=>({start,end,penalty:r.penalty??0}))
  const events=rows.filter(({r})=>r.tone==='sand').map(({r,start,end})=>({start,end,name:r.title}))
  // The solver expands weekly fixed rules, so send each rule exactly once.
  const fixed=rules.filter(r=>r.tone==='training').map(r=>({weekday:r.day+1,start:r.start,end:r.end,exercises:r.exercises}))
  const previous=stable?week.result:undefined
  const selected=previous?.selection.selected??profile.selected
  if(!selected.length&&!fixed.length) throw Error('请先选择训练动作或添加固定训练。')
  for(const [i,date] of weeks.entries()) {
    const leaving=cards(date,rules,plans[i]).find(({workout:w})=>
      w.occupied_start && w.occupied_start<now && w.start>=now)
    if(leaving) throw Error('已进入去程时间，请在训练结束后再规划。')
  }
  const history=weeks.flatMap((date,i)=>cards(date,rules,plans[i]).filter(c=>c.workout.start<now).map(c=>{
    const s=c.workout
    const name=s.start.slice(5,10)+' '+s.start.slice(11)+' 的'+s.label
    if((s.training_end??s.end)>now) throw Error(name+'正在进行，结束后再调整。')
    const status=plans[i].marks[key(s)]
    if(!status) throw Error('请先点击'+name+'，标记已完成或漏练。')
    return {combo:s.combo,start:s.start,status}
  }))
  if(!windows.length&&!history.length) throw Error('请在第 2 步添加这两周的可用时间。')
  const active=new Set(selectedParts(selected,profile.custom_exercises))
  const {rooms:_,selected:_names,goals,custom_exercises,...rest}=profile
  const settings={...rest,goals:Object.fromEntries(Object.entries(goals).filter(([n])=>active.has(n)))}
  const input={start:origin,weeks:weeks.length,now,windows,events,fixed,selected,settings,history,custom_exercises,
    ...(Object.keys(priorParts).length ? {prior_part_dates:priorParts} : {}),
    ...(priorDays.length ? {prior_training_days:priorDays} : {})}
  if(!previous) return {path:'plan',body:input}
  if(next.result && !sameSelection(selected,next.result.selection.selected))
    throw Error('两周原计划使用了不同的动作库。请核对后重新制定两周计划。')
  const sessions=plans.flatMap(p=>p.result?.sessions??[])
  const locks=new Set(plans.flatMap(p=>p.locked))
  const locked=sessions.filter(s=>s.start>=now && locks.has(key(s)))
  return {path:'replan',body:{input:{...input,locked},previous:{sessions,selection:previous.selection}}}
}

function sameSelection(a:string[],b:string[]) {
  return a.length===b.length && a.every(name=>b.includes(name))
}

export function splitResult(start:Date,rules:Rule[],old:Pair,result:ResponsePlan,stable:boolean):Pair {
  const [first,second]=planDates(start)
  function extract(date:Date,previous:WeekPlan) {
    const lo=dateKey(date),hi=dateKey(addWeeks(date,1))
    const belongs=(s:Session)=>s.start>=lo && s.start<hi
    const slice={selection:result.selection,plan:result.plan.filter(belongs),sessions:result.sessions.filter(belongs)}
    return {...applyResult(date,rules,previous,slice,stable),anchor:dateKey(first)}
  }
  return [extract(first,old[0]),extract(second,old[1])]
}

export async function fetchPlan(request:ReturnType<typeof requestFor>):Promise<ResponsePlan> {
  const base=import.meta.env.VITE_API_URL??'http://127.0.0.1:8000'
  let response:Response
  try {
    response=await fetch(base+'/api/'+request.path,{method:'POST',
      headers:{'Content-Type':'application/json'},body:JSON.stringify(request.body),
      signal:AbortSignal.timeout(45000)})
  } catch {throw Error('排程服务未响应，请检查 FastAPI 服务后重试。')}
  const data=await response.json()
  if(!response.ok) throw Error([data.message,...(data.fields??[])].join('  ')||'生成计划失败。')
  return data
}

export function applyResult(focus:Date,rules:Rule[],old:WeekPlan,result:NonNullable<WeekPlan["result"]>,stable:boolean):WeekPlan {
  const past=cards(focus,rules,old).map(c=>c.workout).filter(w=>old.marks[key(w)])
  const locked=stable?old.locked.filter(k=>result.sessions.some(s=>key(s)===k)):[]
  return {past,marks:old.marks,locked,result}
}
