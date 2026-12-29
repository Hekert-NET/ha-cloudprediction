/** Browser smoke test of the actual shipped module with synthetic HA state. */
import assert from "node:assert/strict";
import { readFile, mkdir } from "node:fs/promises";
import { chromium } from "playwright";
const code = await readFile(new URL("../custom_components/cloudprediction/www/solar-irradiance-forecast-card.js",import.meta.url), "utf8");
const out = "card-preview";
await mkdir(out,{recursive:true});
const browser = await chromium.launch({headless:true});

async function demo(context, mode) {
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror",error=>errors.push(String(error)));
  await page.setContent(`<!doctype html><html><head><meta name="viewport" content="width=device-width, initial-scale=1"><style>
    :root{font:16px Roboto,Arial,sans-serif;--primary-text-color:#e6edf0;--secondary-text-color:#aab8c1;--card-background-color:#20262c;--secondary-background-color:#293238;--divider-color:#46515b;--primary-color:#5cc7e6;--accent-color:#ffc85b;background:#14181c;color:var(--primary-text-color)}
    body{margin:0;padding:16px;box-sizing:border-box}main{max-width:740px;margin:auto}
    ha-card{display:block}
  </style></head><body><main id="mount"></main></body></html>`);
  await page.evaluate(()=>{
    customElements.define("ha-card",class extends HTMLElement {
      connectedCallback(){this.style.display="block";this.style.background="var(--card-background-color)";this.style.border="1px solid var(--divider-color)";this.style.borderRadius="14px";}
    });
    customElements.define("ha-icon",class extends HTMLElement {});
  });
  await page.addScriptTag({type:"module",content:code});
  await page.waitForFunction(()=>customElements.get("solar-irradiance-forecast-card"));
  await page.evaluate(()=>{
    const now=Date.now(), start=Math.floor(now/900000)*900000-900000;
    const entity="sensor.cloudprediction_example";
    const attrs={device_class:"irradiance",location:"Example Town",municipality:"Example Region",
      friendly_name:"Example town forecast",source:"DWD ICON-D2-RUC",
      issued_at:new Date(start).toISOString(),available_at:new Date(start+60000).toISOString(),
      forecast:Array.from({length:96},(_,i)=>({start:new Date(start+i*900000).toISOString(),
        end:new Date(start+(i+1)*900000).toISOString(),
        irradiance_w_m2:Math.round(Math.max(0,Math.sin((i+5)/35*Math.PI))*720)}))};
    const card=document.createElement("solar-irradiance-forecast-card");
    card.setConfig({entity,title:"Zonnestraling"});
    card.hass={language:"nl",config:{time_zone:"Europe/Amsterdam"},states:{[entity]:{state:String(attrs.forecast[1].irradiance_w_m2),attributes:attrs}}};
    document.querySelector("#mount").append(card);
    window.demoCard=card;
  });
  const svg=page.locator("solar-irradiance-forecast-card svg");
  assert.equal(await svg.count(),1);
  assert.match(await page.locator("solar-irradiance-forecast-card .badge").innerText(),/24/);
  const slider=page.locator("solar-irradiance-forecast-card input[type=range]");
  const graph=await svg.boundingBox();
  assert.ok(graph.width>250 && graph.height>100);
  if(mode==="mobile") await page.touchscreen.tap(graph.x+graph.width*.58,graph.y+graph.height*.4);
  else await page.mouse.move(graph.x+graph.width*.58,graph.y+graph.height*.4);
  const before=Number(await slider.inputValue());
  assert.ok(before>10, "pointer/touch selected future quarter");
  const detail=await page.locator("solar-irradiance-forecast-card #detail-value").innerText();
  assert.match(detail,/W\/m²/);
  await page.screenshot({path:`${out}/${mode}.png`,fullPage:true});
  await slider.focus();
  await slider.press("ArrowRight");
  assert.equal(Number(await slider.inputValue()),before+1);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
  assert.deepEqual(errors,[]);
  // Editor must preserve typing, focus and selection across HA updates.
  await page.evaluate(()=>{
    const editor=document.createElement("solar-irradiance-forecast-card-editor");
    editor.setConfig({entity:"sensor.cloudprediction_example", title:"Old title"});
    editor.hass=demoCard._hass;
    document.querySelector("#mount").append(editor);
    window.demoEditor=editor;
    window.editorChange=null;
    editor.addEventListener("config-changed",event=>window.editorChange=event.detail.config);
  });
  const titleField=page.locator("solar-irradiance-forecast-card-editor #title");
  await titleField.fill("New title being edited");
  await page.evaluate(()=>{
    demoEditor.hass={...demoCard._hass,states:{...demoCard._hass.states,"sensor.unrelated":{state:"1",attributes:{}}}};
  });
  assert.equal(await titleField.inputValue(),"New title being edited");
  assert.equal(await page.evaluate(()=>demoEditor.shadowRoot.activeElement===demoEditor.shadowRoot.querySelector("#title")),true);
  await page.evaluate(()=>{
    demoEditor.hass={...demoCard._hass,states:{...demoCard._hass.states,"sensor.cloudprediction_another":{state:"0",attributes:{friendly_name:"Another town"}}}};
  });
  assert.equal(await titleField.inputValue(),"New title being edited");
  assert.equal(await page.evaluate(()=>demoEditor.shadowRoot.activeElement===demoEditor.shadowRoot.querySelector("#title")),true);
  await titleField.press("Tab");
  assert.equal(await page.evaluate(()=>window.editorChange?.title),"New title being edited");
  assert.equal(await page.locator("solar-irradiance-forecast-card-editor option[value='sensor.cloudprediction_another']").count(),1);
  // Expired/unavailable should replace the graph, never leave the old series.
  await page.evaluate(()=>{
    demoCard.hass={language:"nl",config:{time_zone:"Europe/Amsterdam"},states:{"sensor.cloudprediction_example":{state:"unavailable",attributes:{}}}};
  });
  assert.equal(await svg.count(),0);
  assert.match(await page.locator("solar-irradiance-forecast-card .error").innerText(),/niet beschikbaar/);
  await page.close();
  console.log(mode+": graph, pointer/touch, keyboard, layout and unavailable state passed");
}
try {
  const desktop=await browser.newContext({viewport:{width:1000,height:800}});
  await demo(desktop,"desktop");
  const mobile=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true,deviceScaleFactor:1});
  await demo(mobile,"mobile");
} finally { await browser.close(); }
