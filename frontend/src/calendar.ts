import { addDays, differenceInCalendarWeeks, format, startOfWeek } from 'date-fns'

export const monday = (d: Date) => startOfWeek(d, { weekStartsOn: 1 })
export const dateKey = (d: Date) => format(d, 'yyyy-MM-dd')
export const days = (d: Date) => Array.from({ length: 7 }, (_, i) => addDays(monday(d), i))
export const weekdays = ['周一','周二','周三','周四','周五','周六','周日']

export const periods = [
  ['08:30','09:10'], ['09:15','09:55'], ['10:15','10:55'], ['11:00','11:40'], ['11:45','12:25'],
  ['13:30','14:10'], ['14:15','14:55'], ['15:00','15:40'], ['16:00','16:40'], ['16:45','17:25'],
  ['19:00','19:40'], ['19:40','20:20'], ['20:30','21:10'], ['21:10','21:45'],
] as const

// Class numbers stay unchanged when lunch and evening become selectable.
type Slot = {start:string, end:string, label:number|'中午'|'晚上'}
export const slots = periods.flatMap<Slot>(([start,end],i) => {
  const lesson = {start,end,label:i+1}
  if (i!==4 && i!==9) return [lesson]
  return [lesson, {start:end, end:periods[i+1][0], label:i===4?'中午':'晚上'}]
})
export const gridRow = (i:number) => slots.findIndex(slot=>slot.label===i+1)+1

function spanFor(start:string,end:string): [number,number] | null {
  const hits=slots.flatMap((slot,i)=>slot.start<end && slot.end>start ? [i+1] : [])
  return hits.length ? [hits[0],hits[hits.length-1]+1] : null
}

export function rowsFor(start: string, end: string) {
  const span=spanFor(start,end)
  return span && {gridRow:span.join(' / ')}
}

type Tone = 'sand' | 'training' | 'window'
export type Entry = {
  day: number
  start: string
  end: string
  title: string
  location: string
  tone: Tone
  exercises?: string[]
  locked?: boolean
  outcome?: "completed" | "missed"
  changed?: boolean
  depart?: string
  returnAt?: string
}

function course(day: number, from: number, to: number, title: string, location: string): Entry {
  return {day, start: periods[from-1][0], end: periods[to-1][1], title, location, tone:'sand'}
}

const regular = [
  course(0,1,2,'人工智能导论','汇文楼 H5-102'),
  course(0,7,8,'最优化方法','致理楼 L3-306'),
  course(1,3,4,'离散数学','致理楼 L3-306'),
  course(1,6,7,'形势与政策','致理楼 L3-104'),
  course(1,11,12,'Python 程序设计','致理楼 L2-412'),
  course(2,1,2,'专业英语','汇文楼 H2-205'),
  course(2,7,8,'羽毛球俱乐部','南馆'),
  course(3,3,5,'概率论与数理统计','致理楼 L1-601'),
  course(3,6,7,'数据结构','致理楼 L1-501'),
  course(4,1,2,'离散数学','致理楼 L3-306'),
  course(4,7,8,'最优化方法','致理楼 L3-306'),
  course(5,3,4,'小组讨论','图书馆 302'),
]

export const workouts: Entry[] = [
  {day:0, start:'16:00', end:'17:10', title:'胸 + 三头', tone:'training', location:'健身房',
    exercises:['平板卧推','上斜卧推','夹胸','三头下压']},
  {day:2, start:'10:15', end:'11:05', title:'臀腿', tone:'training', location:'健身房',
    exercises:['杠铃深蹲','坐姿腿屈伸','臀推']},
  {day:4, start:'19:00', end:'20:10', title:'背 + 二头', tone:'training', location:'健身房',
    exercises:['坐姿高位下拉','坐姿绳索划船','哑铃弯举']},
]

