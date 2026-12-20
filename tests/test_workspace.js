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
