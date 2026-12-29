const $=id=>document.getElementById(id),val=id=>$(id).value.trim()
function add(root,tag,value){const n=document.createElement(tag);n.textContent=value;root.append(n);return n}
function failure(e){$('error').textContent=e.message}
async function readJSON(response){
 const unavailable='Service unavailable (HTTP '+response.status+'). Please retry shortly.'
 if(!response.headers.get('content-type')?.includes('application/json'))throw Error(unavailable)
 try{return await response.json()}catch{throw Error(unavailable)}
}
async function request(path,admin=true,body,key){
 const token=session?.token
 if(!token)throw Error('Sign in first.')
 const headers={Authorization:'Bearer '+token}
 if(key)headers['Idempotency-Key']=key
 if(typeof body==='string')headers['Content-Type']='application/json'
 const res=await fetch('/api/'+path,{method:body?'POST':'GET',headers,body,cache:'no-store'})
 if(res.status===401)location.reload()
 if(!res.ok)throw Error(res.status+' · '+(await readJSON(res)).detail)
 return path.endsWith('attachment')?res.blob():readJSON(res)
}
$('domain').onchange=()=>{
 const d=val('domain'),commerce=d==='commerce'
 $('commerce').hidden=!commerce;$('audit').hidden=commerce;$('order').required=commerce
 $('reference').required=$('facts').required=!commerce
 $('facts').placeholder={medical:'bill_inr=1450',engineering:'depth_mm=100',civic:'complete=yes'}[d]||''
}
let submitKey,customerTimer,traceTimer,current,decisionKey
$('intake').oninput=()=>submitKey=null
$('intake').onsubmit=async e=>{
 e.preventDefault();$('send').disabled=true
 try{
 const p={domain:val('domain'),message:val('message')}
 if(p.domain==='commerce')Object.assign(p,{order_id:val('order'),issue:val('issue'),method:val('method'),action:val('action')})
 else{
 p.reference=val('reference');p.facts={}
 for(const line of val('facts').split('\n')){
 const parts=line.split('=').map(x=>x.trim())
 if(parts.length!==2||parts[0] in p.facts)throw Error('Use a unique field=value on each line.')
 p.facts[parts[0]]=parts[1]
 }}
 const form=new FormData();form.set('payload',JSON.stringify(p))
 if($('upload').files.length)form.set('file',$('upload').files[0])
 submitKey??=crypto.randomUUID()
 const {id}=await request('tickets',false,form,submitKey)
 clearInterval(customerTimer)
 const panel=$('conversation');panel.replaceChildren();add(panel,'b',p.message||p.domain);add(panel,'p',id)
 const reply=add(panel,'p','Queued…')
 async function poll(){try{const r=await request('tickets/'+id,false);reply.textContent='Request · '+r.state;if(r.state!=='queued')clearInterval(customerTimer)}catch(e){clearInterval(customerTimer);reply.textContent=e.message}}
 customerTimer=setInterval(poll,2500);poll();orders()
 $('tid').value=id;
 }catch(e){$('conversation').textContent=e.message}finally{$('send').disabled=false}
}
$('queue').onclick=async()=>{try{
 const list=await request('review');$('pending').replaceChildren()
 if(!list.length)add($('pending'),'p','Queue is empty.')
 for(const r of list)add($('pending'),'button',r.domain+' · '+r.id).onclick=()=>{$('tid').value=r.id;watch()}
}catch(e){failure(e)}}
function watch(){
    reason.value = '';
    updateChoices();
    feedback('');
    
 clearInterval(traceTimer)
 const id=val('tid');current=id;decisionKey=null;$('controls').hidden=true;$('error').textContent=''
 async function poll(){
 try{
 const r=await request('tickets/'+encodeURIComponent(id))
 if(current!==id)return
 if(!r.logs)throw Error('Staff access required.')
 const root=$('report');root.replaceChildren()
 add(root,'b',r.domain+' / '+r.state);add(root,'p',id)
 const p=r.packet
 if(p){
 if(p.prediction)add(root,'p',p.prediction.model+' · '+(100*p.prediction.score).toFixed(1)+'% top model score · '+(p.action==='manual'?'No remedy suggested. Follow up manually.':'Suggested remedy only. Verify independently.'))
 add(root,'h3',[p.reference,p.action,p.amount?'₹'+p.amount:null].filter(Boolean).join(' · '))
 add(root,'p',p.reasons.join(' · ')||'Eligible under deterministic rules')
 for(const c of p.claims){
 add(root,'b',c.verification_status+' · '+c.claim)
 for(const ref of c.citations)add(root,'p','['+ref.id+'] '+ref.body)
 }
 if(session.role!=='agent' && Object.keys(p.media).length){
 add(root,'pre',JSON.stringify(p.media,null,2))
 add(root,'button','Download restricted evidence').onclick=async()=>{try{const b=await request('tickets/'+id+'/attachment');const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='evidence.bin';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)}catch(e){failure(e)}}
 }}
 for(const log of r.logs){
 const d=add(root,'details','');add(d,'summary',log.event+' · '+log.latency_ms+' ms · cache '+log.cache)
 add(d,'pre',log.sql_digests.map(x=>x.sql+'\n'+x.digest).join('\n\n'))
 }
 $('controls').hidden=session.role==='agent'||r.state!=='review'
 $('approve').dataset.manual=String(p?.action==='manual')
    if(r.state==='review' && !reason.disabled) updateChoices()
    
 $('approve').textContent=r.domain==='commerce'?'Approve remedy':'Accept audit record'
 if(r.state!=='queued')clearInterval(traceTimer)
 }catch(e){clearInterval(traceTimer);failure(e)}
 }
 traceTimer=setInterval(poll,2500);poll()
}
$('watch').onclick=watch

