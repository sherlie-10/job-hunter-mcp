const test = require("node:test");
const assert = require("node:assert/strict");
const {matchSkills,cleanJob,cleanState,same} = require("../demo/static/workspace.js");
const job = {uid:"1",title:"AI Engineer",company:"Example",url:"https://jobs.lever.co/example/1",description:"Python, RAG, C++, node.js",track_id:"ai_engineer"};
test("keyword score and boundaries",()=> {
  const result=matchSkills(job,{skills:"Python,RAG,C++,node.js,SQL,Py"});
  assert.deepEqual(result.matched,["python","rag","c++","node.js"]);
  assert.equal(result.score,67);
  assert.equal(matchSkills(job,{}).score,null);
});
test("safe imports and status validation",()=>{
  assert.equal(cleanJob({...job,url:"javascript:alert(1)"}),null);
  assert.equal(cleanJob({...job,url:"https://user:pass@example.com"}),null);
  const state=cleanState({jobs:[{...job,status:"applied",followup:"2026-12-27",notes:"Review"},{...job,url:"http://bad.test"}],profiles:{ai_engineer:{skills:"Python",cv:"CV.pdf"}}});
  assert.equal(state.jobs.length,1);assert.equal(state.jobs[0].status,"applied");assert.equal(state.jobs[0].notes,"Review");assert.equal(state.jobs[0].followup,"2026-12-27");
  assert.equal(state.profiles.ai_engineer.cv,"CV.pdf");
});
test("duplicates recognized by uid, link or title/company/location",()=>{
  assert.ok(same(cleanJob(job),cleanJob({...job,uid:"2"})));
  assert.ok(same(cleanJob(job),cleanJob({...job,uid:"2",url:"https://jobs.lever.co/example/2"})));
  assert.ok(!same(cleanJob(job),cleanJob({...job,uid:"2",url:"https://jobs.lever.co/example/2",title:"QA Engineer"})));
});

test("company directory supports combined category, coverage, letter, and name filters",()=>{
  const {companyMatches}=require("../demo/static/workspace.js");
  const row={company:"Nagarro",category:"IT services & consulting",coverage:"auto",letter:"N"};
  assert.ok(companyMatches(row,"nag","IT services & consulting","auto","N"));
  assert.ok(!companyMatches(row,"nag","Product & software","auto","N"));
  assert.ok(!companyMatches(row,"","", "manual",""));
  assert.ok(!companyMatches(row,"","","","A"));
});

test("directory city filter does not assume unknown locations",()=>{
  const {companyMatches}=require("../demo/static/workspace.js");
  const row={company:"Example",category:"Other",coverage:"manual",letter:"E",cities:"Pune, Mumbai"};
  assert.ok(companyMatches(row,"","","","","Pune"));
  assert.ok(!companyMatches(row,"","","","","Delhi"));
  assert.ok(!companyMatches({...row,cities:""},"","","","","Pune"));
});

test("requirements coverage denominator is posting skills, project skills count as evidence",()=>{
  const {requirementsFit}=require("../demo/static/workspace.js");
  const j={title:"AI Engineer",description:"BCA accepted. Python, RAG, large language models, Docker.",experience_evidence:{kind:"explicit",minimum_months:6,maximum_months:24,evidence:"6–24 months experience"}};
  const p={skills:"Python, SQL, Excel",projects:"retrieval augmented generation, LLM",months:7,degree:"bca"};
  const result=requirementsFit(j,p);
  assert.equal(result.score,75);
  assert.deepEqual(result.projectMatches,["rag","llm"]);
  assert.deepEqual(result.notEvidenced,["docker"]);
  assert.equal(result.experience.state,"pass");
  assert.equal(result.qualification.state,"pass");
  assert.equal(requirementsFit(j,{...p,months:2}).experience.state,"gap");
});
test("missing experience or qualification is not fabricated as eligible",()=>{
  const {requirementsFit,experienceCheck}=require("../demo/static/workspace.js");
  assert.equal(requirementsFit({title:"AI Engineer",description:"BTech required. Python."},{skills:"Python",degree:"bca"}).qualification.state,"review");
  assert.equal(experienceCheck({experience_evidence:{kind:"explicit",minimum_months:0}},{}).state,"review");
  assert.equal(experienceCheck({experience_evidence:{kind:"unknown"}},{months:7}).state,"review");
  assert.equal(experienceCheck({experience_evidence:{kind:"early_signal",evidence:"junior"}},{months:7}).state,"review");
  const old=cleanState({profiles:{ai_engineer:{skills:"Python"}}});
  assert.equal(old.profiles.ai_engineer.months,null);
});

test("personal sort puts known experience match ahead of uncertain or below minimum",()=>{
  const {comparePersonal}=require("../demo/static/workspace.js");
  const rows=[{index:0,fit:{experience:{state:"gap"},score:100}},{index:1,fit:{experience:{state:"review"},score:100}},{index:2,fit:{experience:{state:"pass"},score:70}}];
  assert.deepEqual(rows.sort(comparePersonal).map(x=>x.index),[2,1,0]);
});
