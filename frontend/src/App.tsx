import { Detail } from './Detail'
import { usePlanner } from './usePlanner'
import { key, readWeek, resolveFixedRules, weekPreview, type Card } from './planner'
import { Advanced, Library, Limits, Steps } from './Preferences'
import { loadProfile, profileKey, type Profile } from './profile'
import { modes } from './calendar'
import './profile.css'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { addDays, addMonths, addWeeks, format, isSameDay, isSameMonth, startOfMonth } from 'date-fns'
import { CalendarDays, ChevronDown, ChevronLeft, ChevronRight, RotateCw, Trash2, Dumbbell,
  Maximize, Menu, Minimize, PanelLeftClose, PanelLeftOpen, Plus, Settings2, X } from 'lucide-react'
import { dateKey, days, monday, weekdays, type Entry } from './calendar'
import { Timetable } from './Timetable'
import { initialRules, storageKey, weekRules, type Rule } from './calendar'
import { Editor, newRule, type Edit } from './Editor'
import { scenery } from './Landscape'

type Panel = 'settings' | Card

function Dialog({title, close, children}: {title:string, close:()=>void, children:ReactNode}) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    const el=dialog.current!
    el.showModal()
    return ()=>el.close()
  },[])
  return <dialog ref={dialog} aria-label={title} onCancel={close}
    onClick={e=>{if (e.target===dialog.current) close()}}>
    <div className="dialog-body">
      <div className="flex items-center justify-between gap-3">
        <h2>{title}</h2>
        <button className="icon-btn" aria-label="关闭" onClick={close}><X size={20}/></button>
      </div>
      {children}
    </div>
  </dialog>
}

function MonthPicker({focus,today,jump,close}: {
  focus:Date, today:Date, jump:(d:Date)=>void, close:()=>void
}) {
  const [month,setMonth] = useState(startOfMonth(focus))
  const first=monday(month)
  const range=days(focus)
  return <Dialog title={format(month,'yyyy 年 M 月')} close={close}>
    <div className="flex items-center justify-between mb-2">
      <button className="icon-btn" onClick={()=>setMonth(addMonths(month,-1))} aria-label="上个月"><ChevronLeft size={19}/></button>
      <button className="today-btn" onClick={()=>jump(today)}>回到今天</button>
      <button className="icon-btn" onClick={()=>setMonth(addMonths(month,1))} aria-label="下个月"><ChevronRight size={19}/></button>
    </div>
    <div className="picker grid grid-cols-7 text-center">
      {weekdays.map(name=><span key={name}>{name}</span>)}
      {Array.from({length:42},(_,i)=>{
        const day=addDays(first,i)
        return <button key={i} onClick={()=>jump(day)} aria-label={dateKey(day)}
          className={[!isSameMonth(day,month)?'muted':'', range.some(d=>isSameDay(day,d))?'in-week':'',
            isSameDay(day,today)?'is-today':''].join(' ')}>{day.getDate()}</button>
      })}
    </div>
  </Dialog>
}