const decisionFeedbackV1 = document.createElement('p');

decisionFeedbackV1.setAttribute('role','status');
$('controls').after(decisionFeedbackV1);

const reason = $('reason');

reason.prepend(new Option('Choose a finding...', ''));
reason.value = '';

function feedback(message, color = '#006c62') {
    decisionFeedbackV1.textContent = message;
    decisionFeedbackV1.style.color = color;
    decisionFeedbackV1.style.fontWeight = 'bold';
}

function updateChoices() {
    const valid = ['confirmed','exception'].includes(reason.value);

    $('approve').disabled = !valid || $('approve').dataset.manual==='true';

    $('reject').disabled = !['insufficient','conflict']
        .includes(reason.value);

    if (valid && $('approve').dataset.manual==='true') {feedback('No remedy to approve. Follow up manually.');return}
    if (valid) {
        feedback('Approval enabled. Verify evidence before approving.');
    } else if (reason.value) {
        feedback('Rejection enabled.', '#b45309');
    } else {
        feedback('Select a reviewer finding first.');
    }
}

reason.onchange = updateChoices;


for (const name of ['approve','reject']) {

    $(name).onclick = async () => {

        const id = current;
        const approve = name === 'approve';
        const note = reason.value;

        if (!id || id !== val('tid')) {
            return feedback('Inspect the ticket first.', 'red');
        }

        if ($(name).disabled) return;

        if (!confirm(name + ' ticket ' + id + '?')) return;

        $('approve').disabled = true;
        $('reject').disabled = true;
        reason.disabled = true;

        feedback('Processing decision...');

        try {
            decisionKey ??= crypto.randomUUID();

            const result = await request(
                'tickets/' + id + '/decision',
                true,
                JSON.stringify({
                    approve: approve,
                    note: note
                }),
                decisionKey
            );

            if (current !== id) return;

            watch();

            if (result.state === 'closed') {
                feedback('✅ Approval successful. Ticket closed.');
            } else if (result.state === 'rejected') {
                feedback('✅ Ticket rejected successfully.');
            } else if (result.state === 'blocked') {
                feedback('⚠️ Action blocked by business rules.', 'red');
            } else {
                feedback('Server status: ' + result.state);
            }

        } catch (e) {
            if (current === id) {
                updateChoices();
                feedback('❌ ' + e.message, 'red');
            }
        } finally {
            reason.disabled = false;
        }
    };
}



