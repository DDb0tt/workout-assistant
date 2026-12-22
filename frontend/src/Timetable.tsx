import { useEffect, useRef, useState } from 'react'
import { format, isSameDay } from 'date-fns'
import { Check, Lock, X, Clock3, Dumbbell, MapPin } from 'lucide-react'
import { dateKey, days, slots, positions, rangeFor, weekdays, type Entry } from './calendar'

type Props = {
  entries: Entry[]
  select: (day:number,start:string,end:string)=>void
  focus: Date
  today: Date
  direction: number
  moveWeek: (by: number) => void
  inspect: (item: Entry) => void
}

function TimeAxis() {
  return <div className="axis" aria-label="节次时间">
    <div className="corner"><Clock3 size={18} /></div>
    <div className="tracks">
      {slots.map(({start,end,label},i) =>
        <div className={typeof label==='number'?'time':'time break'} key={start} style={{gridRow:i+1}}>
          <strong>{label}</strong><span>{start}<br/>{end}</span>
        </div>)}
    </div>
  </div>
}

function Weekday({date, today, items, inspect, select}: {
  date: Date, today: Date, items: Entry[], inspect: Props['inspect'], select: Props['select']
}) {
  const day=(date.getDay()+6)%7
  const [drag,setDrag]=useState<[number,number]|null>(null)
  const first=drag?Math.min(...drag):-1
  const last=drag?Math.max(...drag):-1
  const current = isSameDay(date,today)
  return <section className={'day'+ (current?' current':'')} aria-label={format(date,'M月d日')}>
    <header aria-current={current ? 'date' : undefined}>
      <span>{weekdays[(date.getDay()+6)%7]}</span>
      <b>{date.getDate()}</b>
    </header>
    <div className="tracks" onPointerDown={e=>{
        const cell=(e.target as HTMLElement).closest<HTMLElement>('[data-slot]')
        if(!cell || e.button!==0) return
        const i=Number(cell.dataset.slot)
        e.currentTarget.setPointerCapture(e.pointerId)
        setDrag([i,i])
      }} onPointerMove={e=>{
        if(!drag) return
        const cell=document.elementFromPoint(e.clientX,e.clientY)?.closest<HTMLElement>('[data-slot]')
        if(cell && e.currentTarget.contains(cell)) setDrag([drag[0],Number(cell.dataset.slot)])
      }} onPointerCancel={()=>setDrag(null)} onPointerUp={()=>{
        if(drag) select(day,slots[first].start,slots[last].end)
        setDrag(null)
      }}>
      {slots.map(({start,end,label},i) =>
        <div key={start} data-slot={i} style={{gridRow:i+1}}
          title={typeof label==='string' ? label+' '+start+'–'+end : undefined}
          className={'cell'+(typeof label==='string'?' break':'')+(i>=first && i<=last?' picking':'')} />)}
      {positions(items).map(({item,span,lane,count},index) => {
        const placement={gridRow:span.join(' / '), ...(count>1?{width:'calc('+100/count+'% - 4px)',marginLeft:'calc('+100*lane/count+'% + 2px)'}:{})}
        const training = item.tone === 'training'
        const Icon=item.outcome==='completed'?Check:item.outcome==='missed'?X:item.locked?Lock:Dumbbell
        const state=item.outcome==='completed'?'已完成':item.outcome==='missed'?'漏练':item.locked?'已锁定':''
        const time = item.start+'–'+item.end
        const out=training && item.depart && item.depart!==item.start ? item.depart : ''
        const back=training && item.returnAt && item.returnAt!==item.end ? item.returnAt : ''
        const route=out || back
        const detail=[item.title,out && out+' 出发',training?'训练 '+time:time,
          back && back+' 返回',item.location,state].filter(Boolean).join(' · ')
        return <button key={index} title={detail} style={placement}
          className={'entry '+item.tone+(route?' route':'')+(item.changed?' changed':'')+(item.outcome?' '+item.outcome:'')+(span[1]-span[0]===1 && ![6,12].includes(span[0])?' compact':'')+(count>1?' shared':'')} onClick={()=>inspect(item)}
          aria-label={detail}>
          {out && <span className="journey outbound"><span>{out} 出发</span></span>}
          <strong>{training && <Icon className={state?"state-icon":""} size={17} strokeWidth={2.25}/>}{item.title}</strong>
          <small>{route ? <>{item.start}–<wbr/>{item.end}</> : training || !item.location ? time : <><MapPin size={12}/>{item.location}</>}</small>
          {back && <span className="journey inbound"><span>{back} 返回</span></span>}
        </button>
      })}
    </div>
  </section>
}

export function Timetable({focus,today,direction,moveWeek,inspect,entries,select}: Props) {
  const viewport = useRef<HTMLDivElement>(null)
  const touch = useRef<{x:number,y:number}|null>(null)
  const dates = days(focus)
  const gapRows=entries.map(rangeFor).filter(([a,b])=>b===a+1).map(([a])=>a)


  useEffect(()=>{
    const el = viewport.current!
    let delta=0, last=0, lastMove=-Infinity
    function wheel(e: WheelEvent) {
      if (e.ctrlKey || e.metaKey || e.altKey) return
      const horizontal = Math.abs(e.deltaX) > Math.abs(e.deltaY)
      // In a short window keep native vertical scrolling available.
      if (!horizontal && !e.shiftKey && el.scrollHeight > el.clientHeight + 1) {
        const canScroll = e.deltaY > 0 ? el.scrollTop+el.clientHeight < el.scrollHeight-1 : el.scrollTop > 1
        if (canScroll) return
      }
      e.preventDefault()
      const now=performance.now()
      const change=(horizontal? e.deltaX:e.deltaY)*(e.deltaMode===1 ? 18 : e.deltaMode===2 ? 500 : 1)
      if (now-last>160 || change*delta<0) delta=0
      last=now
      if (now-lastMove<380) return
      delta+=change
      if (Math.abs(delta)<45) return
      moveWeek(Math.sign(delta))
      lastMove=now
      delta=0
    }
    el.addEventListener('wheel',wheel,{passive:false})
    return ()=>el.removeEventListener('wheel',wheel)
  },[moveWeek])

  return <div ref={viewport} className="board" aria-label="周日程表"
    onTouchStart={e=>{
      const t=e.touches[0]
      touch.current=e.touches.length===1 ? {x:t.clientX,y:t.clientY} : null
    }} onTouchEnd={e=>{
      if (!touch.current) return
      const t=e.changedTouches[0]
      const dx=touch.current.x-t.clientX
      if (Math.abs(dx)>45 && Math.abs(dx)>Math.abs(touch.current.y-t.clientY)*1.5) moveWeek(Math.sign(dx))
      touch.current=null
    }}>
    <div className={'sheet'+(gapRows.includes(6)?' lunch-event':'')+(gapRows.includes(12)?' evening-event':'')}>
      <TimeAxis/>
      <div className="week-clip">
        <div key={dateKey(dates[0])} className={'week '+(direction>0?'next':direction<0?'prev':'')}>
          {dates.map((date,i)=><Weekday key={dateKey(date)} date={date} today={today}
            items={entries.filter(item=>item.day===i)} inspect={inspect} select={select}/>)}
        </div>
      </div>
    </div>
  </div>
}
