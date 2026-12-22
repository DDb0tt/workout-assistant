import { useEffect, useRef, useState } from 'react'
import { Check, CirclePlus, Pencil, Plus, Search, Settings2, X } from 'lucide-react'
import { fresh, linkedPairs, matches, exerciseError, type CustomExercise, pairKey, parts, permitted, reference, selectedParts, type Profile } from './profile'
import { inSavedPlan } from './planner'
import type { Rule } from './calendar'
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

type LibraryProps=Preferences & {compact?:boolean, rules:Rule[]}

function ExerciseForm({original,initialPart,profile:p,update,rules,done}:LibraryProps & {
  original?:CustomExercise, initialPart:string, done:(part?:string)=>void
}) {
  const [part,setPart]=useState(original?.part??initialPart)
  const [name,setName]=useState(original?.name??'')
  const [error,setError]=useState('')
  function save(remove=false) {
    const value=name.trim()
    if(original) {
      if(rules.some(r=>r.tone==='training' && r.exercises?.includes(original.name))) {
        setError('固定训练正在使用这个动作，请先在固定训练中移除它。')
        return
      }
      if(inSavedPlan(original.name)) {
        setError('当前或未来计划正在使用这个动作。请先取消勾选并重新制定计划。')
        return
      }
    }
    if(!remove) {
      const reason=exerciseError(p.custom_exercises,value,original?.name)
      if(reason || !part) {setError(reason||'请选择训练部位。');return}
    } else if(!original || !window.confirm('确定从总动作库删除「'+original.name+'」？')) return
    const custom=p.custom_exercises.filter(x=>x.name!==original?.name)
    if(!remove) custom.push({part,name:value})
    const selected=p.selected.flatMap(n=>n===original?.name?(remove?[]:[value]):[n])
    update({...p,selected,custom_exercises:custom})
    done(remove?undefined:part)
  }
  return <form className="exercise-form" onSubmit={e=>{e.preventDefault();save()}}>
    <label>训练部位<select required value={part} onChange={e=>{setPart(e.target.value);setError('')}}>
      <option value="" disabled>选择部位</option>
      {parts.map(n=><option key={n}>{n}</option>)}
    </select></label>
    <label>动作名称<input required disabled={!part} value={name} placeholder="输入动作名称"
      onChange={e=>{setName(e.target.value);setError('')}}/></label>
    {error && <p role="alert">{error}</p>}
    <div>
      {original && <button type="button" className="remove-custom" onClick={()=>save(true)}>删除动作</button>}
      <button type="button" onClick={()=>done()}>取消</button>
      <button className="save-custom" type="submit">{original?'保存修改':'加入总动作库'}</button>
    </div>
  </form>
}

export function Library(props:LibraryProps) {
  const {profile:p,update,compact=false}=props
  const [editing,setEditing]=useState<CustomExercise|'new'|null>(null)
  const [q,setQ]=useState('')
  const [filter,setFilter]=useState('全部')
  const [mine,setMine]=useState(false)
  const names=p.selected
  const found=matches(q,p.custom_exercises).filter(i=>(filter==='全部'||i.primary_body_part===filter)&&(!mine||names.includes(i.name)))
  return <div className={'library '+(compact?'mini':'')}>
    <div className="library-top">
      <div className="search-box"><Search size={17}/><input type="search" placeholder="搜索动作、英文名或别名" aria-label="搜索动作"
        value={q} onChange={e=>setQ(e.target.value)}/></div>
      <button className="only" aria-pressed={mine} onClick={()=>setMine(!mine)}>已选 {names.length}</button>
    </div>
    <div className="part-tabs">{['全部',...parts].map(t=><button key={t} onClick={()=>setFilter(t)} aria-pressed={filter===t}>{t}</button>)}</div>
    {editing ? <ExerciseForm key={editing==='new'?'new':'edit:'+editing.name} {...props} original={editing==='new'?undefined:editing}
      initialPart={filter==='全部'?'':filter}
      done={part=>{
        setEditing(null)
        if(part){setMine(false);setFilter(part);setQ('')}
      }}/> :
      <button type="button" className="add-custom" onClick={()=>setEditing('new')}><Plus size={16}/>添加动作</button>}
    {!found.length && <p className="empty">{mine?'当前筛选中没有已选动作':'没有匹配的动作'}
      <button onClick={()=>{setFilter('全部');setMine(false);setQ('')}}>查看全部</button></p>}
    {parts.map(part=>{
      const list=found.filter(i=>i.primary_body_part===part)
      return list.length>0 && <section key={part} className="part-group">
        <h3>{part}</h3>
        <div className="exercise-grid">{list.map(({name,english})=>{
          const yes=names.includes(name)
          const custom=p.custom_exercises.find(x=>x.name===name)
          const choice=<button key={name} aria-label={name} aria-pressed={yes}
            onClick={()=>update({...p,selected:yes?names.filter(n=>n!==name):[...names,name]})}>
            <span>{name}{!compact && <small>{english||'自定义'}</small>}</span>
            {yes?<Check size={16}/>:compact?<Plus size={15}/>:<CirclePlus size={18}/>}
          </button>
          return custom ? <div key={name} className="custom-row">{choice}
            <button type="button" aria-label={'编辑'+name} title="编辑动作"
              onClick={e=>{
                setEditing(custom)
                e.currentTarget.closest('.library')?.querySelector('.library-top')?.scrollIntoView({block:'nearest'})
              }}><Pencil size={14}/></button>
          </div> : choice
        })}</div>
      </section>
    })}
  </div>
}