// The demo timetable recurs weekly. Adjacent weeks have different one-off events.
export function demoWeek(date: Date, today: Date): Entry[] {
  const offset = differenceInCalendarWeeks(date, today, {weekStartsOn:1})
  const extras = offset === 0 ? [course(3,12,13,'课程答辩准备','图书馆 205')]
    : offset === -1 ? [course(0,11,12,'社团例会','学生活动中心')]
    : offset === 1 ? [course(5,7,8,'课程答辩','汇文楼 H2-303')] : []
  return [...regular, ...workouts, ...extras]
}
export type Rule = Entry & {
  id: string
  on?: string // If absent, the same weekday repeats every week.
  penalty?: 0 | 1
  exerciseParts?: string[]
}
export const labels = {sand:'日程',window:'可用时间',training:'固定训练'} as const
export type Mode = keyof typeof labels
export const modes:Mode[] = ['sand','window','training']
export const storageKey = 'lianxu.schedule.v1'

export function initialRules(today:Date):Rule[] {
  const entries:Rule[]=regular.map((item,i)=>({...item,id:'example-'+i}))
  for(const n of [-1,0,1]) {
    const week=addDays(today,7*n)
    const item=demoWeek(week,today).at(-1)!
    entries.push({...item,id:'special-'+n,on:dateKey(days(week)[item.day])})
  }
  return entries
}

export function weekRules(rules:Rule[],focus:Date) {
  const keys=days(focus).map(dateKey)
  return rules.filter(r=>!r.on || keys[r.day]===r.on)
    .sort((a,b)=>a.day-b.day || a.start.localeCompare(b.start))
}

export function travelBounds(item:Entry,minutes:number) {
  if(item.tone!=='training' || !minutes || !item.start || !item.end)
    return {depart:undefined,returnAt:undefined}
  const shift=(time:string,offset:number)=>{
    const [h,m]=time.split(':').map(Number)
    const total=h*60+m+offset
    if(total<0 || total>1440) return ''
    return [Math.floor(total/60),total%60].map(v=>String(v).padStart(2,'0')).join(':')
  }
  return {depart:shift(item.start,-Math.floor(minutes/2)),returnAt:shift(item.end,Math.ceil(minutes/2))}
}

export function checkRule(r:Rule,rules:Rule[],travel=0) {
  if (!r.start || !r.end || r.start>=r.end) return '结束时间须晚于开始时间，且在同一天内。'
  if (r.tone==='sand' && !r.title.trim()) return '请填写日程名称。'
  if (r.tone==='training' && !r.exercises?.length) return '请至少选择一个训练动作。'
  const {depart,returnAt}=travelBounds(r,travel)
  if(depart==='' || returnAt==='') return '往返路程超出当天，请调整训练时间。'
  const conflict=rules.find(o=>o.id!==r.id && o.day===r.day &&
    (!r.on || !o.on || r.on===o.on) && (depart??r.start)<(o.returnAt??o.end) && (returnAt??r.end)>(o.depart??o.start) &&
    o.tone!=='window' && r.tone!=='window' &&
    (o.tone==='training' || r.tone==='training'))
  if (conflict) return (travel?'含往返路程的训练与':'与')+(conflict.on || '每'+weekdays[r.day])+' '+conflict.start+' 的「'+conflict.title+'」冲突。'
  return ''
}

export function fitsWindow(fixed:Rule,week:Rule[],travel=0) {
  const {depart,returnAt}=travelBounds(fixed,travel)
  if(depart==='' || returnAt==='') return false
  return week.some(w=>w.tone==='window' && w.day===fixed.day && w.start<=(depart??fixed.start) && w.end>=(returnAt??fixed.end))
}

export function rangeFor(item:Entry): [number,number] {
  const span=spanFor(item.depart||item.start,item.returnAt||item.end)
  if (span) return span
  // Short breaks and times outside the visible day use the nearest following row.
  const next=slots.findIndex(slot=>slot.start>=item.end)
  const row=next<0 ? slots.length : next+1
  return [row,row+1]
}

export function positions(items:Entry[]) {
  // Share the available column width if separate times map to the same lesson.
  const sorted=items.map(item=>({item,span:rangeFor(item),lane:0,count:1}))
    .sort((a,b)=>a.span[0]-b.span[0])
  let group:typeof sorted=[]
  let ends:number[]=[]
  for(const cur of sorted) {
    if(ends.every(n=>n<=cur.span[0])) {group=[];ends=[]}
    const free=ends.findIndex(n=>n<=cur.span[0])
    cur.lane=free<0?ends.length:free
    ends[cur.lane]=cur.span[1]
    group.push(cur)
    for(const entry of group) entry.count=ends.length
  }
  return sorted
}
