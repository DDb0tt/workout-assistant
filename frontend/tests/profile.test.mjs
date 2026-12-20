import { test } from 'node:test'
import assert from 'node:assert/strict'
import {fresh, selectedParts, matches, reference, permitted, pairKey} from '../src/profile.ts'

test('catalog uses primary parts and does not add missing arm',()=>{
  assert.equal(matches('').length,44)
  assert.ok(matches('push up').some(i=>i.name==='俯卧撑'))
  assert.ok(matches('标准俯卧撑').some(i=>i.name==='俯卧撑'))
  assert.deepEqual(selectedParts(['平板卧推','上斜卧推','三头下压']),['胸','臂（三头）'])
})
test('reference uses dynamic limits, not the number of memos',()=>{
  const p=fresh()
  assert.equal(reference(p).minimum,0)
  p.selected=['平板卧推','三头下压']
  assert.equal(reference(p).minimum,1)
  assert.equal(reference(p).label('胸'),'3 次')
  p.max_session_minutes=60
  assert.equal(reference(p).label('胸'),'1–2 次')
  p.max_session_minutes=45
  assert.deepEqual(reference(p).missing,['胸'])
})
test('pair updates are symmetric and only affect this profile',()=>{
  const p=fresh()
  p.selected=['平板卧推','引体向上']
  assert.equal(reference(p).minimum,2)
  p.pairs[pairKey('胸','背')]=true
  assert.ok(permitted(p,'背','胸'))
  assert.equal(reference(p).minimum,1)
  assert.ok(!permitted(fresh(),'胸','背'))
})
test('leg training has 40 base minutes before the single warmup',()=>{
  const p=fresh()
  assert.equal(p.part_minutes['腿'],40)
  assert.equal(p.part_minutes['腿']+p.warmup_minutes,50)
})
test('frequency cap and custom duration affect estimates',()=>{
  const p=fresh()
  p.selected=['杠铃深蹲','臀推']
  p.goals['腿']={max:1}
  assert.equal(reference(p).label('腿'),'1 次')
  p.part_minutes['腿']=60
  assert.equal(reference(p).minimum,2)
  p.daily_sessions=2
  assert.equal(reference(p).label('臀'),'3 次')
})