(() => {
  const home = document.querySelector("main");
  const panel = document.createElement("section");
  panel.id = 'ops';panel.hidden=true;
  panel.innerHTML = `
<div class="row"><div><small>COMMERCE · OPERATIONS</small><h1>Complaint overview</h1></div>
<button id="opsConnect">Load dashboard</button></div>
<details><summary>Review lab &nbsp; / &nbsp; Compare models</summary>
<label>Open a local evaluation report<input id="labReport" type="file" accept=".json"></label>
<p id="labScores" role="status">Choose the metrics JSON from the lab. Your browser reads it locally.</p></details>
<div id="bulk"><details><summary>Import merchant orders</summary>
<p>Use verified customer emails. Up to 500 orders per CSV.</p>
<code>order_id,email,product,amount,method,delivered</code>
<input type="file" id="merchantFile" accept=".csv" aria-label="Order CSV">
<div class="row"><button id="validateOrders">Preview orders</button><button id="saveOrders" disabled>Import orders</button></div><p id="merchantNote" role="status"></p></details><p>Upload claim_id, order_id, complaint. Add issue and action for labeled cases. Predictions require review. Payment and customer are looked up by order ID.</p>
<div class="row"><input aria-label="Choose complaints CSV" id="opsFile" type="file" accept=".csv"><button id="opsPreview">Validate CSV</button><button disabled id="opsImport">Import now</button></div></div>
<p id="opsNote" role="status"></p>
<div hidden id="opsData"><div class="row"><select id="opsBuyer" aria-label="Customer"><option value="">All customers</option></select><select id="opsBatch" aria-label="Select batch"></select>
<select id="opsState" aria-label="Filter status"><option value="">All states</option><option>queued</option><option>review</option><option>closed</option><option>blocked</option><option>rejected</option></select></div>
<p id="opsHistory"></p><div id="opsCards"></div><h2>Issue trends</h2><p>Ticket volume by issue · last 7 days vs previous 7 days · based on ticket creation time, including imports</p><div id="opsIssues"></div>
<div class="opsScroll"><table><thead><tr><th>Customer</th><th>Order</th><th>Issue</th><th>Requested</th><th>State</th><th>Result or review reason</th><th>Evidence</th></tr></thead><tbody id="opsRows"></tbody></table></div>
<div class="row"><button id="opsPrev">Previous</button><p id="opsPage"></p><button id="opsNext">Next</button></div></div>`;
  home.before(panel);
  $("labReport").onchange=async event=>{
    const file=event.target.files[0]
    if(!file)return
    try{
      if(file.size>2000000)throw Error()
      const report=JSON.parse(await file.text())
      if(!/^[a-f0-9]{64}$/.test(report.version)||!Number.isSafeInteger(report.test)||report.test<1)throw Error()
      const score=n=>{
        if(!Number.isFinite(n)||n<0||n>1)throw Error()
        return (100*n).toFixed(1)+"%"
      }
      const lines=["Local report · "+report.version.slice(0,8)+" · "+report.test+" low-rating blind examples"]
      for(const task of ["category","aspect_sentiment"]){
        for(const kind of ["word","character"]){
          const m=report[task][kind]
          lines.push((task==="category"?"Category":"Aspect + sentiment")+" · "+(kind==="word"?"Logistic regression":"Linear SVM")+" · Micro F1 "+score(m.micro_f1)+" · Macro F1 "+score(m.macro_f1))
        }
      }
      $("labScores").textContent=lines.join("\n")
    }catch{$("labScores").textContent="Choose a valid Review lab metrics JSON under 2 MB."}
  }
  let timer,
    offset = 0,
    batch = "",
    checked = null,
    revision = 0;
  const note = (s) => ($("opsNote").textContent = s);
  function reset() {
    revision++;
    clearInterval(timer);
    checked = null;
    $("opsImport").disabled = true;
    $("opsData").hidden = true; $("opsBuyer").replaceChildren(); $("opsRows").replaceChildren();
    note("");
    batch = "";
    offset = 0;
  }
  $("opsFile").onchange = () => {
    checked = null;
    $("opsImport").disabled = true;
    note("");
  };
  async function refresh() {
    const mine = ++revision;
    try {
      const params = new URLSearchParams({
        batch,
        buyer:val("opsBuyer"),state: val("opsState"),
        offset,
      });
      const r = await request("operations?" + params);
      if (mine !== revision) return;
      $("opsData").hidden = false;
      const buyers=$("opsBuyer"), id=buyers.value
      buyers.replaceChildren(new Option("All customers",""))
      for(const b of r.profiles)buyers.add(new Option(b.id+" · "+b.city,b.id))
      buyers.value=id
      const info=r.profiles.find(b=>b.id===id)
      $("opsHistory").textContent=info?"Lifetime · "+info.orders+" orders · "+info.remedies+" remedies · ₹"+info.refunds+" refunded · highest risk "+info.risk+"/100":""
      const select = $("opsBatch");
      select.replaceChildren(new Option("All commerce tickets", ""));
      for (const b of r.batches)
        select.add(
          new Option(
            new Date(b.created).toLocaleString("en-IN") +
              " · " +
              b.n +
              " rows · " +
              b.id.slice(0, 8),
            b.id,
          ),
        );
      if (batch && !r.batches.some((b) => b.id === batch))
        select.add(new Option(batch.slice(0, 8), batch));
      select.value = batch;
      const c = r.counts;
      const cards = $("opsCards");
      cards.replaceChildren();
      for (const [k, v] of Object.entries({
        Customers:c.buyers, Total: c.total,
        Queued: c.queued,
        "Needs review": c.review,
        Closed: c.closed,
        Automatic: c.automatic,
        Blocked: c.blocked,
        Rejected: c.rejected,
        Replacements: c.replacements,
        "Mock refunds": "₹" + c.refunded,
      })) {
        const el = add(cards, "div", "");
        add(el, "small", k);
        add(el, "strong", v);
      }
      const chart=$("opsIssues")
      chart.replaceChildren()
      if(!r.issues.length)add(chart,"p","No issues in this selection.")
      for(const {issue,n,recent,previous} of r.issues){
        const item=add(chart,"article","")
        const spike=recent>=5 && recent-previous>=3 && recent>=1.5*previous
        if(spike)item.className="spike"
        add(item,"small",(issue||"Unclassified").toUpperCase()+(spike?" · RISING":""))
        add(item,"strong",recent+" in 7 days")
        const bar=add(item,"progress","")
        bar.max=Math.max(1,c.total)
        bar.value=n
        bar.setAttribute("aria-label","Share of all tickets in selection")
        const delta=recent-previous
        add(item,"p",previous+" previous · "+(delta>0?"+":"")+delta+" change · "+n+" total")
      }
      const rows = $("opsRows");
      rows.replaceChildren();
      for (const t of r.tickets) {
        const tr = add(rows, "tr", "");
        for (const v of [
          t.owner_id,t.order_id,
          t.issue,
          t.requested,
          t.state,
          t.remedy || t.reasons?.join(", ") || "—",
        ])
          add(tr, "td", v);
        add(add(tr, "td", ""), "button", "Inspect").onclick = () => {
          $("tid").value = t.id;
          watch();
          $("report").scrollIntoView({ behavior: "smooth" });
        };
      }
      const total = val("opsState") ? c[val("opsState")] : c.total;
      if (offset && offset >= total) {
        offset = 0;
        return refresh();
      }
      $("opsPage").textContent = total
        ? offset + 1 + "–" + (offset + r.tickets.length) + " of " + total
        : "No matching tickets";
      $("opsPrev").disabled = offset === 0;
      $("opsNext").disabled = offset + 50 >= total;
    } catch (e) {
      if (mine === revision) {
        reset();
        note(e.message);
      }
    }
  }
  function connect() {
    clearInterval(timer);
    refresh();
    timer = setInterval(refresh, 8000);
  }
  $("opsConnect").onclick = connect;
  $("opsPrev").onclick = () => {
    offset = Math.max(0, offset - 50);
    refresh();
  };
  $("opsNext").onclick = () => {
    offset += 50;
    refresh();
  };
  $("opsBuyer").onchange=()=>{offset=0;refresh()}
  $("opsState").onchange = () => {
    offset = 0;
    refresh();
  };
  $("opsBatch").onchange = () => {
    batch = val("opsBatch");
    offset = 0;
    refresh();
  };
  async function upload(preview) {
    const file = $("opsFile").files[0];
    if (!file || file.size > 4000000)
      return note("Choose a UTF-8 CSV up to 4 MB.");
    $("opsPreview").disabled =
      $("opsImport").disabled =
      $("opsFile").disabled =
        true;
    try {
      const hash = Array.from(
        new Uint8Array(
          await crypto.subtle.digest("SHA-256", await file.arrayBuffer()),
        ),
        (x) => x.toString(16).padStart(2, "0"),
      ).join("");
      if (
        !preview &&
        (checked !== hash ||
          !confirm(
            "Queue these complaints? Eligible orders may receive automatic mock refunds or replacements.",
          ))
      )
        return;
      const content = new FormData();
      content.set("file", file);
      const result = await request(
        "operations/import?preview=" + preview,
        true,
        content,
        hash,
      );
      checked = preview && result.new ? hash : null;
      note(
        result.total +
          " valid · " +
          result.new +
          (preview ? " new" : " queued") +
          " · " +
          result.existing +
          " already imported. " +
          (!preview ? "Processing may take a minute or more." : ""),
      );
      if (!preview || !result.new) {
        batch = result.batch;
        offset = 0;
        $("opsBuyer").value=""; $("opsState").value = "";
        connect();
      }
    } catch (e) {
      checked = null;
      note(e.message);
    } finally {
      $("opsPreview").disabled = $("opsFile").disabled = false;
      $("opsImport").disabled = !checked;
    }
  }
  $("opsPreview").onclick = () => upload(true);
  $("opsImport").onclick = () => upload(false);
})();

