import { useEffect, useRef, useState } from 'react'
import { Check, CirclePlus, Plus, Search, Settings2, X } from 'lucide-react'
import { fresh, groups, matches, pairKey, parts, permitted, reference, selectedParts, type Profile } from './profile'
import './profile.css'

export type Preferences = {profile:Profile, update:(p:Profile)=>void}
export type PersonalStep='library'|'limits'
export const stepLabels=['日程','可用时间','固定训练','选择动作','训练设置']
export function Steps({step,go}:{step:number,go:(n:number)=>void}) {
  return <div className="progress-steps">{stepLabels.map((s,i)=>
    <button type="button" key={s} aria-label={s} title={s} aria-current={i===step?'step':undefined} onClick={()=>go(i)}>
      <b>{i<step?<Check size={14}/>:i+1}</b>{i===step && s}
    </button>)}</div>
}

export function Library({profile:p,update,compact=false}:Preferences & {compact?:boolean}) {
  const [q,setQ]=useState('')
  const [filter,setFilter]=useState('全部')
  const [mine,setMine]=useState(false)
  const names=p.selected
  const found=matches(q).filter(i=>(filter==='全部'||i.primary_body_part===filter)&&(!mine||names.includes(i.name)))
  return <div className={'library '+(compact?'mini':'')}>
    <div className="library-top">
      <div className="search-box"><Search size={17}/><input type="search" placeholder="搜索动作、英文名或别名" aria-label="搜索动作"
        value={q} onChange={e=>setQ(e.target.value)}/></div>
      <button className="only" aria-pressed={mine} onClick={()=>setMine(!mine)}>已选 {names.length}</button>
    </div>
    <div className="part-tabs">{['全部',...parts].map(t=><button key={t} onClick={()=>setFilter(t)} aria-pressed={filter===t}>{t}</button>)}</div>
    {!found.length && <p className="empty">{mine?'当前筛选中没有已选动作':'没有匹配的动作'}
      <button onClick={()=>{setFilter('全部');setMine(false);setQ('')}}>查看全部</button></p>}
    {parts.map(part=>{
      const list=found.filter(i=>i.primary_body_part===part)
      return list.length>0 && <section key={part} className="part-group">
        <h3>{part}</h3>
        <div className="exercise-grid">{list.map(({name,english})=>{
          const yes=names.includes(name)
          return <button key={name} aria-label={name} aria-pressed={yes}
            onClick={()=>update({...p,selected:yes?names.filter(n=>n!==name):[...names,name]})}>
            <span>{name}{!compact && <small>{english}</small>}</span>
            {yes?<Check size={16}/>:compact?<Plus size={15}/>:<CirclePlus size={18}/>}
          </button>
        })}</div>
      </section>
    })}
  </div>
}

function NumberField({label,value,min=1,max=100000,step=1,change,optional=false,unit=''}:{
  label:string,value?:number,min?:number,max?:number,step?:number,change:(v:number)=>void,optional?:boolean,unit?:string
}) {
  return <label className="value-row"><span>{label}</span>
    <input type="number" aria-label={label} min={min} max={max} step={step} required={!optional}
      defaultValue={value} placeholder={optional?'自动':''}
      onChange={e=>{
        const n=e.target.valueAsNumber
        if(optional && !e.target.value && !e.target.validity.badInput) change(NaN)
        else if(e.target.validity.valid && Number.isInteger(n)) change(n)
      }}/>{unit && <small>{unit}</small>}
  </label>
}

export function Limits({profile:p,update,advanced}:Preferences & {advanced:()=>void}) {
  const ref=reference(p)
  const [custom,setCustom]=useState(false)
  const presets=[30,45,60,75,90]
  return <div className="limits">
    <h3>每周训练天数</h3>
    <div className="preset">{[1,2,3,4,5,6,7].map(n=><button type="button" key={n} aria-pressed={n===p.weekly_days}
      onClick={()=>update({...p,weekly_days:n})}>{n}</button>)}</div>
    <p className="hint">每周最多 {p.weekly_days} 天，时间允许时尽量排满。</p>
    <h3>每次最长训练时间</h3>
    <div className="preset">{presets.map(n=><button type="button" key={n} aria-pressed={!custom && n===p.max_session_minutes}
      onClick={()=>{setCustom(false);update({...p,max_session_minutes:n})}}>{n}</button>)}
      <button type="button" aria-pressed={custom||!presets.includes(p.max_session_minutes)} onClick={()=>setCustom(true)}>自定义</button></div>
    {custom||!presets.includes(p.max_session_minutes)?
      <NumberField label="单次上限" unit="分钟" value={p.max_session_minutes} change={v=>update({...p,max_session_minutes:v})}/>:
      <p className="hint">每次不超过 {p.max_session_minutes} 分钟，含准备时间。</p>}
    {ref.missing.length>0 && <p className="hint caution">{ref.missing.join('、')}的预计时长超过单次上限。</p>}
    <button type="button" className="detail w-full" onClick={advanced}><Settings2 size={17}/>高级设置</button>
  </div>
}