export function App() {
  const [today,setToday]=useState(()=>new Date())
  const [{focus,direction},setView]=useState({focus:today,direction:0})
  const [collapsed,setCollapsed]=useState(false)
  const [mobileNav,setMobileNav]=useState(false)
  const [zen,setZen]=useState(false)
  const [picker,setPicker]=useState(false)
  const [panel,setPanel]=useState<Panel|null>(null)
  const [page,setPage]=useState(false)
  const [personal,setPersonal]=useState(0)
  const [profile,setProfile]=useState(loadProfile)
  const [status,setStatus]=useState('')
  const rooms=profile.rooms
  const editing=Boolean(personal)
  function update(next:Profile) {
    setProfile(next)
    try { localStorage.setItem(profileKey,JSON.stringify(next));setStatus('') }
    catch { setStatus('当前浏览器无法保存，刷新后修改会丢失。') }
  }
  function go(index:number) {
    setPage(false)
    setPersonal(index>=3?index:0)
    setEdit(index<3?{mode:modes[index]}:null)
  }
  const prefs={profile,update}
  const [edit,setEdit]=useState<Edit|null>(null)
  const [saved,setSaved]=useState<Rule[]|null>(()=>{
    try { return JSON.parse(localStorage.getItem(storageKey) ?? 'null') }
    catch {return null}
  })
  const [samples]=useState(()=>initialRules(today))
  const rules=resolveFixedRules(saved??samples,profile.custom_exercises,profile.travel_minutes)
  function finish() {setPanel(null);setPersonal(0);setEdit(null)}
  const planner=usePlanner(focus,rules,profile,finish)
  const {week:plan,run,busy,ask,message}=planner
  const entries:Entry[]=weekRules(rules,focus).filter(e=>
    (e.tone!=='window'||edit?.mode==='window') && (e.tone!=='training'||!!edit))
  if(!edit) for(const c of planner.entries) entries.push({...c,changed:planner.changes.includes(key(c.workout))})
  useEffect(()=>{
    if(!message) return
    const timer=window.setTimeout(()=>planner.setMessage(''),6500)
    return ()=>window.clearTimeout(timer)
  },[message])
  function save(data:Rule[]) {
    try { localStorage.setItem(storageKey,JSON.stringify(data));setSaved(data);planner.onCalendarChange(data);return true }
    catch {return false}
  }
  function inspect(item:Entry) {
    setPersonal(0)
    if ('id' in item) setEdit({mode:item.tone,draft:item as Rule})
    else if ("workout" in item) open(item as Card)
  }
  function select(day:number,start:string,end:string) {
    setPersonal(0)
    const mode=edit?.mode??'sand'
    setEdit({mode,draft:newRule(mode,focus,day,start,end)})
  }
  const moveWeek=useCallback((by:number)=>setView(v=>({focus:addWeeks(v.focus,by),direction:by})),[])
  function jump(d:Date) {
    planner.setAsk('');planner.setMessage('')
    setPicker(false)
    setView({focus:d,direction:Math.sign(d.getTime()-focus.getTime())})
  }
  function open(item: Panel) {
    setMobileNav(false)
    setPanel(item)
  }
  useEffect(()=>{
    const id=window.setInterval(()=>{
      const now=new Date()
      setToday(t=>isSameDay(t,now)?t:now)
    },30000)
    return ()=>window.clearInterval(id)
  },[])
  useEffect(()=>{
    function key(e: KeyboardEvent) {
      if (panel || picker || busy || ask) return
      if (personal && e.key==='Escape') {setPersonal(0);return}
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLSelectElement || page) return
      if (edit && e.key==='Escape' && !panel && !picker) {setEdit(null);return}
      if (edit?.draft || panel || picker || e.ctrlKey || e.metaKey || e.altKey) return
      if (e.key==='Escape') {setMobileNav(false); setZen(false)}
      if (e.key==='ArrowLeft') moveWeek(-1)
      if (e.key==='ArrowRight') moveWeek(1)
    }
    window.addEventListener('keydown',key)
    return ()=>window.removeEventListener('keydown',key)
  },[edit,panel,picker,moveWeek,page,personal,busy,ask])

  const week=days(focus)
  const nextWeek=addWeeks(week[0],1)
  const currentWeek=dateKey(week[0])===dateKey(monday(today))
  const showNext=!edit && !personal && (planner.following.result || (currentWeek && plan.result))
  const preview=planner.nextPreview
  const nextHasWindow=weekRules(rules,nextWeek).some(r=>r.tone==='window')
  // Explain a blank page after switching weeks by wheel, keyboard or toolbar.
  const viewedWeek=dateKey(week[0])
  useEffect(()=>{
    planner.setMessage('')
    if(viewedWeek!==dateKey(addWeeks(monday(today),1)) || !readWeek(today).result) return
    const visible=weekPreview(focus,rules,plan)
    if(!visible.ready) planner.setMessage('本周'+visible.detail)
  },[viewedWeek])
  const month=isSameMonth(week[0],week[6])?week[0]:focus
  return <div className={['app',edit || editing?'editing':'',collapsed || edit || editing?'collapsed':'',mobileNav?'nav-open':'',zen&&!page?'zen':'',rooms?'':'hide-rooms'].join(' ')}>
    {mobileNav && <button aria-label="收起菜单" className="scrim" onClick={()=>setMobileNav(false)} />}
    <aside>
      <div className="brand flex items-center">
        <img src="/mark.svg" width="36" height="36" alt=""/>
        <span>练序</span>
        <button className="icon-btn collapse-btn" title={collapsed?'展开导航':'收起导航'}
          onClick={()=>setCollapsed(x=>!x)}>
          {collapsed?<PanelLeftOpen size={18}/>:<PanelLeftClose size={18}/>}
        </button>
        <button className="icon-btn mobile" aria-label="关闭菜单" onClick={()=>setMobileNav(false)}><X size={20}/></button>
      </div>
      <nav>
        <button className={page?'':'active'} title="我的日程" aria-current={page?undefined:'page'}
          onClick={()=>{setEdit(null);setPage(false);setPersonal(0);jump(today);setMobileNav(false)}}><CalendarDays/><span>我的日程</span></button>
        <button title="我的训练动作" className={page?'active':''} aria-current={page?'page':undefined}
          onClick={()=>{setEdit(null);setMobileNav(false);setPage(true);setPersonal(0)}}><Dumbbell/><span>我的训练动作</span></button>
      </nav>
      <div className="art">{scenery}</div>
      <div className="foot"><button title="设置" onClick={()=>open('settings')}><Settings2/><span>设置</span></button></div>
    </aside>
    {page ? <main className="library-page">
      <div className="toolbar flex items-center">
        <button className="mobile icon-btn" aria-label="菜单" onClick={()=>setMobileNav(true)}><Menu size={21}/></button>
        <h1>我的训练动作</h1>
        <button className="create ml-auto" onClick={()=>go(0)}><Plus size={18}/>制定计划</button>
      </div>
      <Library {...prefs} rules={rules}/>
    </main> : <main>
      <div className="toolbar flex items-center">
        <button className="mobile icon-btn" aria-label="菜单" onClick={()=>setMobileNav(true)}><Menu size={21}/></button>
        <button disabled={!!edit?.draft||busy||!!ask} className="month" onClick={()=>setPicker(true)} title="选择日期">
          <h1>{format(month,'yyyy年M月')}</h1><ChevronDown size={17}/>
        </button>
        <div className="controls flex items-center">
          <button disabled={!!edit?.draft||busy||!!ask} aria-label="上一周" onClick={()=>moveWeek(-1)}><ChevronLeft size={17}/></button>
          <button disabled={!!edit?.draft||busy||!!ask} className="today-btn" onClick={()=>jump(new Date())}>今天</button>
          <button disabled={!!edit?.draft||busy||!!ask} aria-label="下一周"
            title={showNext?'下一周 · '+preview.detail:'下一周'} onClick={()=>moveWeek(1)}>
            {showNext && <span className="next-plan">{preview.ready?'下周计划':'下周未排'}</span>}
            <ChevronRight size={17}/>
          </button>
        </div>
        <span aria-live="polite" className="sr-only">{dateKey(week[0])} 至 {dateKey(week[6])}</span>
        <button className="icon-btn expand" title={zen?'退出专注模式':'专注模式'} onClick={()=>setZen(!zen)}>
          {zen?<Minimize size={19}/>:<Maximize size={19}/>}
        </button>
        {!edit && !personal && <button type="button" className="clear-plans" aria-label="清除计划" title="清除所有周的训练计划"
          disabled={busy} onClick={planner.clearPlans}><Trash2 size={16}/><span>清除计划</span></button>}
        {!edit && !personal && plan.result && <button className="replan" aria-label="重新规划" title="重新规划" disabled={busy}
          onClick={()=>run(true)}><RotateCw size={16}/><span>重新规划</span></button>}
        {!edit && !personal && <button className="create" aria-label="制定计划" onClick={()=>setEdit({mode:'sand'})}><Plus size={18}/><span>制定计划</span></button>}
      </div>
      <Timetable focus={focus} today={today} direction={direction} moveWeek={edit?.draft||busy||ask?()=>{}:moveWeek} inspect={inspect} entries={entries} select={select}/>
    </main>}
    {personal>0 && <section className="editor personal" aria-label="训练偏好">
      <header><h2>制定计划</h2><button className="icon-btn" aria-label="关闭编辑" onClick={()=>setPersonal(0)}><X size={19}/></button></header>
      <Steps step={personal} go={go}/>
      {personal===3 ? <>
        <div className="edit-scroll">
          <h3>我的训练动作</h3>
          <Library {...prefs} rules={rules} compact/>
        </div>
        <footer><button onClick={()=>go(2)}>上一步</button><button className="primary" onClick={()=>go(4)}>下一步<ChevronRight size={16}/></button></footer>
      </> : <form onSubmit={e=>{
          e.preventDefault()
          void run(false)
        }}>
        <div className="edit-scroll">
          <Limits {...prefs} advanced={()=>open('settings')}/>
          <p className="hint">一次安排两周 · {format(week[0],'M月d日')} 至 {format(addWeeks(week[6],1),'M月d日')}。已过去的时间会跳过。</p>
          {!nextHasWindow && <p className="hint caution">下一周还没有可用时间。可在第 2 步勾选每周重复，或切到下一周单独添加。</p>}
        </div>
        <footer><button type="button" onClick={()=>go(3)}>上一步</button><button type="submit" className="primary" disabled={busy}>生成两周计划</button></footer>
      </form>}
    </section>}
    {status && <div role="alert" className="storage-notice">{status}</div>}
    {edit && <Editor travel={profile.travel_minutes} custom={profile.custom_exercises} toPersonal={go} key={edit.draft?.id??edit.mode} edit={edit} change={setEdit} rules={rules} focus={focus} save={save}/>}
    {picker && <MonthPicker focus={focus} today={today} jump={jump} close={()=>setPicker(false)}/>}
    {panel==='settings' ? <Advanced {...prefs} close={()=>setPanel(null)}/> :
      panel && <Detail card={panel} week={plan} profile={profile} save={planner.save} close={()=>setPanel(null)}
        add={name=>update({...profile,selected:[...new Set([...profile.selected,name])]})}
        replan={()=>{finish();void run(true)}}
        editFixed={()=>{
          const draft=rules.find(r=>r.tone==='training'&&r.day===panel.day&&r.start===panel.start)
          setPanel(null)
          setEdit({mode:'training',draft})
        }}/>}
    {busy && <div className="busy-cover"/>}
    {(ask||message||busy) && <div className="notice" role="status">
      <span>{busy?'正在安排训练…':ask||message}</span>
      {ask && !busy && <button className="proceed" onClick={()=>run(true)}>重新规划</button>}
      {ask && !busy && <button onClick={()=>planner.setAsk('')}>暂不调整</button>}
      {!ask && !busy && <button aria-label="关闭提示" onClick={()=>{planner.setAsk('');planner.setMessage('')}}><X size={16}/></button>}
    </div>}
  </div>
}
