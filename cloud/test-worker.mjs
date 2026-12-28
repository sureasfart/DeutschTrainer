// Run only against a local Wrangler instance and a disposable local D1 database.
import assert from "node:assert/strict";
import {randomUUID} from "node:crypto";
const origin="http://127.0.0.1:8787";
async function api(op,data={},cookie=""){
 const res=await fetch(origin+"/api/"+op,{method:"POST",headers:{Origin:origin,"X-Trainer":"web","Content-Type":"application/json",Cookie:cookie},body:JSON.stringify(data)});
 return {status:res.status,data:await res.json(),cookie:res.headers.get("set-cookie")?.split(";")[0]};
}
const temp=process.env.TRAINER_TEST_PASSWORD;
assert(temp,"Missing temporary local admin password");
const pass=randomUUID();
const admin=(await api("login",{name:"admin",password:temp,new:pass})).cookie;
assert(admin);
const users=[];
for(let i=0;i<2;i++){
 const {data:inv}=await api("invite",{name:"student"+i},admin);
 users.push((await api("login",{name:inv.name,password:inv.temporary,new:randomUUID()})).cookie);
}
const [a,b]=users;
const {data:s}=await api("state",{},a);
assert.equal(s.admin,false);
assert.deepEqual(s.options.category,["全部类型","名词","动词","介词","固定搭配","形容词","副词","连词","代词","限定词"]);
assert.deepEqual(s.options.direction,["英语 → 德语","德语 → 英语","德语词形"]);
assert.deepEqual(s.options.noun_mode,["全部题型","只填冠词","只填复数"]);
assert.equal(s.filters.noun_mode,"全部题型");
assert.equal((await api("cards",{},admin)).data.count,30797);
for (const [level,conjunctions] of [["A1",5],["A2",6],["B1",12],["B2",3]]) {
 const translation=(await api("round",{filters:{...s.filters,level,direction:"德语 → 英语"}},a)).data;
 assert.equal(translation.total,100);
 assert.ok(translation.question.options.length && translation.question.options.every(text=>text.trim()));
 for(const category of ["副词","连词","代词","限定词","介词","固定搭配","形容词"]){
   for(const direction of ["英语 → 德语","德语 → 英语"]){
     const round=(await api("round",{filters:{...s.filters,level,category,direction}},b)).data;
     assert.ok(round.total>0, level+category+direction);
     assert.equal(round.question.kind,category);
     if(category==="连词")assert.equal(round.total,conjunctions);
     if(direction==="德语 → 英语")assert.equal(round.question.options.length,3);
     else if(["连词","代词","限定词","介词","固定搭配"].includes(category))assert.match(round.question.prompt,/___/);
   }
 }
 for(const [i,tense] of s.options.tense.slice(1).entries()){
   const person=s.options.person[i+1];
   const drill=(await api("round",{filters:{...s.filters,category:"动词",level,tense,person}},b)).data;
   assert.equal(drill.total,100);
   assert.ok(drill.question.prompt.startsWith(person+" · "));
   assert.ok(drill.question.prompt.includes("（"+tense+"）"));
 }
 const filters={...s.filters,level,category:"名词",direction:"德语词形"};
 const forms=(await api("round",{filters},a)).data;
 assert.equal(forms.total,100);
 assert.equal(forms.question.direction,"德语词形");
 assert.ok(["只填主格单数定冠词。","只填主格复数名词。"].includes(forms.question.prompt));
 assert.ok(forms.question.cue.trim());
 for(const [noun_mode,prompt] of [["只填冠词","只填主格单数定冠词。"],["只填复数","只填主格复数名词。"]]){
   const drill=(await api("round",{filters:{...filters,noun_mode}},a)).data;
   assert.equal(drill.total,100);
   assert.equal(drill.question.prompt,prompt);
   const saved=(await api("state",{},a)).data.filters;
   assert.equal(saved.level,level);
   assert.equal(saved.noun_mode,noun_mode);
   const reverse=(await api("round",{filters:{...saved,direction:"德语 → 英语"}},a)).data;
   assert.equal(reverse.total,100);
   assert.equal(reverse.question.direction,"德语 → 英语");
 }
}
assert.equal((await api("cards",{},a)).status,403);
assert.equal((await api("stats")).status,401);
const normal=(await api("round",{filters:{...s.filters,category:"名词",level:"A1",noun_mode:"只填冠词"}},a)).data;
assert.equal(normal.total,100);
assert.ok(normal.question.cue.trim());
assert.ok(normal.question.prompt.includes("包含"));
const run=(await api("round",{filters:{...s.filters,category:"名词",direction:"德语词形"}},a)).data;
assert.equal((await api("skip",{round:run.round,index:0},b)).status,400);
const skip=await api("skip",{round:run.round,index:0},a);
assert.equal(skip.data.next.index,1);
assert.equal(skip.data.stats.today,0);
const answer={round:run.round,index:1,response:"wrong"};
for(let i=0;i<2;i++) assert.equal((await api("answer",answer,a)).data.stats.today,1);
assert.equal((await api("mistakes",{},b)).data.length,0);
const [wrong]=(await api("mistakes",{},a)).data;
const review=(await api("round",{review:[wrong.id,wrong.direction]},a)).data;
const ok=await api("answer",{round:review.round,index:0,response:wrong.answer.toUpperCase()},a);
assert.equal(ok.data.correct,true);assert.equal(ok.data.stats.pending,0);
assert.equal((await api("reference",{section:s.sections[0]},a)).data.table.length,2);
assert.equal((await api("nickname",{nickname:"小林"},a)).data.nickname,"小林");
assert.equal((await api("reset-password",{name:"student0"},b)).status,403);
assert.equal((await api("reset-password",{name:"admin"},admin)).status,400);
const reset=await api("reset-password",{name:"student0"},admin);
assert.equal(reset.status,200);
assert.equal((await api("state",{},a)).status,401);
const credentials={name:"student0",password:reset.data.temporary};
assert.equal((await api("login",credentials)).data.first,true);
const restored=(await api("login",{...credentials,new:randomUUID()})).cookie;
assert.equal((await api("state",{},restored)).data.nickname,"小林");
assert.equal((await api("stats",{},restored)).data.today,ok.data.stats.today);
assert.equal((await fetch(origin+"/login")).status,200);
assert.match(await (await fetch(origin)).text(),/词汇练习/);
console.log("PASS: assets, login, roles, course size, CEFR filters, noun forms, independent accounts, skip, retry, case-insensitive review, references");