function Frequency({profile:p,update}:Preferences) {
  const active=selectedParts(p.selected)
  const ref=reference(p)
  return <>
    <p className="hint">{active.length?'留空使用自动频次。上限设为 0 可暂停该部位。':'请先在动作库选择训练动作。'}</p>
    {active.map(part=>{
      const g=p.goals[part]??{}
      function set(key:'target'|'max',n:number) {
        update({...p,goals:{...p.goals,[part]:{...g,[key]:Number.isNaN(n)?undefined:n}}})
      }
      return <div key={part} className="goal-line"><strong>{part}<small>参考 {ref.label(part)}</small></strong>
        <NumberField label="目标" optional min={0} value={g.target} change={n=>set('target',n)}/>
        <NumberField label="上限" optional min={0} value={g.max} change={n=>set('max',n)}/>
      </div>
    })}
  </>
}

function Pairing({profile:p,update}:Preferences) {
  const [from,setFrom]=useState('胸')
  return <>
    <p className="hint">选中允许同练的部位，双向生效。固定训练可单独例外。</p>
    <select aria-label="搭配部位" value={from} onChange={e=>setFrom(e.target.value)}>
      {parts.map(n=><option key={n}>{n}</option>)}
    </select>
    <div className="part-tabs">{parts.filter(n=>n!==from).map(n=>{
      const on=permitted(p,from,n)
      return <button key={n} type="button" aria-pressed={on}
        onClick={()=>update({...p,pairs:{...p.pairs,[pairKey(from,n)]:!on}})}>{n}</button>
    })}</div>
  </>
}

export function Advanced({profile,update,close}:Preferences & {close:()=>void}) {
  const dialog=useRef<HTMLDialogElement>(null)
  const [p,set]=useState(profile)
  const [revision,reset]=useState(0)
  const [message,setMessage]=useState('')
  useEffect(()=>{const el=dialog.current!;el.showModal();return ()=>el.close()},[])
  const setN=(key:'daily_sessions'|'max_parts'|'warmup_minutes')=>(n:number)=>set({...p,[key]:n})
  const setPart=(key:'part_minutes'|'recovery_hours_by_group',name:string)=>(n:number)=>set({...p,[key]:{...p[key],[name]:n}})
  return <dialog className="advanced" ref={dialog} aria-label="高级设置" onCancel={close} onClick={e=>{if(e.target===dialog.current)close()}}>
    <form onSubmit={e=>{
      e.preventDefault()
      const bad=selectedParts(p.selected).find(n=>(p.goals[n]?.target??0)>(p.goals[n]?.max??p.weekly_days*p.daily_sessions))
      if(bad){setMessage(bad+'的目标次数超过上限，请调整部位训练频次。');return}
      update(p);close()
    }}>
      <header><h2>设置</h2><button type="button" className="icon-btn" aria-label="关闭设置" onClick={close}><X size={20}/></button></header>
      <div className="advanced-body" key={revision}>
        <label className="room-switch">显示日程地点<input type="checkbox" checked={p.rooms} onChange={e=>set({...p,rooms:e.target.checked})}/></label>
        <details open><summary>训练限制</summary>
          <NumberField label="每日最多训练" value={p.daily_sessions} unit="次" change={setN('daily_sessions')}/>
          <NumberField label="每次最多部位" value={p.max_parts} max={parts.length} unit="个" change={setN('max_parts')}/>
        </details>
        <details><summary>部位搭配</summary><Pairing profile={p} update={set}/></details>
        <details><summary>部位训练频次</summary><Frequency profile={p} update={set}/></details>
        <details><summary>预计训练时长</summary>
          <p className="hint">每场只加一次准备时间。单练腿预计 {p.part_minutes['腿']} 分钟基础训练 + {p.warmup_minutes} 分钟准备，共 {p.part_minutes['腿']+p.warmup_minutes} 分钟。</p>
          <NumberField label="每场准备" value={p.warmup_minutes} min={0} step={10} unit="分钟" change={setN('warmup_minutes')}/>
          {parts.map(n=><NumberField key={n} label={n} value={p.part_minutes[n]} min={10} step={10} unit="分钟" change={setPart('part_minutes',n)}/>)}
        </details>
        <details><summary>肌群恢复间隔</summary>
          <p className="hint">同一肌群从上次训练结束算起，满设定小时数即可再次训练。</p>
          {parts.map(n=><NumberField key={n} label={n} value={p.recovery_hours_by_group[groups[n]]} min={0} unit="小时" change={setPart('recovery_hours_by_group',groups[n])}/>)}
        </details>
      </div>
      {message && <p role="alert">{message}</p>}
      <footer><button type="button" onClick={()=>{
        set({...fresh(),selected:p.selected,weekly_days:p.weekly_days,max_session_minutes:p.max_session_minutes})
        reset(revision+1);setMessage('')
      }}>恢复默认</button><button className="create">保存设置</button></footer>
    </form>
  </dialog>
}
