// Shipped page script. Inject recorded fields, track all calls, read local export bytes.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const {recorded,plan,example}=JSON.parse(fs.readFileSync(0,'utf8'));
const html=fs.readFileSync('static/index.html','utf8');
const elements=new Map(),saved=[],calls=[];
const pick=selector=>{
 if(!elements.has(selector))elements.set(selector,{innerHTML:'',isConnected:true,focus(){},setAttribute(){},
  click(){},getContext:()=>null,scrollIntoView(){},textContent:''});
 return elements.get(selector);
};
let payload=plan;
const ctx={document:{querySelector:pick,querySelectorAll:()=>[],createElement:pick,addEventListener(){}},
 location:{hash:'',search:''},window:{addEventListener(){}},TextEncoder,URLSearchParams,AbortController,
 Blob,URL:{createObjectURL(blob){saved.push(blob);return 'blob:test'},revokeObjectURL(){}},
 setTimeout:(f,ms)=>setTimeout(f,ms).unref(),clearTimeout,
 fetch:async(path,init)=>{calls.push([path,JSON.parse(init.body)]);return {ok:true,json:async()=>payload}}};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],ctx);
const click=button=>pick('#plan-content').onclick({target:{closest:()=>button}});
const button=(id,dataset={})=>({id,dataset,hasAttribute:k=>k==='data-keep'&&'keep' in dataset});
async function run(){
 const d={...recorded,address:'SyntheticAddressForTests',quote_enabled:true,
  review:{...recorded.review,tokens:[]},snapshot:{id:'TestOnly0123456789abcd'}};
 const {mint}=d.holdings[0];
 ctx.bindPlan(d);
 payload={...plan,snapshot_sha256:'bad'};
 await pick('#build-plan').onclick();
 assert.match(pick('#plan-status').textContent,/unknown/);
 assert.equal(pick('#plan-content').innerHTML,'');
 payload=plan;
 await Promise.all([pick('#build-plan').onclick(),pick('#build-plan').onclick()]);
 assert.equal(calls.length,2);
 assert.match(pick('#plan-content').innerHTML,/Inspect flags · blocked/);
 await click(button('export-plan'));
 payload=recorded.quote;
 await click(button('check',{check:'0'}));
 await click(button('export-plan'));
 await click(button('keep',{keep:'0'}));
 await click(button('export-plan'));
 const [first,second,third]=await Promise.all(saved.map(async b=>JSON.parse(await b.text())));
 assert.equal(first.totals.indicative_usdc,null);
 assert.equal(first.rows[0].quote_status,'unchecked');
 assert.equal(second.totals.indicative_usdc,'1.236012');
 assert.equal(second.totals.filtered_usdc,null);
 assert.equal(second.rows[0].risk_gate,'blocked');
 assert.equal(second.rows[0].quote_time,recorded.quote.quoted_at);
 assert.equal(second.rows[0].amount_atomic,'10528');
 assert.equal(third.rows[0].action,'keep');
 assert.equal(third.totals.indicative_usdc,null);
 for(const data of [first,second,third]){
  assert.equal(data.trade_authorized,false);
  assert.deepEqual([data.signatures,data.broadcasts,data.transactions_built],[0,0,0]);
  assert.ok(!JSON.stringify(data).includes(d.address)&&!JSON.stringify(data).includes(d.snapshot.id));
 }
 assert.deepEqual(calls.map(a=>a[0]),['/api/cleanup-plan','/api/cleanup-plan','/api/quote']);
 assert.deepEqual(calls[2][1],{snapshot_id:d.snapshot.id,mint});
 const eligible=plan.rows.map(r=>({...r,risk_gate:'review_only'}));
 const yes=ctx.dryRun(d,eligible,new Map([[mint,recorded.quote]]),new Set());
 assert.equal(yes.totals.filtered_usdc,'1.236012');
 for(const [q,code] of [[{status:'unknown'},'unknown'],[{status:'unknown',code:'no_route'},'no_route']]){
  const no=ctx.dryRun(d,eligible,new Map([[mint,q]]),new Set());
  assert.equal(no.rows[0].quote_status,code);assert.equal(no.totals.filtered_usdc,null);
 }
 const sample=ctx.dryRun(example,example.cleanup_plan.rows,new Map(),new Set());
 assert.equal(sample.report,'synthetic');assert.equal(sample.totals.indicative_usdc,null);
 assert.doesNotMatch(ctx.cleanupSection({...d,holdings:[]}),/id="build-plan"/);
 assert.match(ctx.cleanupSection({...d,review:{balances_available:false}}),/Balances unavailable/);

 // Shorten to two recorded transactions. This is a selected slice, never a week total.
 const swaps=recorded.selected_swaps,through=swaps[1].from_mint;
 const report={...d,swaps,metrics:{swap_count:{value:2}},transfers:[],checkups:[],smaller_tokens_bought:0,
  review:{...d.review,omitted_transfers:[],transactions:[{tx_hash:swaps[0].tx_hash,legs:[0]},
   {tx_hash:swaps[1].tx_hash,legs:[1,2,3]}],
   tokens:[{mint:through,symbol:'TSLAx',received_legs:1,holding_reasons:[],appearances:[{group:1,both_sides:true,received:1}],
    balance:{status:'not_returned',matches:0}}]}};
 const get=(r,k)=>ctx.storyCards(r,ctx.periods(r)).find(c=>c.kind===k);
 const trans=get(report,'transit');
 assert.equal(trans.group,1);assert.equal(trans.value,'3');assert.match(trans.detail,/TSLAx/);
 assert.equal(get(report,'routes').value,'1');
 assert.match(ctx.storyUrl(report,trans,-1),/story=transit/);
 assert.ok(!get({...report,holdings:[{mint:through}]},'transit'));
 assert.ok(!get({...report,review:{...report.review,balances_available:false}},'transit'));
 const bad=structuredClone(report);bad.swaps[2].tx_hash=null;
 assert.ok(!get(bad,'routes'));assert.ok(!get(bad,'transit'));
 const width=390;
 assert.ok(width<=640&&width<=810);
 assert.match(html,/@media\W*max-width:810px\W+\.plan-row\{grid-template-columns:minmax\(0,1fr\) minmax\(0,1fr\)/);
 assert.match(html,/\.week-path\{display:grid;grid-template-columns:repeat\(3,minmax\(0,1fr\)\)/);
 assert.match(html,/\.dry-tools \.ghost\{width:100%\}/);
 assert.ok((width-32-12)/3>110);
 console.log('Recorded ANT gate + local export readback · no wallet or writes · 390px CSS contract');
}
run().catch(error=>{console.error(error);process.exitCode=1});
