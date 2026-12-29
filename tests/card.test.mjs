import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
const code = await readFile(new URL("../custom_components/cloudprediction/www/solar-irradiance-forecast-card.js",import.meta.url), "utf8");
const {forecastView,localFormatter} = await import("data:text/javascript;base64,"+Buffer.from(code).toString("base64"));
const now=Date.parse("2026-12-29T14:05:00Z");
const base=Date.parse("2026-12-29T13:45:00Z");
function state(count=96, night=false) {
  return {state:night?"0":"20",attributes:{
    issued_at:new Date(base).toISOString(),available_at:new Date(base+60000).toISOString(),
    forecast:Array.from({length:count},(_,i)=>({start:new Date(base+i*900000).toISOString(),end:new Date(base+(i+1)*900000).toISOString(),irradiance_w_m2:night?0:i*20%900})),
    source:"DWD",location:"Dedemsvaart",municipality:"Hardenberg",
  }};
}
test("24h window displays only current and future rows",()=>{
  const v=forecastView(state(),now);
  assert.equal(v.error,undefined);
  assert.equal(v.horizon,96);
  assert.equal(v.rows.length,95);
  assert.equal(v.current.value,20);
  assert.equal(v.start,now);
  assert.equal(v.end,base+96*900000);
  assert.equal(v.peak,880);
});
test("legacy four-hour window remains supported",()=>{
  const v=forecastView(state(16),now);
  assert.equal(v.rows.length,15);
  assert.equal(v.horizon,16);
});
test("legitimate zero night data is not an error",()=>{
  const v=forecastView(state(96,true),now);
  assert.equal(v.error,undefined);
  assert.equal(v.current.value,0);
  assert.equal(v.peak,0);
});
test("missing entity and unavailable/unknown never present zero",()=>{
  assert.equal(forecastView(undefined,now).error,"missing_entity");
  for (const status of ["unknown","unavailable"]) assert.equal(forecastView({...state(),state:status},now).error,"unavailable");
  assert.equal(forecastView({state:"0",attributes:{}},now).error,"invalid");
});
test("stale, future issue and no current quarter fail closed",()=>{
  assert.equal(forecastView(state(),base+3600000).error,"stale");
  assert.equal(forecastView(state(),base-120000).error,"stale");
  assert.equal(forecastView(state(),base-30000).error,"stale");
});
test("invalid length, malformed data or nonconsecutive rows reject entire issue",()=>{
  for (const length of [0,15,17,95,97]) assert.equal(forecastView(state(length),now).error,"invalid");
  const mutations=[
    s=>delete s.attributes.forecast[95],
    s=>s.attributes.forecast[95].irradiance_w_m2=null,
    s=>s.attributes.forecast[95].irradiance_w_m2="0",
    s=>s.attributes.forecast[95].irradiance_w_m2=-1,
    s=>s.attributes.forecast[95].irradiance_w_m2=NaN,
    s=>s.attributes.forecast[95].irradiance_w_m2=1501,
    s=>s.attributes.forecast[95].start=s.attributes.forecast[94].start,
    s=>s.attributes.forecast[95].end=s.attributes.forecast[94].end,
  ];
  for (const mutate of mutations){const s=state();mutate(s);assert.equal(forecastView(s,now).error,"invalid");}
});
test("Home Assistant time zone incl daylight saving and 24-hour time",()=>{
  const fmt=localFormatter("nl-NL","Europe/Amsterdam");
  assert.equal(fmt.format(new Date("2026-12-29T23:15:00Z")),"00:15");
  assert.equal(fmt.format(new Date("2026-07-01T22:15:00Z")),"00:15");
  const autumn=localFormatter("en-GB","Europe/Amsterdam",true);
  const a=autumn.format(new Date("2026-10-25T00:15:00Z"));
  const b=autumn.format(new Date("2026-10-25T01:15:00Z"));
  assert.match(a,/02:15/); assert.match(b,/02:15/); assert.notEqual(a,b);
});
