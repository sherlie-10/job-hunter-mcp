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
const DEGREES=["bca","btech","bsc","mca","masters","phd","other"];
const SKILL_ALIASES={
  "python":["python"],"sql":["sql"],"java":["java"],"javascript":["javascript","js"],"typescript":["typescript"],
  "c++":["c++"],"git":["git","github"],"linux":["linux"],"rest api":["rest api","restful api","rest apis","api integration","apis"],
  "postman":["postman"],"rag":["rag","retrieval augmented generation","retrieval-augmented generation"],
  "llm":["llm","llms","large language model","large language models"],"langchain":["langchain"],"langgraph":["langgraph"],
  "machine learning":["machine learning","ml"],"deep learning":["deep learning"],"nlp":["nlp","natural language processing"],
  "vector database":["vector database","vector databases","vector db","vector search"],"embeddings":["embeddings","embedding"],
  "prompt engineering":["prompt engineering"],"ragas":["ragas"],"llm evaluation":["llm evaluation","model evaluation"],
  "docker":["docker"],"kubernetes":["kubernetes","k8s"],"flask":["flask"],"fastapi":["fastapi"],"pandas":["pandas"],"numpy":["numpy"],
  "pytorch":["pytorch"],"tensorflow":["tensorflow"],"aws":["aws","amazon web services"],"azure":["azure"],"gcp":["gcp","google cloud"],
  "react":["react","react.js"],"excel":["excel"],"operations":["operations"],"claims":["claims"],"reporting":["reporting"],
  "compliance":["compliance"],"documentation":["documentation"],"api testing":["api testing"],"regression testing":["regression testing"],
  "test automation":["test automation"],"test cases":["test cases"],"selenium":["selenium"],"agentic ai":["agentic ai","ai agents"],
  "mcp":["mcp","model context protocol"],"n8n":["n8n"],"knowledge graph":["knowledge graph","knowledge graphs"],
  "claude code":["claude code"],"pytest":["pytest"],"ci/cd":["ci/cd","continuous integration"],"scikit-learn":["scikit-learn","sklearn"],
  "statistics":["statistics"],"azure openai":["azure openai"],"generative ai":["generative ai","genai"],"data engineering":["data engineering"],
  "hugging face":["hugging face","huggingface"],"mongodb":["mongodb"],"postgresql":["postgresql","postgres"],"spark":["apache spark","pyspark"]
};
function detectSkill(value, term){
  const escaped=term.replace(/[.*+?^$\x7b\x7d()|[\]\\]/g,"\\$&");
  return new RegExp("(^|[^a-z0-9_])"+escaped+"($|[^a-z0-9_])","i").test(value);
}
function canonicalSkills(value){
  const input=skills(value);
  return [...new Set(input.map(s=>Object.keys(SKILL_ALIASES).find(k=>SKILL_ALIASES[k].includes(s))||s))];
}
function monthsValue(v){return v===null||v===undefined||v===""?null:Number.isFinite(Number(v))&&Number(v)>=0&&Number(v)<=600?Number(v):null;}
function cleanEvidence(e){
  if(!e||typeof e!=="object")return null;
  const kind=["explicit","early_signal","unknown"].includes(e.kind)?e.kind:"unknown";
  const min=monthsValue(e.minimum_months);
  return {kind:kind==="explicit"&&min===null?"unknown":kind,minimum_months:min,maximum_months:monthsValue(e.maximum_months),evidence:text(e.evidence,180),
    preferred:Array.isArray(e.preferred)?e.preferred.slice(0,3).map(x=>text(typeof x==="string"?x:x?.evidence,180)).filter(Boolean):[]};
}
function experienceCheck(j,p){
  const e=cleanEvidence(j.experience_evidence);
  const months=monthsValue(p?.months);
  if(!e||e.kind==="unknown")return {state:"review",label:"Potential match — experience not specified",evidence:e?.preferred?.length?"Preferred experience: "+e.preferred.join(" · "):"No reliable minimum was extracted; check the posting."};
  if(e.kind==="early_signal")return {state:"review",label:"Potential match — early-career signal",evidence:e.evidence||"Entry-level wording, no numerical minimum."};
  const requirement=e.minimum_months+" "+(e.minimum_months===1?"month":"months")+" minimum"+(e.maximum_months!==null?" (stated upper range: "+e.maximum_months+" months)":"");
  if(months===null)return {state:"review",label:"Add relevant experience to compare",evidence:requirement+" · "+e.evidence};
  return {state:months>=e.minimum_months?"pass":"gap",label:months>=e.minimum_months?"Meets stated experience minimum":"Below stated experience minimum",evidence:requirement+" · Your profile: "+months+" months · "+e.evidence};
}
function degreeCheck(j,p){
  const d=(j.description||"").toLowerCase();
  const bachelor=/\b(bachelor(?:'s|s)?(?: degree)?|undergraduate degree|any graduate|graduate degree)\b/.test(d);
  const bca=/\bb\.?c\.?a\.?\b|bachelor of computer applications/.test(d);
  const btech=/\bb\.?tech\b|\bb\.?e\.?\b\s*[/,]|bachelor of engineering/.test(d);
  const bsc=/\bb\.?sc\b|bachelor of science/.test(d);
  const mca=/\bm\.?c\.?a\.?\b|master of computer applications/.test(d);
  const masters=/\b(master(?:'s|s)? degree|m\.?tech|m\.?s\.? degree)\b/.test(d);
  const phd=/\bph\.?d\.?\b|doctorate/.test(d);
  if(!bachelor&&!bca&&!btech&&!bsc&&!mca&&!masters&&!phd)return {state:"review",label:"No degree requirement detected"};
  const degree=p?.degree;
  if(!degree)return {state:"review",label:"Add your completed qualification"};
  const match=(degree==="bca"&&bca)||(degree==="btech"&&btech)||(degree==="bsc"&&bsc)||(degree==="mca"&&mca)||(degree==="masters"&&masters)||(degree==="phd"&&phd);
  if(match)return {state:"pass",label:"Your qualification is mentioned; verify field and conditions"};
  if(bachelor&&["bca","btech","bsc","mca","masters","phd"].includes(degree))return {state:"review",label:"Bachelor’s level appears compatible; verify discipline and alternatives"};
  return {state:"review",label:"Specific qualification mentioned; verify equivalency and whether required"};
}
// Classify recognized mentions conservatively. Mixed or context-free wording stays unclassified.
function skillContexts(description, mentioned){
  const result={required:[],preferred:[],unclassified:[]};
  const seen=new Map(mentioned.map(k=>[k,new Set()]));
  const optional=/\b(?:preferred|nice[ -]to[ -]have|desirable|optional|bonus|a plus|not (?:strictly )?required|not mandatory)\b/i;
  const required=/\b(?:required|must[ -]have|mandatory|minimum qualifications?|essential)\b/i;
  let section="unclassified";
  const blocks=String(description||"").split(/\r?\n|(?<=[.!?;])\s+/).map(x=>x.trim()).filter(Boolean);
  for(const block of blocks){
    const heading=block.match(/^(required skills|requirements|required qualifications|minimum qualifications|must[ -]haves?|essential skills|preferred skills|preferred qualifications|nice[ -]to[ -]haves?|desirable skills|responsibilities|about (?:us|the role)|benefits)\s*(?::|$)/i);
    if(heading){
      const h=heading[1];
      section=/^(preferred|nice|desirable)/i.test(h)?"preferred":/^(responsibilities|about|benefits)/i.test(h)?"unclassified":"required";
    }
    const body=heading?block.slice(heading[0].length).trim():block;
    if(!body)continue;
    // Do not guess mandatory status from a sentence containing competing cues.
    const opt=optional.test(body),req=required.test(body.replace(/\bnot (?:strictly )?required\b/gi,"").replace(/\bnot mandatory\b/gi,""));
    const context=opt&&req?"mixed":opt?"preferred":req?"required":section;
    for(const k of mentioned){
      if((SKILL_ALIASES[k]||[k]).some(a=>detectSkill(body,a)))seen.get(k).add(context);
    }
  }
  for(const k of mentioned){
    const evidence=seen.get(k);
    const kind=evidence.has("mixed")||evidence.has("required")&&evidence.has("preferred")?"unclassified":
      evidence.has("required")?"required":evidence.has("preferred")?"preferred":"unclassified";
    result[kind].push(k);
  }
  return result;
}
function requirementsFit(j,p){
  const jd=(j.title+" "+(j.description||"")).toLowerCase();
  const listed=canonicalSkills(p?.skills), projects=canonicalSkills(p?.projects);
  const known=[...new Set([...Object.keys(SKILL_ALIASES),...listed,...projects])];
  const required=known.filter(k=>(SKILL_ALIASES[k]||[k]).some(a=>detectSkill(jd,a)));
  const matched=required.filter(k=>listed.includes(k)||projects.includes(k));
  const context=skillContexts(j.description,required);
  const hasProfile=!!p&&(listed.length+projects.length>0);
  const missing=required.filter(k=>!matched.includes(k));
  const requiredGaps=context.required.filter(k=>missing.includes(k));
  const experience=experienceCheck(j,p),qualification=degreeCheck(j,p);
  const requiredScore=hasProfile&&context.required.length?Math.round(100*(context.required.length-requiredGaps.length)/context.required.length):null;
  let action={state:"review",label:"Review the original posting",reason:"Some eligibility or skill requirements are unclear."};
  if(!hasProfile)action={state:"review",label:"Add your CV profile",reason:"Personal matching needs verified skills."};
  else if(experience.state==="gap")action={state:"gap",label:"Experience gap",reason:"Your relevant experience is below the stated minimum."};
  else if(requiredGaps.length)action={state:"gap",label:"Check required skill gaps",reason:"Verify whether these skills are essential before applying: "+requiredGaps.join(", ")+"."};
  else if(experience.state==="pass"&&qualification.state==="pass"&&requiredScore===100)action={state:"pass",label:"Promising match",reason:"Stated experience, qualification mention and recognized required skills align; confirm eligibility on the employer site."};
  return {score:!hasProfile||!required.length?null:Math.round(100*matched.length/required.length),
    matched,cvMatches:matched.filter(k=>listed.includes(k)),projectMatches:matched.filter(k=>projects.includes(k)),
    projectOnly:matched.filter(k=>projects.includes(k)&&!listed.includes(k)),notEvidenced:missing,total:required.length,
    context,requiredGaps,requiredScore,action,experience,qualification};
}

function cleanJob(j) {
  if (!j || typeof j !== "object" || !safeURL(j.url) || !j.title || !j.company) return null;
  return {uid:text(j.uid||safeURL(j.url),1500), title:text(j.title), company:text(j.company), location:text(j.location),
    url:safeURL(j.url), track_id:TRACKS.includes(j.track_id)?j.track_id:TRACKS[0], description:text(j.description,16000),
    experience_evidence:cleanEvidence(j.experience_evidence), recruiter:text(j.recruiter,254), status:STATUSES.includes(j.status)?j.status:"shortlisted",
    notes:text(j.notes,2000), followup:/^\d{4}-\d{2}-\d{2}$/.test(j.followup||"")?j.followup:""};
}
function cleanState(raw) {
  const s=blank(); if(!raw||typeof raw!=="object") return s;
  s.name=text(raw.name,100); s.hide=raw.hide===true;
  for(const k of TRACKS) {let p=raw.profiles?.[k]; if(p) s.profiles[k]={cv:text(p.cv),skills:text(p.skills,3000),summary:text(p.summary,1400),months:monthsValue(p.months),degree:DEGREES.includes(p.degree)?p.degree:"",projects:text(p.projects,1500)};}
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
function renderPersonalFit(node,j){
  const p=profileFor(j),fit=requirementsFit(j,p);
  node.replaceChildren();
  const heading=el("strong",fit.score===null?(fit.total?"Personal match: add CV skills":"No recognized skill mentions"):(fit.score+"% recognized skill coverage"),"personal-score");
  node.append(heading,el("p",fit.total+" skill mentions · heuristic, not a hiring probability.","muted"),
    el("p",fit.action.label,"fit-indicator "+fit.action.state),el("p",fit.action.reason,"muted"));
  if(fit.requiredScore!==null)node.append(el("p","Explicit required skills: "+fit.requiredScore+"% covered ("+fit.context.required.join(", ")+")"));
  if(fit.context.preferred.length)node.append(el("p","Preferred / optional: "+fit.context.preferred.join(", "),"muted"));
  if(fit.context.unclassified.length)node.append(el("p","Requirement unclear: "+fit.context.unclassified.join(", "),"muted"));
  if(fit.cvMatches.length)node.append(el("p","CV-listed evidence: "+fit.cvMatches.join(", ")));
  if(fit.projectOnly.length)node.append(el("p","Project-only evidence: "+fit.projectOnly.join(", "),"muted"));
  if(fit.requiredGaps.length&&p)node.append(el("p","Required skills not evidenced: "+fit.requiredGaps.join(", "),"fit-indicator gap"));
  const otherGaps=fit.notEvidenced.filter(k=>!fit.requiredGaps.includes(k));
  if(otherGaps.length&&p)node.append(el("p","Other mentions not evidenced: "+otherGaps.join(", "),"muted"));
  node.append(el("p",fit.experience.label,"fit-indicator "+fit.experience.state),el("p",fit.experience.evidence,"muted"),
    el("p",fit.qualification.label,"fit-indicator "+fit.qualification.state));
  if(p?.cv)node.append(el("p","Recommended CV: "+p.cv,"muted"));
}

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
function comparePersonal(a,b){
  const order={pass:2,review:1,gap:0};
  return (order[b.fit.experience.state]-order[a.fit.experience.state])||
         (order[b.fit.action?.state||"review"]-order[a.fit.action?.state||"review"])||
         ((b.fit.requiredScore??-1)-(a.fit.requiredScore??-1))||
         ((b.fit.score??-1)-(a.fit.score??-1))||a.index-b.index;
}
function reorderPersonal(){
  const sort=$("personal-sort");
  if(!sort)return;
  const cards=[...document.querySelectorAll("[data-job]")].map((node,index)=>{
    if(!node.dataset.originalIndex)node.dataset.originalIndex=String(index);
    const j=JSON.parse(node.dataset.job);
    return {node,index:Number(node.dataset.originalIndex),fit:requirementsFit(j,profileFor(j))};
  });
  cards.sort(sort.value==="personal"?comparePersonal:(a,b)=>a.index-b.index);
  const container=cards[0]?.node.parentNode;
  if(container)for(const card of cards)container.append(card.node);
}
function render(){
  const tracker=$("tracker-list"), follow=$("followup-list");tracker.replaceChildren();follow.replaceChildren();
  $("tracker-count").textContent="("+state.jobs.length+")";
  if(!state.jobs.length)tracker.append(el("p","No saved opportunities yet.","muted"));
  for(const j of state.jobs){
    const card=el("article",undefined,"tracker-card");
    const a=el("a",j.title+" · "+j.company);a.href=j.url;a.target="_blank";a.rel="noopener noreferrer";const heading=el("h3");heading.append(a);card.append(heading);
    const panel=el("div",undefined,"personal-fit");renderPersonalFit(panel,j);card.append(panel);
    const status=el("select");for(const v of STATUSES){const o=el("option",v);o.value=v;status.append(o);}status.value=j.status;
    const notes=el("textarea");notes.rows=2;notes.maxLength=2000;notes.value=j.notes;
    const due=el("input");due.type="date";due.value=j.followup;
    card.append(labelField("Status",status),labelField("Notes",notes),labelField("Follow-up date",due));
    card.append(button("Save changes",()=>{j.status=status.value;j.notes=notes.value;j.followup=due.value;persist();render();}),button("Preview email",()=>draft(j)),button("Referral message",()=>draft(j,"referral")),button("Remove",()=>{if(confirm("Remove this saved opportunity?")){state.jobs=state.jobs.filter(x=>x!==j);persist();render();}}));
    tracker.append(card);
  }
  const due=state.jobs.filter(j=>j.followup&&!["rejected","offer","skipped"].includes(j.status)).sort((a,b)=>a.followup.localeCompare(b.followup));
  if(!due.length)follow.append(el("p","No scheduled follow-ups.","muted"));
  for(const j of due)follow.append(el("p",j.followup+" · "+(j.followup<dateToday()?"Overdue":j.followup===dateToday()?"Due today":"Upcoming")+" · "+j.title+" at "+j.company));
  for(const card of document.querySelectorAll("[data-job]")){
    const j=JSON.parse(card.dataset.job);renderPersonalFit(card.querySelector(".personal-fit"),j);
    const existing=state.jobs.find(x=>same(x,j));const save=card.querySelector(".save-job");
    if(save){save.disabled=!!existing;save.textContent=existing?"Saved · "+existing.status:"Save to tracker";}
    card.hidden=!!(state.hide&&existing&&["applied","interview","offer","rejected","skipped"].includes(existing.status));
  }
  reorderPersonal();
}
function loadProfile(){const p=state.profiles[$("profile-track").value]||{};$("profile-cv").value=p.cv||"";$("profile-skills").value=p.skills||"";$("profile-summary").value=p.summary||"";$("profile-months").value=p.months??"";$("profile-degree").value=p.degree||"";$("profile-projects").value=p.projects||"";}
// Draft only from fields supplied by the owner. Never imply a project skill is professional experience.
function outreachDraft(j,p={},name="",mode="application"){
  const fit=requirementsFit(j,p);
  const title=text(j.title),company=text(j.company),summary=text(p.summary,1400).trim();
  const months=monthsValue(p.months);
  const background=summary||(months!==null&&months>0?"I have "+months+" month"+(months===1?"":"s")+" of relevant professional experience.":"");
  const cvEvidence=fit.cvMatches.length?"My CV lists "+fit.cvMatches.slice(0,5).join(", ")+".":"";
  const projectEvidence=fit.projectOnly.length?"My projects also demonstrate "+fit.projectOnly.slice(0,4).join(", ")+".":"";
  const profileText=[background,cvEvidence,projectEvidence].filter(Boolean).join(" ");
  const referral=mode==="referral";
  const opening=referral?"I'm interested in the "+title+" opening at "+company+".":"I'm writing to express interest in the "+title+" role at "+company+".";
  const closing=referral?"Would you be comfortable referring me or connecting me with the hiring team if my profile is suitable? I can share my CV.":"I'd welcome the opportunity to discuss my fit and can share my CV for review.";
  const url=safeURL(j.url);
  return {subject:(referral?"Referral request: ":"Application: ")+title+(name?" — "+text(name,100):""),
    body:[referral?"Hi,":"Hello Hiring Team,",opening+(profileText?" "+profileText:""),...(referral&&url?["Job link: "+url]:[]),closing,"Thank you for your time.\n"+(referral?"":"Best regards,\n")+text(name,100)].join("\n\n")};
}
function draft(j,mode="application"){
  const p=profileFor(j)||{},fit=requirementsFit(j,p);
  const d=outreachDraft(j,p,state.name,mode);
  $("draft-to").value=mode==="referral"?"":j.recruiter||"";
  $("draft-cv").value=p.cv||"Choose the relevant CV";
  $("draft-subject").value=d.subject;
  $("draft-body").value=d.body;
  const notice=mode==="referral"?"Copy to WhatsApp or LinkedIn, or enter a verified recipient. No referral was requested automatically.":
    j.recruiter?"Possible recruitment email from the posting; verify before use.":"No confirmed recruiter email; check the original career posting.";
  $("draft-notice").textContent=notice+(fit.action.state==="gap"?" Review eligibility before contacting anyone: "+fit.action.reason:"");
  $("draft").scrollIntoView();
}
function draftValues(){return {to:$("draft-to").value,cv:$("draft-cv").value,subject:$("draft-subject").value,body:$("draft-body").value};}
function companyMatches(row,q,category,coverage,letter,city=""){
  return (!q||row.company.toLowerCase().includes(q.toLowerCase()))&&(!category||row.category===category)&&(!coverage||row.coverage===coverage)&&(!letter||row.letter===letter)&&(!city||(row.cities||"").split(",").map(x=>x.trim()).includes(city));
}
function init(){
  $("profile-name").value=state.name;loadProfile();$("hide-handled").checked=state.hide;
  $("profile-track").addEventListener("change",loadProfile);
  $("personal-sort")?.addEventListener("change",reorderPersonal);
  $("extract-cv").addEventListener("click",()=>{
    const raw=$("cv-text").value;if(!raw.trim()){message("Paste CV text first.");return;}
    const extracted=Object.keys(SKILL_ALIASES).filter(k=>SKILL_ALIASES[k].some(a=>detectSkill(raw,a)));
    $("profile-skills").value=[...new Set([...skills($("profile-skills").value),...extracted])].join(", ");
    $("cv-text").value="";message("Detected "+extracted.length+" known skills. Verify and edit the list before saving.");
  });
  $("save-profile").addEventListener("click",()=>{state.name=$("profile-name").value;state.profiles[$("profile-track").value]={cv:$("profile-cv").value,skills:$("profile-skills").value,summary:$("profile-summary").value,months:monthsValue($("profile-months").value),degree:$("profile-degree").value,projects:$("profile-projects").value};if(persist())message("CV profile saved on this device.");render();});
  $("clear-private").addEventListener("click",()=>{if(confirm("Delete all CV profiles, drafts and tracked jobs stored on this device?")){state=blank();try{localStorage.removeItem(KEY);}catch{}$("profile-name").value="";$("cv-text").value="";$("draft-attachment").value="";loadProfile();$("hide-handled").checked=false;for(const id of ["draft-to","draft-cv","draft-subject","draft-body"])$(id).value="";render();message("Local data cleared.");}});
  $("hide-handled").addEventListener("change",()=>{state.hide=$("hide-handled").checked;persist();render();});
  document.querySelectorAll("[data-job]").forEach(card=>{const j=JSON.parse(card.dataset.job);card.querySelector(".save-job")?.addEventListener("click",()=>addJob({...j,status:"shortlisted"}));card.querySelector(".draft-job")?.addEventListener("click",()=>draft(j));card.querySelector(".referral-job")?.addEventListener("click",()=>draft(j,"referral"));});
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
if(typeof module!=="undefined")module.exports={matchSkills,cleanJob,cleanState,same,companyMatches,requirementsFit,experienceCheck,degreeCheck,comparePersonal,skillContexts,outreachDraft};