function NumberField({label,value,min=1,max=100000,step=1,change,optional=false,unit=''}:{
  label:string,value?:number,min?:number,max?:number,step?:number,change:(v:number)=>void,optional?:boolean,unit?:string
}) {
  const input=useRef<HTMLInputElement>(null)
  useEffect(()=>{
    const el=input.current
    if(el && el!==document.activeElement) el.value=value==null?'':String(value)
  },[value])
  return <label className="value-row"><span>{label}</span>
    <input ref={input} type="number" aria-label={label} min={min} max={max} step={step} required={!optional}
      defaultValue={value} placeholder={optional?'自动':''}
      onChange={e=>{
        const n=e.target.valueAsNumber
        if(optional && !e.target.value && !e.target.validity.badInput) change(NaN)
        else if(e.target.validity.valid && Number.isInteger(n)) change(n)
      }}/>{unit && <small>{unit}</small>}
  </label>
}

function TravelField({profile:p,update}:Preferences) {
  const out=Math.floor(p.travel_minutes/2)
  return <>
    <NumberField label="往返路程" unit="分钟" value={p.travel_minutes} min={0} max={1439}
      change={v=>update({...p,travel_minutes:v})}/>
    <p className="hint">去程 {out} 分钟，返程 {p.travel_minutes-out} 分钟。路程另占可用时间，训练满 {p.max_session_minutes} 分钟共需 {p.max_session_minutes+p.travel_minutes} 分钟。</p>
  </>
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
    <TravelField profile={p} update={update}/>
    {ref.missing.length>0 && <p className="hint caution">{ref.missing.join('、')}的预计时长超过单次上限。</p>}
    <button type="button" className="detail w-full" onClick={advanced}><Settings2 size={17}/>高级设置</button>
  </div>
}

function Frequency({profile:p,update}:Preferences) {
  const active=selectedParts(p.selected,p.custom_exercises)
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
    <p className="hint">选中允许同练的部位，双向生效。固定训练可单独例外。单练肩、二头、三头或腹，每场搭配得分扣 2 分，仍可安排。</p>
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
  const setPart=(key:'part_minutes'|'recovery_days'|'linked_days',name:string)=>(n:number)=>set({...p,[key]:{...p[key],[name]:n}})
  return <dialog className="advanced" ref={dialog} aria-label="高级设置" onCancel={close} onClick={e=>{if(e.target===dialog.current)close()}}>
    <form onSubmit={e=>{
      e.preventDefault()
      const bad=selectedParts(p.selected,p.custom_exercises).find(n=>(p.goals[n]?.target??0)>(p.goals[n]?.max??p.weekly_days*p.daily_sessions))
      if(bad){setMessage(bad+'的目标次数超过上限，请调整部位训练频次。');return}
      update(p);close()
    }}>
      <header><h2>设置</h2><button type="button" className="icon-btn" aria-label="关闭设置" onClick={close}><X size={20}/></button></header>
      <div className="advanced-body" key={revision}>
        <label className="room-switch">显示日程地点<input type="checkbox" checked={p.rooms} onChange={e=>set({...p,rooms:e.target.checked})}/></label>
        <details open><summary>训练限制</summary>
          <TravelField profile={p} update={set}/>
          <NumberField label="每日最多训练" value={p.daily_sessions} unit="次" change={setN('daily_sessions')}/>
          <NumberField label="每次最多部位" value={p.max_parts} max={parts.length} unit="个" change={setN('max_parts')}/>
        </details>
        <details><summary>部位搭配</summary><Pairing profile={p} update={set}/></details>
        <details><summary>部位训练频次</summary><Frequency profile={p} update={set}/></details>
        <details><summary>预计训练时长</summary>
          <p className="hint">每场只加一次准备时间。单练臀腿预计 {p.part_minutes['臀腿']} 分钟基础训练 + {p.warmup_minutes} 分钟准备，共 {p.part_minutes['臀腿']+p.warmup_minutes} 分钟。</p>
          <NumberField label="每场准备" value={p.warmup_minutes} min={0} step={10} unit="分钟" change={setN('warmup_minutes')}/>
          {parts.map(n=><NumberField key={n} label={n} value={p.part_minutes[n]} min={10} step={10} unit="分钟" change={setPart('part_minutes',n)}/>)}
        </details>
        <details><summary>肌群恢复间隔</summary>
          <p className="hint">同一部位每天最多练一次。中间休息 0、1、2 天时，周一练完分别可在周二、周三、周四再练。</p>
          {parts.map(n=><NumberField key={n} label={n} value={p.recovery_days[n]} min={0} unit="天" change={setPart('recovery_days',n)}/>)}
        </details>
        <details><summary>关联部位间隔</summary>
          <p className="hint">箭头从先练部位指向后练部位。不同日期之间至少空出指定天数，0 天可次日练。同日搭配不受影响。</p>
          {linkedPairs.map(([a,b])=>{
            const key=a+'|'+b
            return <NumberField key={key} label={a+' → '+b} value={p.linked_days[key]} min={0} unit="天" change={setPart('linked_days',key)}/>
          })}
        </details>
      </div>
      {message && <p role="alert">{message}</p>}
      <footer><button type="button" onClick={()=>{
        set({...fresh(),selected:p.selected,custom_exercises:p.custom_exercises,weekly_days:p.weekly_days,max_session_minutes:p.max_session_minutes})
        reset(revision+1);setMessage('')
      }}>恢复默认</button><button className="create">保存设置</button></footer>
    </form>
  </dialog>
}
