import { useEffect, useRef, useState } from 'react'
import { Check, Clock3, Lock, LockOpen, Plus, RotateCw, X } from 'lucide-react'
import { key, minute, type WeekPlan, type Card, type Outcome } from './planner'
import { weekdays } from './calendar'
import { allItems, type Profile } from './profile'
import './workout.css'

type Props={
  card:Card, week:WeekPlan, profile:Profile, close:()=>void,
  add:(name:string)=>void, save:(next:WeekPlan)=>void,
  replan:()=>void, editFixed:()=>void
}

export function Detail({card,week,profile,close,add,save,replan,editFixed}:Props) {
  const dlg=useRef<HTMLDialogElement>(null)
  const [confirm,setConfirm]=useState('')
  const [now,setNow]=useState(()=>minute(new Date()))
  useEffect(()=>{
    const d=dlg.current!
    d.showModal()
    const timer=setInterval(()=>setNow(minute(new Date())),10000)
    return ()=>{clearInterval(timer);d.close()}
  },[])
  const items=allItems(profile.custom_exercises)
  const w=card.workout, id=key(w)
  const locked=week.locked.includes(id)
  const mark=week.marks[id]
  const parts=[...new Set(w.exercises.map(e=>e.part))]
  const offered=week.result?.selection.offered??{}
  const opposite=parts.includes('臂（三头）')?'臂（二头）':parts.includes('臂（二头）')?'臂（三头）':''
  const shown=[...parts]
  if(opposite && !parts.includes(opposite) && offered[opposite] &&
    !items.some(i=>i.primary_body_part===opposite && week.result?.selection.selected.includes(i.name))) shown.push(opposite)

  function setMark(status:Outcome) {
    const marks={...week.marks,[id]:status}
    save({...week,marks,locked:week.locked.filter(k=>k!==id)})
  }
  return <dialog ref={dlg} className="advanced workout" aria-label="训练详情" onCancel={e=>{
    e.preventDefault();if(confirm)setConfirm('');else close()
  }} onClick={e=>{if(e.target===dlg.current) close()}}>
    <header><h2>训练详情</h2><button className="icon-btn" aria-label="关闭训练详情" onClick={close}><X size={20}/></button></header>
    <section className="work-banner">
      <h2>{card.title}</h2>
      <p><Clock3 size={15}/>{w.start.slice(5,10)} {weekdays[card.day]}　训练 {card.start}–{card.end}</p>
      {(card.depart && card.depart!==card.start || card.returnAt && card.returnAt!==card.end) &&
        <p>{card.depart} 出发　·　{card.returnAt} 返回</p>}
    </section>
    {shown.map(part=>{
      const extra=!parts.includes(part)
      const original=w.exercises.filter(e=>e.part===part).map(e=>e.name)
      const proposed=(offered[part]??[]).filter(n=>!original.includes(n))
      const accepted=proposed.filter(n=>profile.selected.includes(n))
      const options=proposed.filter(n=>!accepted.includes(n))
      if(extra && !options.length) return null
      return <section className="memo-group" key={part}>
        <h3>{extra?'也可以尝试 · ':''}{part}</h3>
        {original.map(n=><p key={n}>{n}</p>)}
        {!extra && accepted.map(n=><p key={n}>{n}<small>已入库</small></p>)}
        {options.map(n=><button className="suggest" key={n} onClick={()=>setConfirm(n)}>
          <Plus size={16}/>{n}<small>推荐</small></button>)}
      </section>
    })}
    {confirm && <div className="confirm-add" role="group" aria-label="确认入库">
      <strong>是否将「{confirm}」加入我的训练动作？</strong>
      <p>本次排程保持不变。</p>
      <div><button onClick={()=>setConfirm('')}>取消</button><button className="create" onClick={()=>{add(confirm);setConfirm('')}}>确认加入</button></div>
    </div>}
    <div className="training-actions">
      {w.fixed?<button onClick={editFixed}><Lock size={15}/>编辑固定训练</button>:
        (w.occupied_start??w.start)>=now && <button onClick={()=>save({...week,locked:locked?week.locked.filter(k=>k!==id):[...week.locked,id]})}>
          {locked?<LockOpen size={16}/>:<Lock size={16}/>}{locked?'解锁训练':'锁定训练'}</button>}
      {(w.training_end??w.end)<=now?<div className="mark-options">
        <button aria-pressed={mark==='completed'} onClick={()=>setMark('completed')}><Check size={17}/>已完成</button>
        <button aria-pressed={mark==='missed'} onClick={()=>setMark('missed')}><X size={16}/>漏练</button>
      </div>:w.start<now && <p>训练进行中，结束后可记录。</p>}
      {week.result && mark==='missed' && <button className="primary" onClick={replan}><RotateCw size={16}/>重新规划</button>}
    </div>
  </dialog>
}