const staffPage=location.pathname==='/staff'
if(staffPage){
 document.querySelector('.story h2').textContent='Review with context.'
 document.querySelector('.story p').textContent='Compare claims, inspect evidence and follow each decision through the review queue.'
 $('signup').parentElement.hidden=$('keep').hidden=true
 $('headline').textContent='Staff sign in'
 $('intro').textContent='Support, managers and administrators'
 $('emailLabel').textContent='Staff username'
 $('username').placeholder='Enter staff username'
 $('portalSwitch').href='/'
 $('portalSwitch').textContent='← Customer sign in'
}
let session, creating=false, options={}
function switchMode(create){
 creating=create
 $('nameRow').hidden=!create
 $('fullName').required=create
 $('username').type=create?'email':'text'
 $('emailLabel').textContent=create?'Email':'Email or existing username'
 $('forgot').hidden=create||!options.mail
 $('keep').hidden=create
 $('show').checked=false
 $('show').onchange()
 $('signin').setAttribute('aria-pressed',String(!create))
 $('signup').setAttribute('aria-pressed',String(create))
 $('headline').textContent=create?'Create account':'Welcome back'
 $('intro').textContent=create?'Customer signup · Use at least 8 characters.':'Sign in to your ResolveAI workspace.'
 $('repeat').hidden=!create
 $('again').required=create
 $('password').autocomplete=create?'new-password':'current-password'
 $('password').minLength=create?8:1
 $('again').value=$('password').value=$('loginError').textContent=''
 $('enter').textContent=create?'Create account →':'Sign in →'
}
$('signup').onclick=()=>switchMode(true)
$('signin').onclick=()=>switchMode(false)
let view=0,homeData,loading=false
const tabs=[...$('views').children]
tabs.forEach((tab,i)=>tab.onclick=()=>{view=i;renderHome()})
function renderHome(){
 if(!homeData)return
 const root=$('history'),{profile,orders,tickets}=homeData
 root.replaceChildren()
 tabs.forEach((tab,i)=>tab.setAttribute('aria-pressed',String(i===view)))
 $('greeting').textContent='Hello, '+(profile?.display_name||session.name)
 if(view===4){
  if(!profile)return add(root,'p','Legacy account · Contact support to update your name.')
  add(root,'p',profile.email+' · '+(profile.verified?'Verified':'Unverified'))
  const label=add(root,'label','Display name'),field=add(label,'input','')
  field.value=profile.display_name;field.maxLength=100
  add(root,'button','Save name').onclick=async()=>{
   try{const r=await request('customer/profile',false,JSON.stringify({name:field.value}))
    session.name=profile.display_name=r.name
    $('logout').textContent=r.name+' · customer · Sign out'
    renderHome();$('updates').textContent='Profile updated.'
   }catch(e){$('updates').textContent=e.message}
  }
  return
 }
 if(!view){
  if(!orders.length)add(root,'p','No orders yet. Ask your merchant to import your order using your verified email.')
  for(const o of orders){
   const card=add(root,'article','')
   add(card,'b',(o.product||'Order')+' · ₹'+o.amount)
   add(card,'p',o.id+' · '+o.method+' · Delivered '+o.delivered)
   if(o.resolved)add(card,'small','RESOLVED')
   else add(card,'button','Report issue').onclick=()=>{
    $('domain').value='commerce';$('domain').onchange()
    $('order').value=o.id;$('order').onchange()
    $('buyerPanel').scrollIntoView();$('issue').focus()
   }
  }
  return
 }
 const list=tickets.filter(t=>view===1||(t.kind||t.requested)===(view===2?'refund':'replacement'))
 if(!list.length)add(root,'p','No matching requests in your latest 100 complaints.')
 for(const t of list){
  const card=add(root,'article','')
  add(card,'b',[t.order_id||t.domain,t.issue,t.requested].filter(Boolean).join(' · '))
  add(card,'small',t.state.toUpperCase())
  if(t.kind)add(card,'p',t.kind==='refund'?'₹'+t.amount+' recorded in the mock ledger. No funds transferred.':'Replacement recorded. Shipment tracking is unavailable.')
  add(card,'p',new Date(t.created_at).toLocaleString('en-IN')+' · '+t.id)
 }
}
async function orders(){
 if(loading)return
 loading=true
 const menu=$('order')
 try{
  const data=await request('customer/home',false)
  const changed=homeData&&data.tickets.find(t=>!homeData.tickets.some(old=>old.id===t.id&&old.state===t.state))
  if(changed)$('updates').textContent=(changed.order_id||changed.domain)+' · '+changed.state
  const rows=data.orders.filter(o=>!o.resolved),previous=menu.value
  menu.replaceChildren(new Option(rows.length?'Select your order':'No open orders',''))
  for(const row of rows)menu.add(new Option(row.id,row.id))
  if(rows.some(o=>o.id===previous))menu.value=previous
  menu.onchange=()=>{$('method').value=rows.find(x=>x.id===menu.value)?.method||'UPI';submitKey=null}
  homeData=data
  if(view!==4||!$('history').children.length)renderHome()
 }catch(e){$('updates').textContent=e.message}
 finally{loading=false}
}
$('sync').onclick=()=>orders()
let checkedOrderFile
$('merchantFile').onchange=()=>{checkedOrderFile=null;$('saveOrders').disabled=true;$('merchantNote').textContent=''}
async function importOrders(preview){
 const input=$('merchantFile'),file=input.files[0]
 if(!file||(!preview&&file!==checkedOrderFile))return $('merchantNote').textContent='Choose a CSV and preview it first.'
 input.disabled=$('saveOrders').disabled=$('validateOrders').disabled=true
 checkedOrderFile=null
 try{
  const form=new FormData();form.set('file',file)
  const r=await request('merchant/orders?preview='+preview,true,form)
  $('merchantNote').textContent=r.new+(preview?' ready':' imported')+' · '+r.existing+' already on file'
  if(preview&&r.new)checkedOrderFile=file
  if(!preview)$('opsConnect').click()
 }catch(e){$('merchantNote').textContent=e.message}
 finally{input.disabled=$('validateOrders').disabled=false;$('saveOrders').disabled=!checkedOrderFile}
}
$('validateOrders').onclick=()=>importOrders(true)
$('saveOrders').onclick=()=>importOrders(false)
function dashboard(data){
 session=data
 $('verifyEmail').hidden=!(options.mail && session.unverified)
  $('landing').hidden=true
  if(session.role==='customer'){$('hub').hidden=false;orders();setInterval(()=>{if(!document.hidden)orders()},20000)}
  const buyer=session.role==='customer'
  $('welcome').hidden=true
  $('logout').hidden=false
  $('logout').textContent=session.name+' · '+session.role+' · Sign out'
  $('ops').hidden=buyer
  $('bulk').hidden=session.role==='agent'
  $('buyerPanel').hidden=!buyer
  $('staffPanel').hidden=buyer
  document.querySelector('main').hidden=false
  setTimeout(()=>location.reload(),session.expires_in*1000)
  if(!buyer)$('opsConnect').click()
}
async function post(path,body={}){
 const headers={'Content-Type':'application/json','X-Resolve':'1'}
 if(session)headers.Authorization='Bearer '+session.token
 const r=await fetch('/api/auth/'+path,{method:'POST',headers,body:JSON.stringify(body)})
 const data=await readJSON(r)
 if(!r.ok)throw Error(r.status===429?'Too many attempts. Try again shortly.':r.status===422?'Check your name, email and password length.':data.detail||'Please try again.')
 return data
}
$('show').onchange=()=>{$('password').type=$('again').type=$('show').checked?'text':'password'}
$('verifyEmail').onclick=async()=>{
 try{await post('mail/verify');$('verifyEmail').textContent='Check your inbox for a verification link'}
 catch(e){$('verifyEmail').textContent=e.message}
}
$('forgot').onclick=async()=>{
 if(!val('username').includes('@'))return $('loginError').textContent='Enter your email address above first.'
 try{await post('mail/reset',{email:val('username')});$('intro').textContent='If registered, check your inbox for a reset link.'}
 catch(e){$('loginError').textContent=e.message}
}
let resetCode
$('login').onsubmit=async e=>{
 e.preventDefault()
 $('enter').disabled=$('signup').disabled=$('signin').disabled=true
 $('loginError').textContent=''
 try{
 const password=$('password').value
 const email=val('username')
 if(creating && !resetCode && !val('fullName'))throw Error('Enter your full name.')
 if(creating && Array.from(password).length<8)throw Error('Use at least 8 characters.')
 if(creating && $('again').value!==password)throw Error('Passwords do not match.')
 if(resetCode){
  await post('finish/reset',{code:resetCode,password})
  location.reload()
  return
 }
 dashboard(await post(creating?'signup':'login',creating?{email,full_name:val('fullName'),password}:{username:email,password,portal:staffPage?'staff':'customer',remember:$('remember').checked}))
 }catch(err){$('loginError').textContent=err.message}
 finally{$('signup').disabled=$('signin').disabled=$('enter').disabled=false;$('again').value=$('password').value=''}
}
async function boot(){
 const hash=location.hash.slice(1)
 if(hash)history.replaceState(null,'','/')
 try{
 const response=await fetch('/api/auth/options')
 options=await readJSON(response)
 if(!response.ok)throw Error('Sign-in service unavailable. Please retry shortly.')
 $('google').hidden=staffPage||!options.google
 $('forgot').hidden=staffPage||!options.mail
 if(!staffPage&&hash.startsWith('reset=')){
  resetCode=hash.slice(6)
  switchMode(true)
  for(const id of ['fullName','username']){$(id).required=false;$(id).parentElement.hidden=true}
  $('signup').parentElement.hidden=$('google').hidden=true
  $('headline').textContent=$('enter').textContent='Reset password'
  return
 }
 if(hash==='google-error')throw Error('Google sign-in failed. If you registered with email, use your password.')
 if(hash.startsWith('verify=')){await post('finish/verify',{code:hash.slice(7)});$('intro').textContent='Email verified.'}
 const restored=await post('restore').catch(()=>null)
 if(restored&&!session&&staffPage===(restored.role!=='customer'))dashboard(restored)
 }catch(e){$('loginError').textContent=e.message}
}
boot()
$('logout').onclick=async()=>{
 document.body.replaceChildren()
 try{const r=await fetch('/api/auth/logout',{method:'POST',headers:{Authorization:'Bearer '+session.token},signal:AbortSignal.timeout(3000)});if(!r.ok&&r.status!==401)throw Error();session=null;location.reload()}
 catch{document.body.textContent='Sign-out failed. Please reload and retry.'}
}
