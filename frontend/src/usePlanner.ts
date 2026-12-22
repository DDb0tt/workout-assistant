import { useMemo, useRef, useState } from 'react'
import { addDays, addWeeks, format } from 'date-fns'
import { cards, conflictMessage, fetchPlan, key, minute, planDates, priorTraining, readPair, readWeek,
  replanStart, requestFor, savedPlanKeys, splitResult, storePair, weekKey, weekPreview, type WeekPlan } from './planner'
import type {Rule} from './calendar'
import type {Profile} from './profile'

export function usePlanner(focus:Date, rules:Rule[], profile:Profile, finish:()=>void) {
  const storage=weekKey(focus)
  const [revision,bump]=useState(0)
  const [week,following]=useMemo(()=>readPair(focus),[storage,revision])
  const nextPreview=weekPreview(addWeeks(focus,1),rules,following)
  const [busy,setBusy]=useState(false)
  const running=useRef(false)
  const [message,setMessage]=useState('')
  const [ask,setAsk]=useState('')
  const [changes,setChanges]=useState<string[]>([])
  const entries=cards(focus,rules,week)

  function save(next:WeekPlan) {
    try {
      localStorage.setItem(storage,JSON.stringify(next))
      bump(n=>n+1)
    } catch {
      setMessage('保存失败，请检查浏览器存储空间。')
      return false
    }
    return true
  }

  function clearPlans() {
    if(running.current) return
    try {
      const keys=savedPlanKeys(localStorage)
      if(!keys.length) {
        setMessage('没有可清除的训练计划。')
        return
      }
      if(!window.confirm('确定清除所有周的训练计划吗？\n\n过去和未来的计划、临时锁定、已完成及漏练记录都会删除，无法撤销。\n日程、可用时间、固定训练、动作库和设置都会保留。')) return
      for(const k of keys) localStorage.removeItem(k)
      setMessage('已清除所有周的训练计划和执行记录。')
    } catch {
      setMessage('未能清除全部计划，请检查浏览器的存储权限。')
    }
    setAsk('')
    setChanges([])
    bump(n=>n+1)
  }

  function startForReplan(now:Date) {
    return replanStart(focus,now,week,readWeek(addWeeks(focus,-1)))
  }

  function onCalendarChange(next:Rule[]) {
    if(!week.result) return
    const clock=new Date()
    const dates=planDates(startForReplan(clock))
    for(const date of dates) {
      const conflict=conflictMessage(date,next,readWeek(date),minute(clock))
      if(conflict) {
        setAsk(format(date,'M月d日')+' 起的这周，'+conflict)
        return
      }
    }
    setAsk('')
  }

  async function run(stable:boolean) {
    if(running.current) return
    const now=new Date()
    const start=stable?startForReplan(now):focus
    const dates=planDates(start)
    const before=readPair(start)
    const range=format(dates[0],'M月d日')+' 至 '+format(addDays(dates[1],6),'M月d日')
    if(!stable && before.some(p=>p.result) && !window.confirm(
      '将重新制定 '+range+' 的两周计划，替换未来安排并保留执行记录。'+
      (before.some(p=>p.locked.length)?'这两周的临时锁定也会清除。':'')+'继续吗？')) return
    setMessage('')
    setAsk('')
    running.current=true
    setBusy(true)
    try {
      const prior=priorTraining(start,localStorage)
      const request=requestFor(start,now,rules,profile,before[0],stable,before[1],prior.days,prior.byPart)
      const result=await fetchPlan(request)
      const pair=splitResult(start,rules,before,result,stable)
      const erased=dates.filter((_,i)=>!pair[i].result?.plan.length &&
        before[i].result?.plan.some(w=>!before[i].marks[key(w)]))
      if(erased.length && !window.confirm(erased.map(d=>format(d,'M月d日')).join('、')+
        ' 开始的周没有新安排。仍要替换原有训练吗？')) return
      try {storePair(start,pair)} catch {throw Error('保存两周计划失败，请检查浏览器存储空间。')}
      bump(n=>n+1)
      finish()
      const previous=new Set(before.flatMap(p=>p.result?.sessions.map(key)??[]))
      setChanges(stable?result.plan.map(key).filter(k=>!previous.has(k)):[])
      const next=weekPreview(dates[1],rules,pair[1])
      const second=format(dates[1],'M月d日')+' 起的一周'
      const saved=stable?'已重新规划。':'计划已保存。'
      const partial=result.metrics.D?'部分目标未满足。':''
      const notice=result.strategy!=='weighted'?'当前后端仍在使用旧版排程，请重启后端。':
        result.status==='FEASIBLE'?'已找到可行计划，尚未证明最优。':''
      setMessage(notice+(!next.ready ? second+next.detail :
        saved+partial+second+'，首场为 '+next.detail+'。'))
    } catch(err) {
      setMessage(err instanceof Error?err.message:'未能生成计划，请重试。')
    } finally {running.current=false;setBusy(false)}
  }

  return {week,following,nextPreview,save,entries,run,clearPlans,busy,ask,setAsk,message,setMessage,changes,onCalendarChange}
}
