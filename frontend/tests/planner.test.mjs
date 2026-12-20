import {test} from 'node:test'
import assert from 'node:assert/strict'
import {fresh} from '../src/profile.ts'
import {emptyPlan,applyResult,requestFor,cards,conflictMessage,key,weekKey,splitResult,replanStart,storePair,weekPreview,priorTrainingDays} from '../src/planner.ts'

const start=new Date(2026,11,21,7)
const later=new Date(2026,11,22,10)
const p={...fresh(),selected:['三头下压']}
const slots=[0,2,4].map(day=>({day,start:'17:00',end:'20:00',tone:'window',penalty:1}))
const session={combo:'臂（三头）',label:'臂（三头）',start:'2026-12-21T18:00',end:'2026-12-21T18:30',fixed:false}
const other={...session,start:'2026-12-23T18:00',end:'2026-12-23T18:30'}
const result={selection:{selected:p.selected,recommendation_seed:20,offered:{}},plan:[session,other],sessions:[session,other]}
test('initial request uses local Monday, user windows and only active targets',()=>{
  const request=requestFor(start,start,slots,{...p,goals:{胸:{max:1}}},emptyPlan(),false)
  assert.equal(request.path,'plan')
  assert.equal(request.body.start,'2026-12-21T00:00')
  assert.equal(request.body.windows[1].start,'2026-12-23T17:00')
  assert.equal(request.body.windows[1].penalty,1)
  assert.deepEqual(request.body.settings.goals,{})
  assert.equal(request.body.settings.rooms,undefined)
  assert.throws(()=>requestFor(start,start,[],p,emptyPlan(),false),/可用时间/)
  assert.notEqual(weekKey(start),weekKey(new Date(2026,11,28)))
})
test('replanning keeps original selection, omits expired locks, records missed training once',()=>{
  const w={...emptyPlan(),result,locked:[key(session),key(other)]}
  assert.throws(()=>requestFor(start,later,slots,p,w,true),/漏练/)
  w.marks[key(session)]='missed'
  const req=requestFor(start,later,slots,{...p,selected:['三头下压','哑铃弯举']},w,true)
  assert.equal(req.path,'replan')
  assert.deepEqual(req.body.input.selected,['三头下压'])
  assert.deepEqual(req.body.input.locked,[other])
  assert.equal(req.body.input.history[0].status,'missed')
  const updated=applyResult(start,slots,w,{...result,plan:[other],sessions:[other]},true)
  assert.equal(cards(start,slots,updated).length,2)
  assert.equal(requestFor(start,later,slots,p,updated,true).body.input.history.length,1)
  assert.deepEqual(updated.locked,[key(other)])
})
test('ongoing sessions block replanning and schedule changes flag only actual overlaps',()=>{
  const w={...emptyPlan(),result}
  assert.throws(()=>requestFor(start,new Date(2026,11,21,18,10),slots,p,w,true),/正在进行，结束后再调整/)
  const event={day:0,tone:'sand',title:'会议',start:'18:10',end:'18:45'}
  assert.match(conflictMessage(start,[...slots,event],w,'2026-12-21T07:00'),/会议/)
  assert.equal(conflictMessage(start,[...slots,{...event,start:'18:30'}],w,'2026-12-21T07:00'),'')
})
test('fixed rules appear only once and send unrounded times',()=>{
  const fixed={day:0,tone:'training',start:'18:10',end:'19:05',exercises:['平板卧推','引体向上']}
  const rows=[...slots,fixed]
  const c=cards(start,rows,emptyPlan())[0]
  assert.equal(c.workout.combo,'固定1@18:10｜胸＋背')
  const w={...emptyPlan(),result:{...result,plan:[c.workout]}}
  assert.equal(cards(start,rows,w).length,1)
  w.marks[key(c.workout)]='completed'
  const req=requestFor(start,later,rows,p,w,true)
  assert.equal(req.body.input.fixed[0].end,'19:05')
  assert.equal(req.body.input.history[0].status,'completed')
})

const second=new Date(2026,11,28,12)
const future={...session,start:'2026-12-28T18:00',end:'2026-12-28T18:30'}

test('two consecutive weeks include dated events once, recurring windows twice and a single fixed rule',()=>{
  const rows=[...slots,
    {tone:'sand',day:1,title:'会议',start:'12:00',end:'12:50',on:'2026-12-29'},
    {tone:'sand',day:2,title:'课',start:'14:00',end:'15:00'},
    {tone:'window',day:5,start:'10:00',end:'11:00',on:'2027-01-02'},
    {tone:'training',day:4,start:'18:10',end:'19:10',exercises:['三头下压']}]
  const {body}=requestFor(start,start,rows,p,emptyPlan(),false)
  assert.equal(body.weeks,2)
  assert.deepEqual(body.windows.map(w=>w.start.slice(0,10)),
    ['2026-12-21','2026-12-23','2026-12-25','2026-12-28','2026-12-30','2027-01-01','2027-01-02'])
  assert.deepEqual(body.events.map(e=>e.start),['2026-12-23T14:00','2026-12-29T12:00','2026-12-30T14:00'])
  assert.equal(body.fixed.length,1)
})

