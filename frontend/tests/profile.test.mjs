import { test } from 'node:test'
import assert from 'node:assert/strict'
import {fresh, migrateProfile, selectedParts, matches, reference, permitted, pairKey} from '../src/profile.ts'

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
  assert.equal(p.part_minutes['臀腿'],40)
  assert.equal(p.part_minutes['臀腿']+p.warmup_minutes,50)
})
test('frequency cap and custom duration affect estimates',()=>{
  const p=fresh()
  p.selected=['杠铃深蹲','臀推']
  p.goals['臀腿']={max:1}
  assert.equal(reference(p).label('臀腿'),'1 次')
  assert.equal(reference(p).minimum,1)
  p.selected.push('跑步')
  assert.equal(reference(p).minimum,1)
  p.part_minutes['臀腿']=60
  assert.equal(reference(p).minimum,2)
  p.daily_sessions=2
  assert.equal(reference(p).label('有氧'),'3 次')
})

test('legacy profile keeps explicit lower-body edits and restores day-based defaults',()=>{
  const migrated=migrateProfile({part_minutes:{腿:50,臀:60}, goals:{腿:{target:1},臀:{max:2}},
    recovery_hours_by_group:{legs:72}, selected:['臀推','杠铃深蹲']})
  assert.equal(migrated.part_minutes.臀腿,50)
  assert.deepEqual(migrated.goals.臀腿,{target:1,max:2})
  assert.deepEqual(selectedParts(migrated.selected),['臀腿'])
  assert.deepEqual(migrated.recovery_days,fresh().recovery_days)
  assert.equal(migrateProfile({part_minutes:{腿:40,臀:60}}).part_minutes.臀腿,60)
})
