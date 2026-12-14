// Offline only. Execute the actual page script with small DOM, storage and canvas doubles.
'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {report, demo, csv} = JSON.parse(fs.readFileSync(0, 'utf8'));
const html = fs.readFileSync('static/index.html', 'utf8');
const script = html.split('<script>')[1].split('</script>')[0];
const mint = report.holdings[0].mint;
const other = report.holdings[1].mint;
const snapshot = {id:'TestOnly0123456789abcd', saved_at:'2026-12-11T06:02:03Z',
                  expires_at:'2099-12-18T06:02:03Z'};
const local = new Map();
const store = {getItem:k=>local.get(k), setItem:(k,v)=>local.set(k,v), removeItem:k=>local.delete(k)};

function page(search=''){
  const elements = new Map(), drawn = [], requests = [], copied = [], navigation = [];
  const brush = new Proxy({fillText:text=>drawn.push(text),measureText:text=>({width:text.length*10})},
                          {get:(o,k)=>o[k]||(()=>{})});
  function el(id){
    if(!elements.has(id))elements.set(id,{
      isConnected:true, open:false, textContent:'', innerHTML:'', hidden:false, dataset:{},
      getContext:()=>brush, setAttribute(name,value){this[name]=value},getAttribute(name){return this[name]},
      focus(){document.activeElement=this}, scrollIntoView(){}, remove(){}, append(){},
      showModal(){this.open=true}, setSelectionRange(a,b){this.selection=[a,b]}
    });
    return elements.get(id);
  }
  const document = {querySelector:el,querySelectorAll:()=>[],createElement:el,
    getElementById:id=>el('#'+id),addEventListener(){},activeElement:el('#copy')};
  const api = {
    document, localStorage:store, URLSearchParams, AbortController, Path2D:class {},
    setTimeout:(fn,ms)=>setTimeout(fn,ms).unref(),clearTimeout,setInterval,clearInterval,window:{addEventListener(){},scrollTo(){}},
    location:{search,hash:'',origin:'https://synthetic.invalid'},
    history:{replaceState:(_,__,url)=>navigation.push(url),pushState:(_,__,url)=>navigation.push(url)},
    navigator:{clipboard:{writeText:async text=>copied.push(text)}},
    async fetch(path,options){
      requests.push([path,options]);
      return {ok:true,json:async()=>snapshot};
    }
  };
  vm.runInNewContext(script,api);
  return {api,el,drawn,requests,copied,navigation};
}