test('two-week storage isolates cards and merges both weeks for stable replan from the second week',()=>{
  const joined={...result,plan:[session,other,future],sessions:[session,other,future]}
  const pair=splitResult(start,slots,[emptyPlan(),emptyPlan()],joined,false)
  assert.equal(cards(start,slots,pair[0]).length,2)
  assert.deepEqual(cards(second,slots,pair[1]).map(c=>c.workout.start),[future.start])
  assert.equal(weekKey(replanStart(second,later,pair[1],pair[0])),weekKey(start))
  assert.equal(weekKey(replanStart(second,second,pair[1],pair[0])),weekKey(second))
  pair[0].locked=[key(other)]
  pair[0].marks[key(session)]='completed'
  pair[1].locked=[key(future)]
  const {body}=requestFor(start,later,slots,p,pair[0],true,pair[1])
  assert.deepEqual(body.input.locked,[other,future])
  assert.equal(body.input.history.length,1)
  assert.deepEqual(body.previous.sessions,joined.sessions)
  const updated=splitResult(start,slots,pair,{...joined,plan:[other,future],sessions:[other,future]},true)
  assert.deepEqual(updated[0].past,[session])
  assert.deepEqual(updated[1].past,[])
  assert.deepEqual(updated[1].locked,[key(future)])
  assert.deepEqual(updated[0].locked,[key(other)])
})

test('a second-week storage error restores the existing first week',()=>{
  const data=new Map([[weekKey(start),'before']])
  const storage={getItem:k=>data.get(k)??null,removeItem:k=>data.delete(k),
    setItem(k,v){if(k===weekKey(second)) throw Error('quota');data.set(k,v)}}
  assert.throws(()=>storePair(start,[emptyPlan(),emptyPlan()],storage),/quota/)
  assert.equal(data.get(weekKey(start)),'before')
})

test('a single dated window is never copied to the next week',()=>{
  const rows=[{...slots[0],on:'2026-12-21'}]
  const {body}=requestFor(start,start,rows,p,emptyPlan(),false)
  assert.equal(body.windows.length,1)
  assert.equal(body.weeks,2)
})

test('Sunday shows today separately from the following week and previews its first training',()=>{
  const sunday=new Date(2026,11,20,7,30)
  const today={...session,start:'2026-12-20T14:00',end:'2026-12-20T14:30'}
  const rows=[...slots,{day:6,start:'14:00',end:'16:00',tone:'window',on:'2026-12-20'}]
  const {body}=requestFor(sunday,sunday,rows,p,emptyPlan(),false)
  assert.equal(body.now,'2026-12-20T07:30')
  assert.equal(body.weeks,2)
  assert.ok(body.windows.some(w=>w.start==='2026-12-21T17:00'))
  const joined={...result,plan:[today,other,session],sessions:[today,other,session]}
  const pair=splitResult(sunday,rows,[emptyPlan(),emptyPlan()],joined,false)
  assert.equal(cards(sunday,rows,pair[0]).length,1)
  assert.equal(cards(start,rows,pair[1]).length,2)
  assert.deepEqual(weekPreview(start,rows,pair[1]),{ready:true,detail:'12月21日 18:00 三头'})
  assert.match(weekPreview(start,[rows.at(-1)],emptyPlan()).detail,/没有可用时间/)
  assert.match(weekPreview(start,rows,emptyPlan()).detail,/尚未生成/)
  const none={...emptyPlan(),result:{...result,plan:[],sessions:[]}}
  assert.match(weekPreview(start,rows,none).detail,/未排入训练/)
})

test('rolling a plan forward carries two distinct completed dates, excluding missed workouts',()=>{
  const storage={
    getItem(k){return this[k]},
    'lianxu.plan.v1.2026-12-07':JSON.stringify({marks:{'腿@2026-12-13T17:00':'completed'}}),
    'lianxu.plan.v1.2026-12-14':JSON.stringify({marks:{
      '胸@2026-12-18T17:00':'completed','腹@2026-12-18T19:00':'completed',
      '固定6@19:00｜背@2026-12-19T19:00':'completed','肩@2026-12-20T18:00':'missed'}}),
    'lianxu.plan.v1.2026-12-21':JSON.stringify({marks:{[key(session)]:'completed'}}),
  }
  const previous=priorTrainingDays(start,storage)
  assert.deepEqual(previous,['2026-12-18','2026-12-19'])
  const original=requestFor(start,start,slots,p,emptyPlan(),false,emptyPlan(),previous)
  assert.deepEqual(original.body.prior_training_days,previous)
  const updated=requestFor(start,start,slots,p,{...emptyPlan(),result},true,emptyPlan(),previous)
  assert.deepEqual(updated.body.input.prior_training_days,previous)
  assert.deepEqual(updated.body.input.history,[])
})
