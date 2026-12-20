import test from 'node:test'
import assert from 'node:assert/strict'
import { initialRules, checkRule, weekRules, fitsWindow, positions, days, dateKey, periods, slots, gridRow, rowsFor, demoWeek } from '../src/calendar.ts'

test('Sunday belongs to the week starting on the previous Monday', () => {
  const week = days(new Date(2027, 0, 3))
  assert.deepEqual(week.map(dateKey), [
    '2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31',
    '2027-01-01', '2027-01-02', '2027-01-03',
  ])
  assert.equal(dateKey(days(new Date(2027, 0, 4))[0]), '2027-01-04')
})

test('14 lessons skip two recess rows', () => {
  assert.deepEqual(periods.map((_,i)=>gridRow(i)), [1,2,3,4,5,7,8,9,10,11,13,14,15,16])
  assert.deepEqual(rowsFor('08:30','09:55'), {gridRow:'1 / 3'})
  assert.deepEqual(rowsFor('16:00','17:10'), {gridRow:'10 / 12'})
  assert.deepEqual(rowsFor('19:40','20:20'), {gridRow:'14 / 15'})
  assert.deepEqual(rowsFor('21:10','21:45'), {gridRow:'16 / 17'})
})

test('lunch and evening are selectable and align with adjoining lessons', () => {
  assert.equal(slots.length,16)
  assert.deepEqual(slots[5], {label:'中午', start:'12:25', end:'13:30'})
  assert.deepEqual(slots[11], {label:'晚上', start:'17:25', end:'19:00'})
  for (const [i,slot] of slots.entries()) {
    assert.deepEqual(rowsFor(slot.start,slot.end), {gridRow:(i+1)+' / '+(i+2)})
  }
  assert.deepEqual(rowsFor('12:30','13:10'), {gridRow:'6 / 7'})
  assert.deepEqual(rowsFor('11:45','13:30'), {gridRow:'5 / 7'})
  assert.deepEqual(rowsFor('17:25','19:40'), {gridRow:'12 / 14'})
  assert.deepEqual(rowsFor('16:45','19:40'), {gridRow:'11 / 14'})
  assert.equal(rowsFor('09:10','09:15'),null)
})

test('all example cards occupy distinct visible cells', () => {
  const today = new Date(2026,11,20)
  for (const date of [6,13,20,27]) {
    const week=demoWeek(new Date(2026,11,date),today)
    const used=new Set()
    assert.equal(week.filter(e=>e.tone==='training').length,3)
    for (const item of week) {
      const {gridRow} = rowsFor(item.start,item.end)
      const [start,end]=gridRow.split(' / ').map(Number)
      for(let i=start;i<end;i++){
        const id=item.day+'-'+i
        assert.ok(!used.has(id))
        used.add(id)
      }
    }
  }
})
const sunday=new Date(2026,11,20)
const next=new Date(2026,11,27)
const fixed={id:'a',title:'胸',tone:'training',exercises:['平板卧推'],day:6,start:'18:00',end:'19:00'}
const event={id:'b',title:'小组会议',tone:'sand',day:6,on:'2026-12-20',start:'18:30',end:'19:30'}
const windowRule={id:'c',title:'偏好',tone:'window',day:6,start:'17:30',end:'19:30'}

test('all ordinary schedules use the same sand fill',()=>{
  assert.deepEqual([...new Set(initialRules(sunday).map(item=>item.tone))],['sand'])
})

test('weekly rules recur, dated events do not',()=>{
  const all=[event,fixed,windowRule]
  assert.equal(weekRules(all,sunday).length,3)
  assert.deepEqual(weekRules(all,next),[windowRule,fixed])
  assert.ok(fitsWindow(fixed,all))
  assert.ok(!fitsWindow(fixed,[{...windowRule,start:'18:01'}]))
})

test('fixed training checks actual times and requires exercises',()=>{
  assert.match(checkRule(fixed,[event]),/小组会议/)
  assert.match(checkRule(event,[fixed]),/冲突/)
  assert.equal(checkRule({...event,start:'19:00'},[fixed]),'')
  assert.equal(checkRule(fixed,[windowRule]),'')
  assert.match(checkRule({...fixed,exercises:[]},[]),/动作/)
  assert.match(checkRule({...event,end:'17:59'},[]),/结束时间/)
})

test('recess and coincident dates stay accessible',()=>{
  const layout=positions([fixed,event])
  assert.deepEqual(layout.map(x=>x.lane),[0,1])
  assert.deepEqual(layout.map(x=>x.count),[2,2])
  assert.deepEqual(layout[0].span,[12,13])
})