async function main(){
  const {api,el,drawn,requests,copied,navigation}=page();
  const days=api.periods(report), first=report.review.tokens.find(t=>t.mint===mint);
  assert.match(report.attribution,/SYNTHETIC/);
  assert.match(html,/30-second task/);
  assert.match(html,/#examples\{order:1[^}]*\}\s*#book\{order:2/);
  const pick=api.exampleGroup(report,days);
  assert.equal(pick.flagged,true);
  assert.equal(pick.n,3);
  assert.equal(pick.m,mint);
  assert.ok(api.activity(report,pick.period).includes('#token-'+mint));
  assert.match(api.guide(report,days),/one swap · 3 legs/);
  assert.match(api.guide(demo,api.periods(demo)),/one swap · 1 leg</);
  assert.doesNotMatch(api.guide({...report,review:{transactions:[],tokens:[]}},days),/3 legs/);
  const card=el('#token-'+mint), group=el('group'), focus=el('focus');
  card.querySelector=selector=>selector==='[data-transaction="0"]'?group:null;
  group.querySelector=()=>focus;
  api.showGroup({preventDefault(){}},{hash:'#token-'+mint},0);
  assert.ok(card.open&&group.open);
  assert.equal(api.document.activeElement,focus);
  assert.deepEqual(navigation,['#token-'+mint]);
  assert.match(api.groupCard(report,first),/1 swap · 3 legs/);
  assert.equal(api.groupCard(report,first).match(/class="leg"/g).length,3);

  for(const tier of ['headsup','caution','unknown','typical',null]){
    const d={...report,checkups:tier?[{...report.checkups[0],tier}]:[]};
    const body=api.groupCard(d,{...first,check_tier:tier});
    assert.ok(body.includes('https://solscan.io/token/'+mint));
    assert.ok(body.includes('https://solscan.io/tx/tx1'));
    assert.ok(body.includes('/?q='+mint+'&amp;auto=1'));
    assert.match(body,/reserves are not a quote/);
    assert.match(body,/USDC quote unknown/);
    assert.doesNotMatch(body,/data-quote=/);
  }
  const values=api.exitFacts(report.checkups[0],report.holdings[0]);
  assert.match(values,/Holding value<b>\$11/);
  assert.match(values,/78%/);
  assert.match(values,/balance response separately reported/);
  assert.equal((api.exitFacts(null,null).match(/Unknown/g)||[]).length,3);
  assert.match(api.exitFacts(null,{total_reserve_in_usd:0}),/reserves<b>\$0/);
  for(const h of report.holdings){
    const body=api.holdingRow(report,h);
    assert.match(body,/exit-grid/);
    assert.ok(body.includes('#token-'+h.mint));
    assert.ok(body.includes('/?q='+h.mint+'&amp;auto=1'));
    assert.ok(body.includes('https://solscan.io/token/'+h.mint));
    assert.match(body,/Solscan transaction/);
  }
  assert.match(api.mintActions({...report,swaps:[],transfers:[]},other),/solscan.io\/tx\/missing/);
  assert.match(api.mintActions(report,'unknown'),/No related signature/);
  assert.doesNotMatch(api.mintActions(report,null),/href=/);
  assert.doesNotMatch(api.mintActions(demo,mint),/href=/);
  assert.ok(!api.sourceRow('Balance',{endpoint:'/onchain/wallets/'+report.address+'/balances'}).includes(report.address));
  assert.deepEqual(Array.from(api.validateCsv(report,csv,first)),[2,3,4,5,6]);
  assert.throws(()=>api.validateCsv(report,csv.replace('tx1','tx2'),first),/mismatch/);

  assert.equal(api.reviewMark(report,mint,'viewed'),'viewed');
  const next=page().api;
  assert.equal(next.reviewMark(report,mint),'viewed');
  assert.equal(next.reviewMark(report,other),'');
  assert.equal(next.reviewMark({...report,address:'another'},mint),'');
  assert.equal(next.reviewMark(report,mint,'ignored'),'ignored');
  assert.equal(api.reviewMark(report,mint),'ignored');
  assert.equal(api.reviewMark(report,mint,''),'');
  assert.equal(local.size,0);
  const marks=page(), view=marks.el('view'), ignore=marks.el('ignore');
  view.dataset.mark='viewed';
  ignore.dataset.mark='ignored';
  const marked={id:'token-'+mint, querySelector:marks.el, querySelectorAll:()=>[view,ignore]};
  marks.api.document.querySelectorAll=()=>[marked];
  marks.api.bindMarks(report);
  view.onclick();
  assert.equal(view.textContent,'Viewed · Undo');
  assert.equal(api.reviewMark(report,mint),'viewed');
  ignore.onclick();
  marks.api.bindMarks(report);
  assert.equal(marks.el('.mark').textContent,'Ignored');
  assert.equal(view.getAttribute('aria-pressed'),'false');
  ignore.onclick();
  assert.equal(local.size,0);
  marks.api.localStorage={setItem(){throw Error('Denied')}};
  view.onclick();
  assert.match(marks.el('.mark-status').textContent,/unavailable/);
  assert.equal(marks.el('.mark').textContent,'');

  const frozen={...report,snapshot,smaller_tokens_bought:17};
  const summary=api.summaryText(frozen,days[pick.period.i]);
  assert.equal(api.paintCard(el('#share-card'),frozen,days,pick.period.i),true);
  for(const text of [summary,drawn.join(' ')]){
    for(const phrase of ['2 of 17 smaller tokens checked','Not live','2026-12-11 06:00:00 UTC',
                         '2026-12-11 06:02:03 UTC','CoinGecko','J8DF…TLxs','more than once']){
      assert.ok(text.includes(phrase),phrase);
    }
    assert.ok(!text.includes(report.address));
  }
  assert.match(api.summaryText(demo),/SYNTHETIC SAMPLE/);
  assert.match(api.summaryText(demo),/0 of 1 smaller token checked/);
  assert.ok(!api.exportsSection(frozen).includes(report.address));
  assert.match(api.hero(frozen),/Saved snapshot · Not live/);
  assert.match(api.privacy(report),/full public wallet address.*complete records CSV.*7 days.*Anyone with the link/);

  const live={...report};
  api.bindShare(live,days,()=>-1);
  assert.equal(requests.length,0);
  const button=el('#copy');
  assert.match(button.textContent,/Save snapshot/);
  await button.onclick({currentTarget:button});
  assert.equal(requests.length,1);
  const [path,options]=requests[0];
  assert.equal(path,'/api/snapshots');
  assert.equal(options.method,'POST');
  assert.deepEqual(JSON.parse(options.body),{address:report.address,snapshot_sha256:report.snapshot_sha256});
  assert.equal(copied[0],'https://synthetic.invalid/?snapshot='+snapshot.id);
  assert.equal(navigation.at(-1),'/?snapshot='+snapshot.id);
  assert.match(el('#snapshot-notice').innerHTML,/Not live/);
  await button.onclick({currentTarget:button});
  assert.equal(requests.length,1);
  assert.equal(copied[0],copied[1]);
  api.navigator.clipboard.writeText=async()=>{throw Error('Denied')};
  el('#share-modal').open=true;
  await el('#summary-copy').onclick();
  const fallback=el('#share-fallback');
  assert.equal(api.document.activeElement,fallback);
  assert.deepEqual(fallback.selection,[0,fallback.value.length]);
  assert.match(fallback.value,/Not live/);

  const fail=page();
  fail.api.fetch=async()=>({ok:false,status:503,json:async()=>({error:'Storage unavailable'})});
  fail.api.bindShare(report,days,()=>-1);
  const save=fail.el('#copy');
  await save.onclick({currentTarget:save});
  assert.match(fail.el('#save-status').textContent,/No link copied.*Storage unavailable/);
  assert.equal(fail.copied.length,0);
  assert.equal(save.disabled,false);
  fail.api.fetch=async()=>({ok:false,status:409,json:async()=>({error:'No longer in cache'})});
  await save.onclick({currentTarget:save});
  assert.match(fail.el('#save-status').textContent,/No longer in cache/);
  assert.equal(fail.el('a').textContent,'Reload rolling week');
  assert.equal(fail.copied.length,0);

  const read=page();
  let route;
  read.api.fetch=async path=>{
    route=path;
    return {ok:true,headers:{get:()=> 'text/csv'},text:async()=>csv};
  };
  let content;
  read.api.download=value=>{content=value};
  await read.api.downloadCsv(frozen,read.el('#csv'));
  assert.equal(route,'/api/snapshots/'+snapshot.id+'.csv');
  assert.equal(content,csv);
  assert.match(read.el('#csv-info').textContent,/6 records/);
  const reopened=page();
  reopened.api.fetch=async path=>{
    assert.equal(path,'/api/snapshots/'+snapshot.id);
    return {ok:true,json:async()=>frozen};
  };
  await reopened.api.load('',false,'',snapshot.id);
  assert.match(reopened.el('#report').innerHTML,/Saved snapshot · Not live/);
  assert.ok(!reopened.el('#report').innerHTML.includes(report.address));
  assert.equal(reopened.el('#copy').textContent,'Copy snapshot link');
  assert.equal(reopened.navigation.at(-1),'/?snapshot='+snapshot.id);
  const sample=page();
  sample.api.fetch=async()=>({ok:true,json:async()=>demo});
  await sample.api.load('',true);
  assert.match(sample.el('#report').innerHTML,/SYNTHETIC SAMPLE/);
  assert.equal(sample.el('#copy').textContent,'Copy sample link');
  await sample.el('#copy').onclick({currentTarget:sample.el('#copy')});
  assert.deepEqual(sample.copied,['https://synthetic.invalid/?demo=1']);
  const expired=page();
  expired.api.fetch=async path=>{
    route=path;
    return {ok:false,status:404,json:async()=>({error:'Snapshot not found or expired'})};
  };
  await expired.api.load('',false,'',snapshot.id);
  assert.equal(route,'/api/snapshots/'+snapshot.id);
  assert.match(expired.el('#msg').innerHTML,/expired/);
  const malformed=page('?snapshot=&wallet='+report.address);
  assert.equal(malformed.requests.length,0);
  assert.match(malformed.el('#msg').textContent,/invalid/);
  const old=page('?a='+report.address);
  assert.equal(old.requests[0][0],'/api/week?address='+report.address);
  assert.equal(page('?fixture=1').requests[0][0],'/api/demo');

  const eligible={...frozen,quote_enabled:true};
  assert.match(api.quotePanel(eligible,report.holdings[0]),/Check read-only quote/);
  assert.match(api.quotePanel(eligible,report.holdings[1]),/atomic amount or decimals missing/);
  assert.doesNotMatch(api.quotePanel(eligible,{...report.holdings[0],amount_atomic:1000}),/data-quote/);
  const quote=page(), out=quote.el('result');
  const btn={dataset:{quote:mint},isConnected:true,parentElement:{querySelector:()=>out}};
  const attempts=[];
  quote.api.fetch=async(path,options)=>{
    attempts.push([path,JSON.parse(options.body)]);
    return {ok:true,json:async()=>({status:'ok',mint,input_units:'9007199254.740993',
      output_usdc:'12.340056',quoted_at:snapshot.saved_at})};
  };
  await Promise.all([quote.api.requestQuote(eligible,btn),quote.api.requestQuote(eligible,btn)]);
  assert.deepEqual(attempts,[['/api/quote',{mint,snapshot_id:snapshot.id}]]);
  assert.match(out.textContent,/9007199254.740993 units → 12.340056 USDC/);
  assert.doesNotMatch(out.textContent,/impact/i);
  quote.api.fetch=async()=>({ok:true,json:async()=>({status:'unknown',reason:'No route'})});
  await quote.api.requestQuote(eligible,btn);
  assert.match(out.textContent,/unknown.*No route/);
  assert.doesNotMatch(out.textContent,/12.340056/);
  assert.equal(btn.disabled,false);
  console.log('UI checks passed · synthetic DOM, canvas text and storage doubles');
}
main().catch(err=>{console.error(err);process.exitCode=1});
