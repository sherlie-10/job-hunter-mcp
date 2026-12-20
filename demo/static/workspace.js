"use strict";
// Only on-device data. No network APIs, cookies, credentials or server-side writes.
const KEY = "job-hunter-workspace-v1";
const TRACKS = ["ai_engineer", "ai_test_engineer", "operations"];
const STATUSES = ["shortlisted", "applied", "interview", "offer", "rejected", "skipped"];
const $ = id => document.getElementById(id);
const text = (value, max=200) => String(value ?? "").slice(0,max);
const blank = () => ({name:"", profiles:{}, jobs:[], hide:false, draft:null});
function safeURL(value) {
  try { const u = new URL(value); return u.protocol === "https:" && !u.username && !u.password ? u.href : ""; }
  catch { return ""; }
}
function skills(value) { return [...new Set(text(value,3000).split(/[,;\n]/).map(x=>x.trim().toLowerCase()).filter(Boolean))].slice(0,80); }
function matchSkills(job, profile) {
  const jd = (job.title+" "+(job.description||"")).toLowerCase();
  const list = skills(profile?.skills);
  const matched = list.filter(skill=>new RegExp("(^|[^a-z0-9_])"+skill.replace(/[.*+?^$\x7b\x7d()|[\]\\]/g,"\\$&")+"($|[^a-z0-9_])","i").test(jd));
  return {matched, missing:list.filter(s=>!matched.includes(s)), score:list.length?Math.round(100*matched.length/list.length):null};
}
function cleanJob(j) {
  if (!j || typeof j !== "object" || !safeURL(j.url) || !j.title || !j.company) return null;
  return {uid:text(j.uid||safeURL(j.url),1500), title:text(j.title), company:text(j.company), location:text(j.location),
    url:safeURL(j.url), track_id:TRACKS.includes(j.track_id)?j.track_id:TRACKS[0], description:text(j.description,16000),
    recruiter:text(j.recruiter,254), status:STATUSES.includes(j.status)?j.status:"shortlisted",
    notes:text(j.notes,2000), followup:/^\d{4}-\d{2}-\d{2}$/.test(j.followup||"")?j.followup:""};
}
function cleanState(raw) {
  const s=blank(); if(!raw||typeof raw!=="object") return s;
  s.name=text(raw.name,100); s.hide=raw.hide===true;
  for(const k of TRACKS) {let p=raw.profiles?.[k]; if(p) s.profiles[k]={cv:text(p.cv),skills:text(p.skills,3000),summary:text(p.summary,1400)};}
  if(Array.isArray(raw.jobs)) s.jobs=raw.jobs.slice(0,500).map(cleanJob).filter(Boolean);
  if(raw.draft&&typeof raw.draft==="object") s.draft={to:text(raw.draft.to,254),cv:text(raw.draft.cv),subject:text(raw.draft.subject,250),body:text(raw.draft.body,6000)};
  return s;
}
let state=blank();
try { state=cleanState(JSON.parse(localStorage.getItem(KEY)||"null")); } catch { /* Browser storage may be blocked. */ }
function message(msg) { $("workspace-message").textContent=msg; }
function persist() { try {localStorage.setItem(KEY,JSON.stringify(state));return true;}catch{message("Browser storage unavailable or full. Export a backup before closing.");return false;} }
function same(a,b) { return a.uid===b.uid || a.url===b.url || (a.title.toLowerCase()===b.title.toLowerCase() && a.company.toLowerCase()===b.company.toLowerCase() && a.location.toLowerCase()===b.location.toLowerCase()); }
function profileFor(j) {return state.profiles[j.track_id];}
function fitText(j) {const p=profileFor(j);const fit=matchSkills(j,p);return fit.score===null?"Configure your CV skills to calculate fit.":`${fit.score}% of your listed skills found · CV: ${p.cv||"No filename"} · Matched: ${fit.matched.join(", ")||"none"} · Not found: ${fit.missing.join(", ")||"none"}`;}
function el(tag, label, cls) {const n=document.createElement(tag);if(label!==undefined)n.textContent=label;if(cls)n.className=cls;return n;}
function button(label, action) {const b=el("button",label,"secondary");b.type="button";b.addEventListener("click",action);return b;}
function labelField(label, field) {const l=el("label",label);l.append(field);return l;}
function addJob(raw) {
  const j=cleanJob(raw);if(!j){message("Enter a valid HTTPS job URL, title and company.");return false;}
  if(state.jobs.some(x=>same(x,j))){message("This opportunity is already in your tracker.");return false;}
  if(state.jobs.length>=500){message("Tracker limit reached. Export a backup and remove old entries.");return false;}
  state.jobs.push(j);if(persist())message("Saved to your tracker.");render();return true;
}
function dateToday(){const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");}
function render(){
  const tracker=$("tracker-list"), follow=$("followup-list");tracker.replaceChildren();follow.replaceChildren();
  $("tracker-count").textContent="("+state.jobs.length+")";
  if(!state.jobs.length)tracker.append(el("p","No saved opportunities yet.","muted"));
  for(const j of state.jobs){
    const card=el("article",undefined,"tracker-card");
    const a=el("a",j.title+" · "+j.company);a.href=j.url;a.target="_blank";a.rel="noopener noreferrer";const heading=el("h3");heading.append(a);card.append(heading);
    card.append(el("p",fitText(j),"personal-fit"));
    const status=el("select");for(const v of STATUSES){const o=el("option",v);o.value=v;status.append(o);}status.value=j.status;
    const notes=el("textarea");notes.rows=2;notes.maxLength=2000;notes.value=j.notes;
    const due=el("input");due.type="date";due.value=j.followup;
    card.append(labelField("Status",status),labelField("Notes",notes),labelField("Follow-up date",due));
    card.append(button("Save changes",()=>{j.status=status.value;j.notes=notes.value;j.followup=due.value;persist();render();}),button("Preview email",()=>draft(j)),button("Remove",()=>{if(confirm("Remove this saved opportunity?")){state.jobs=state.jobs.filter(x=>x!==j);persist();render();}}));
    tracker.append(card);
  }
  const due=state.jobs.filter(j=>j.followup&&!["rejected","offer","skipped"].includes(j.status)).sort((a,b)=>a.followup.localeCompare(b.followup));
  if(!due.length)follow.append(el("p","No scheduled follow-ups.","muted"));
  for(const j of due)follow.append(el("p",j.followup+" · "+(j.followup<dateToday()?"Overdue":j.followup===dateToday()?"Due today":"Upcoming")+" · "+j.title+" at "+j.company));
  for(const card of document.querySelectorAll("[data-job]")){
    const j=JSON.parse(card.dataset.job);card.querySelector(".personal-fit").textContent=fitText(j);
    const existing=state.jobs.find(x=>same(x,j));const save=card.querySelector(".save-job");
    if(save){save.disabled=!!existing;save.textContent=existing?"Saved · "+existing.status:"Save to tracker";}
    card.hidden=!!(state.hide&&existing&&["applied","interview","offer","rejected","skipped"].includes(existing.status));
  }
}
function loadProfile(){const p=state.profiles[$("profile-track").value]||{};$("profile-cv").value=p.cv||"";$("profile-skills").value=p.skills||"";$("profile-summary").value=p.summary||"";}
function draft(j){
  const p=profileFor(j)||{},fit=matchSkills(j,p);$("draft-to").value=j.recruiter||"";$("draft-cv").value=p.cv||"Choose the relevant CV";
  $("draft-subject").value="Application: "+j.title+(state.name?" — "+state.name:"");
  $("draft-body").value="Hello Hiring Team,\n\nI am writing to express my interest in the "+j.title+" role at "+j.company+". "+(p.summary||"")+(fit.matched.length?" My relevant skills include "+fit.matched.slice(0,5).join(", ")+".":"")+"\n\nI would welcome the opportunity to discuss my suitability for the role. Thank you for your time.\n\nBest regards,\n"+(state.name||"");
  $("draft-notice").textContent=j.recruiter?"Possible recruitment email from the posting; verify before use.":"No confirmed recruiter email; check the original career posting.";
  $("draft").scrollIntoView();
}
function draftValues(){return {to:$("draft-to").value,cv:$("draft-cv").value,subject:$("draft-subject").value,body:$("draft-body").value};}
function companyMatches(row,q,category,coverage,letter,city=""){
  return (!q||row.company.toLowerCase().includes(q.toLowerCase()))&&(!category||row.category===category)&&(!coverage||row.coverage===coverage)&&(!letter||row.letter===letter)&&(!city||(row.cities||"").split(",").map(x=>x.trim()).includes(city));
}
function init(){
  $("profile-name").value=state.name;loadProfile();$("hide-handled").checked=state.hide;
  $("profile-track").addEventListener("change",loadProfile);
  $("extract-cv").addEventListener("click",()=>{
    const raw=$("cv-text").value;if(!raw.trim()){message("Paste CV text first.");return;}
    const vocabulary="Python, SQL, Java, JavaScript, TypeScript, C++, Git, Linux, REST API, API, Postman, RAG, LLM, LangChain, LangGraph, machine learning, deep learning, NLP, vector database, embeddings, prompt engineering, RAGAS, LLM evaluation, Docker, Kubernetes, Flask, FastAPI, pandas, numpy, PyTorch, TensorFlow, AWS, Azure, GCP, React, Excel, operations, claims, reporting, compliance, documentation, process, quality, API testing, regression testing, test automation, test cases, Selenium";
    const extracted=matchSkills({title:"",description:raw},{skills:vocabulary}).matched;
    $("profile-skills").value=[...new Set([...skills($("profile-skills").value),...extracted])].join(", ");
    $("cv-text").value="";message("Detected "+extracted.length+" known skills. Verify and edit the list before saving.");
  });
  $("save-profile").addEventListener("click",()=>{state.name=$("profile-name").value;state.profiles[$("profile-track").value]={cv:$("profile-cv").value,skills:$("profile-skills").value,summary:$("profile-summary").value};if(persist())message("CV profile saved on this device.");render();});
  $("clear-private").addEventListener("click",()=>{if(confirm("Delete all CV profiles, drafts and tracked jobs stored on this device?")){state=blank();try{localStorage.removeItem(KEY);}catch{}$("profile-name").value="";$("cv-text").value="";$("draft-attachment").value="";loadProfile();$("hide-handled").checked=false;for(const id of ["draft-to","draft-cv","draft-subject","draft-body"])$(id).value="";render();message("Local data cleared.");}});
  $("hide-handled").addEventListener("change",()=>{state.hide=$("hide-handled").checked;persist();render();});
  document.querySelectorAll("[data-job]").forEach(card=>{const j=JSON.parse(card.dataset.job);card.querySelector(".save-job")?.addEventListener("click",()=>addJob({...j,status:"shortlisted"}));card.querySelector(".draft-job")?.addEventListener("click",()=>draft(j));});
  $("manual-add").addEventListener("click",()=>{const j={title:$("manual-title").value.trim(),company:$("manual-company").value.trim(),url:$("manual-url").value.trim(),track_id:$("manual-track").value,description:$("manual-description").value};if(addJob(j)){for(const id of ["manual-title","manual-company","manual-url","manual-description"])$(id).value="";}});
  let directoryLetter="", directoryLimit=60;
  function filterCompanies(){
    const q=$("company-query").value.trim().toLowerCase(),category=$("company-category").value,coverage=$("company-coverage").value,city=$("company-city").value;
    let count=0;
    document.querySelectorAll(".company-item").forEach(x=>{
      const matches=companyMatches(x.dataset,q,category,coverage,directoryLetter,city);
      if(matches)count++;
      x.hidden=!matches||count>directoryLimit;
    });
    $("company-result-count").textContent="Showing "+Math.min(count,directoryLimit)+" of "+count+" matching companies";
    $("company-more").hidden=count<=directoryLimit;$("company-all").hidden=count<=directoryLimit;
  }
  function resetCompanyFilter(){directoryLimit=60;filterCompanies();}
  $("company-query").addEventListener("input",resetCompanyFilter);
  $("company-category").addEventListener("change",resetCompanyFilter);
  $("company-coverage").addEventListener("change",resetCompanyFilter);
  $("company-city").addEventListener("change",resetCompanyFilter);
  $("company-more").addEventListener("click",()=>{directoryLimit+=60;filterCompanies();});
  $("company-all").addEventListener("click",()=>{directoryLimit=Infinity;filterCompanies();});
  $("any-company-search").addEventListener("click",()=>{
    const name=$("any-company").value.trim().replace(/"/g,"");if(!name){$("any-company").focus();return;}
    const u=new URL($("any-company-search").dataset.search);u.searchParams.set("q",u.searchParams.get("q")+' "'+name+'"');window.open(u.href,"_blank","noopener,noreferrer");
  });
  document.querySelectorAll(".letter-filter").forEach(b=>b.addEventListener("click",()=>{
    directoryLetter=b.dataset.letter;
    document.querySelectorAll(".letter-filter").forEach(x=>{const active=x===b;x.classList.toggle("active",active);x.setAttribute("aria-pressed",String(active));});
    resetCompanyFilter();
  }));
  filterCompanies();
  $("export-tracker").addEventListener("click",()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(state,null,2)],{type:"application/json"}));const a=el("a");a.href=url;a.download="job-hunter-private-backup.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
  $("import-tracker").addEventListener("change",async()=>{const f=$("import-tracker").files[0];if(!f)return;try{if(f.size>12000000)throw Error();const raw=JSON.parse(await f.text());if(!raw||!Array.isArray(raw.jobs)||!raw.profiles)throw Error();if(confirm("Replace your local workspace with this backup?")){state=cleanState(raw);persist();$("profile-name").value=state.name;loadProfile();$("hide-handled").checked=state.hide;restoreDraft();render();}}catch{message("Invalid or oversized backup.");}$("import-tracker").value="";});
  $("save-draft").addEventListener("click",()=>{state.draft=draftValues();if(persist())$("draft-notice").textContent="Draft saved on this device.";});
  $("copy-draft").addEventListener("click",async()=>{try{const d=draftValues();await navigator.clipboard.writeText("Subject: "+d.subject+"\n\n"+d.body);$("draft-notice").textContent="Copied draft text.";}catch{$("draft-body").select();$("draft-notice").textContent="Select and copy the message manually.";}});
  $("open-gmail").addEventListener("click",()=>{const d=draftValues();if(!d.subject||!d.body){$("draft-notice").textContent="Prepare the subject and message first.";return;}if(d.to&&!$("draft-to").checkValidity()){$("draft-notice").textContent="Enter a valid recipient.";return;}if(!confirm("Open Gmail with this recipient and message? Attach your CV manually and review before sending."))return;const u=new URL("https://mail.google.com/mail/u/0/");u.search=new URLSearchParams({view:"cm",fs:"1",to:d.to,su:d.subject,body:d.body});window.open(u.href,"_blank","noopener,noreferrer");});
  $("download-eml").addEventListener("click",async()=>{
    const d=draftValues(),file=$("draft-attachment").files[0];
    if(!d.subject||!d.body||!file){$("draft-notice").textContent="Prepare the email and select a CV attachment first.";return;}
    if(file.size>8*1024*1024){$("draft-notice").textContent="Choose an attachment below 8 MB.";return;}
    if(d.to&&!$("draft-to").checkValidity()){$("draft-notice").textContent="Enter a valid recipient.";return;}
    const enc=bytes=>{let str="";for(let i=0;i<bytes.length;i+=8192)str+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(str);};
    const utf=new TextEncoder(),wrap=s=>s.match(/.{1,76}/g)?.join("\r\n")||"";
    const boundary="jh-"+crypto.randomUUID(),filename=file.name.replace(/[^a-zA-Z0-9_.-]/g,"_").slice(0,150)||"CV.pdf";
    const mime=["To: "+d.to.replace(/[\r\n]/g,""),"Subject: =?UTF-8?B?"+enc(utf.encode(d.subject))+"?=","MIME-Version: 1.0",'Content-Type: multipart/mixed; boundary="'+boundary+'"',"","--"+boundary,"Content-Type: text/plain; charset=UTF-8","Content-Transfer-Encoding: base64","",wrap(enc(utf.encode(d.body))),"--"+boundary,'Content-Type: application/octet-stream; name="'+filename+'"','Content-Disposition: attachment; filename="'+filename+'"',"Content-Transfer-Encoding: base64","",wrap(enc(new Uint8Array(await file.arrayBuffer()))),"--"+boundary+"--",""].join("\r\n");
    const url=URL.createObjectURL(new Blob([mime],{type:"message/rfc822"}));const a=el("a");a.href=url;a.download="application-draft.eml";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$("draft-notice").textContent="Email draft downloaded with your selected attachment. Nothing was sent.";
  });
  restoreDraft();render();
}
function restoreDraft(){for(const key of ["to","cv","subject","body"])$("draft-"+key).value=state.draft?.[key]||"";}
if(typeof document!=="undefined")init();
if(typeof module!=="undefined")module.exports={matchSkills,cleanJob,cleanState,same,companyMatches};
