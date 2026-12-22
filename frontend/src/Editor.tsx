import { Steps } from './Preferences'
import { useState } from 'react'
import { ArrowRight, ChevronLeft, ChevronRight, Clock3, Plus, Trash2, X } from 'lucide-react'
import { allItems, parts, type CustomExercise } from './profile'
import { travelBounds, checkRule, dateKey, days, fitsWindow, labels, modes, weekdays, weekRules, type Mode, type Rule } from './calendar'
import './editor.css'

export type Edit = {mode:Mode, draft?:Rule}

export function newRule(mode:Mode,focus:Date,day:number,start:string,end:string):Rule {
  return { id:crypto.randomUUID(), tone:mode, day, start,end,title:'',location:'',
    ...(mode==='sand'?{on:dateKey(days(focus)[day])}:mode==='window'?{penalty:0}:{exercises:[]}) }
}

type Props = {
  toPersonal:(index:number)=>void
  edit:Edit
  change:(edit:Edit|null)=>void
  focus:Date
  rules:Rule[]
  custom:CustomExercise[]
  travel:number
  save:(rules:Rule[])=>boolean
}

export function Editor({edit,change,focus,rules,save,toPersonal,custom,travel}:Props) {
  const items=allItems(custom)
  const {mode,draft}=edit
  const [error,setError]=useState('')
  const [part,setPart]=useState('胸')
  const [confirm,setConfirm]=useState(false)
  const dates=days(focus)
  const step=modes.indexOf(mode)
  const week=weekRules(rules,focus)
  const list=week.filter(item=>item.tone===mode)
  const existing=rules.some(item=>item.id===draft?.id)
  function patch(data:Partial<Rule>) {
    if(draft) change({mode,draft:{...draft,...data}})
    setError('')
    setConfirm(false)
  }
  function setMode(m:Mode) {
    setError('')
    setConfirm(false)
    change({mode:m})
  }
  function commit(remove=false) {
    if(!draft) return
    const item={...draft,id:/^(example|special)-/.test(draft.id)?crypto.randomUUID():draft.id,title:draft.title.trim(),location:draft.location.trim()}
    if(mode==='window') item.title=item.penalty?'备选时段':'偏好时段'
    if(mode==='training') {
      Object.assign(item,travelBounds(item,travel))
      item.exerciseParts=(item.exercises??[]).map(name=>items.find(a=>a.name===name)?.primary_body_part??'未知部位')
      if(!remove && item.exerciseParts.includes('未知部位')) {setError('动作库缺少所选动作，请重新选择。');return}
      item.title=[...new Set(item.exerciseParts)].join(' + ')
    }
    const reason=remove?'':checkRule(item,rules.filter(r=>r.id!==draft.id),travel)
    if(reason) {setError(reason);return}
    const next=rules.filter(o=>o.id!==draft.id)
    if(!remove) next.push(item)
    if(save(next)) setMode(mode)
    else setError('浏览器无法保存，请检查本地存储权限。')
  }

  return <section className="editor" aria-label="编辑计划">
    <header><h2>制定计划</h2><button className="icon-btn" onClick={()=>change(null)} aria-label="关闭编辑"><X size={19}/></button></header>
    <Steps step={step} go={n=>n<3?setMode(modes[n]):toPersonal(n)}/>
    {!draft ? <>
      <div className="edit-scroll">
        <h3>设置{labels[mode]}</h3>
        <p className="hint">{mode==='sand'?'点击或纵向拖选空白格，添加课程、会议等日程。':mode==='window'?
          '默认每周重复，两周都会使用。取消重复可只设置当天。':'每周重复，可跳过。请在可用时间内安排固定训练。'}</p>
        <button className="add-rule" onClick={()=>change({mode,draft:newRule(mode,focus,(focus.getDay()+6)%7,'18:00','19:00')})}>
          <Plus size={16}/>添加{labels[mode]}</button>
        {mode==='sand' && rules.some(r=>/^(example|special)-/.test(r.id)) &&
          <button className="back" onClick={()=>{
            if(window.confirm('清除所有周的示例日程？自己添加的日程会保留。') &&
              !save(rules.filter(r=>!/^(example|special)-/.test(r.id)))) setError('无法保存')
          }}>清除示例日程</button>}
        {list.map(item=><button key={item.id} className="rule-row"
          onClick={()=>change({mode,draft:item})}>
          <div><strong>{item.title}</strong><small>{item.on?item.on.slice(5):'每'+weekdays[item.day]}　{item.start}–{item.end}</small>
            {mode==='training' && !fitsWindow(item,week,travel) && <em>本周可用时间未覆盖训练和往返路程</em>}
          </div><ChevronRight size={16}/>
        </button>)}
      </div>
      {error && <p role="alert">{error}</p>}
      <footer>
        {step>0 && <button onClick={()=>setMode(modes[step-1])}>上一步</button>}
        <button className="primary" onClick={()=>step===2?toPersonal(3):setMode(modes[step+1])}>
          下一步<ArrowRight size={16}/></button>
      </footer>
    </> : <form onSubmit={e=>{e.preventDefault();commit()}}>
      <div className="edit-scroll">
        <button type="button" className="back" onClick={()=>setMode(mode)}><ChevronLeft size={16}/>返回列表</button>
        <h3>{existing?'编辑':'添加'}{labels[mode]}</h3>
        {mode==='sand' && <>
          <label>日程名称<input required maxLength={60} placeholder="例如 小组讨论" value={draft.title}
            onChange={e=>patch({title:e.target.value})}/></label>
          <label>地点<input placeholder="选填" maxLength={60} value={draft.location} onChange={e=>patch({location:e.target.value})}/></label>
        </>}
        <label>日期<select value={draft.day} onChange={e=>{
          const day=Number(e.target.value)
          patch({day,on:draft.on?dateKey(dates[day]):undefined})
        }}>{dates.map((d,i)=><option key={i} value={i}>{weekdays[i]}　{d.getMonth()+1}月{d.getDate()}日</option>)}</select></label>
        <div className="time-pair">
          <label>开始时间<input required type="time" value={draft.start} onChange={e=>patch({start:e.target.value})}/></label>
          <label>结束时间<input required type="time" value={draft.end} onChange={e=>patch({end:e.target.value})}/></label>
        </div>
        {mode!=='training'?<label className="repeat"><input type="checkbox" checked={!draft.on}
          onChange={e=>patch({on:e.target.checked?undefined:dateKey(dates[draft.day])})}/>每{weekdays[draft.day]}重复</label>:
          <p className="repeat"><Clock3 size={15}/>每{weekdays[draft.day]}重复</p>}
        {mode==='window' && <div className="choices">{['偏好时段','备选时段'].map((name,i)=>
          <button type="button" key={i} aria-pressed={draft.penalty===i} onClick={()=>patch({penalty:i===1?1:0})}>{name}</button>)}</div>}
        {mode==='training' && <>
          <p className="hint">填写正式训练时间，往返另留 {travel} 分钟。</p>
          {!fitsWindow(draft,week,travel) && <p className="hint caution">可用时间需覆盖训练和往返路程。</p>}
          <label>训练部位<select value={part} onChange={e=>setPart(e.target.value)}>
            {parts.map(p=><option key={p}>{p}</option>)}</select></label>
          <div className="choices">{items.filter(x=>x.primary_body_part===part).map(({name})=>{
            const selected=draft.exercises ?? []
            const chosen=selected.includes(name)
            return <button key={name} type="button" aria-pressed={chosen}
              onClick={()=>patch({exercises:chosen?selected.filter(n=>n!==name):[...selected,name]})}>{name}</button>
          })}</div>
          <p className="hint">{draft.exercises?.length?'已选　'+draft.exercises.join('、'):'可切换部位选择多个动作'}</p>
        </>}
      </div>
      {error && <p role="alert">{error}</p>}
      <footer>
        {existing && <button type="button" className="delete" onClick={()=>confirm?commit(true):setConfirm(true)}>
          <Trash2 size={15}/>{confirm?(draft.on?'确认删除':'删除每周安排'):'删除'}</button>}
        <button type="submit" className="primary">保存{labels[mode]}</button>
      </footer>
    </form>}
  </section>
}
