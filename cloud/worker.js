import resources from "./reference.json";
import {digest,login,passwordHash,reject,secret} from "./auth.mjs";

const categories={noun:"名词",verb:"动词",prep:"介词",phrase:"固定搭配",adj:"形容词",adv:"副词",conj:"连词",pron:"代词",det:"限定词"};
const directions={"en-de":"英语 → 德语","de-en":"德语 → 英语","de-form":"德语词形"};
const options={...resources.filters,category:["全部类型",...Object.values(categories)],direction:Object.values(directions),level:["全部等级","A1","A2","B1","B2"],noun_mode:["全部题型","只填冠词","只填复数"]};
const defaults=Object.fromEntries(Object.entries(options).map(([k,v])=>[k,v[0]]));
function practiceFilters(saved){
  const filters={...defaults,...saved};
  if(filters.noun_mode==="正常题型")filters.noun_mode=defaults.noun_mode;
  if(filters.direction===directions["de-form"])filters.category=categories.noun;
  return filters;
}
const date=()=>new Date(Date.now()+8*3600000).toISOString().slice(0,10);
const fold=s=>s.normalize("NFC").trim().replace(/\s+/gu," ").toLowerCase().replaceAll("ß","ss");
const response=x=>Response.json(x,{headers:{"Cache-Control":"no-store"}});
const mistakesSQL="WITH p AS (SELECT card,direction,max(seq) AS seq,sum(correct=0) AS errors FROM events WHERE owner=? AND correct IS NOT NULL GROUP BY card,direction) SELECT cards.*,p.direction,p.errors,e.response FROM p JOIN events e ON e.seq=p.seq JOIN cards ON cards.id=p.card WHERE e.correct=0";
async function stats(db,owner){
  const [day,pending]=await db.batch([
    db.prepare("SELECT count(correct) today,coalesce(sum(correct),0) correct FROM events WHERE owner=? AND day=?").bind(owner,date()),
    db.prepare("SELECT count(*) n FROM ("+mistakesSQL+")").bind(owner)]);
  return {...day.results[0],pending:pending.results[0].n};
}
function shuffle(list){for(let i=list.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[list[i],list[j]]=[list[j],list[i]];}return list;}
async function question(db,deck,index){
  if(index>=deck.length)return null;
  const [id,dir]=deck[index];
  const c=await db.prepare("SELECT * FROM cards WHERE id=?").bind(id).first();
  if(!c)return {index,cue:"此题已移除",prompt:"请跳过此题。",options:[],kind:"词条",direction:directions[dir]};
  let cue=c.german,prompt=c.prompt,choices=[];
  if(dir==="de-en"){
    const others=await db.prepare("SELECT DISTINCT english FROM cards WHERE category=? AND coalesce(tense,'')='' AND english<>'' AND english NOT IN (SELECT english FROM cards WHERE german=?) ORDER BY random() LIMIT 2").bind(c.category,c.german).all();
    if(others.results.length) choices=shuffle([c.english,...others.results.map(v=>v.english)]);
    prompt=choices.length?"请选择对应的英语释义。":"写出对应的英语释义。";
  }else cue=c.mode==="正常题型"?c.english:c.german.replace(/^(der|die|das) /u,"");
  return {index,cue,prompt:prompt||"写出对应的德语。",options:choices,kind:categories[c.category],direction:directions[dir]};
}
async function start(db,name,d){
  let deck;
  if(d.review){
    let rows=(await db.prepare(mistakesSQL).bind(name).all()).results;
    if(d.review!=="all")rows=rows.filter(c=>c.id===d.review[0]&&c.direction===d.review[1]);
    deck=rows.map(c=>[c.id,c.direction]);
  }else{
    const f=practiceFilters(d.filters);
    if(!d.filters||Object.keys(options).some(k=>!options[k].includes(f[k])))reject("练习条件无效。");
    const dir=Object.keys(directions).find(k=>directions[k]===f.direction);
    const where=[],params=[];
    if(dir==="de-form"){
      if(f.noun_mode===defaults.noun_mode)where.push("mode IN ('只填冠词','只填复数')");
      else {where.push("mode=?");params.push(f.noun_mode);}
    }else where.push("english<>''");
    if(f.level!==defaults.level){where.push("id IN (SELECT card FROM card_levels WHERE level=?)");params.push(f.level);}
    if(f.category!==defaults.category){where.push("category=?");params.push(Object.keys(categories).find(k=>categories[k]===f.category));}
    if(dir==="en-de")where.push("mode='正常题型'");
    if(dir==="en-de"&&f.category==="动词")for(const k of ["tense","person"])if(f[k]!==defaults[k]){where.push(k+"=?");params.push(f[k]);}
    // Translation back to English uses each verb's meaning card. Mixed rounds
    // give infinitives and conjugations separate shares alongside other types.
    const mixed=f.category===defaults.category;
    const pool=dir==="de-en"
      ? "SELECT min(id) id,category,0 AS conjugation FROM cards WHERE "+where.join(" AND ")+" AND coalesce(tense,'')='' GROUP BY category,german,english"
      : "SELECT id,category,tense<>'' AS conjugation FROM cards WHERE "+where.join(" AND ");
    const sql=mixed
      ? "SELECT id FROM ("+pool+") ORDER BY row_number() OVER (PARTITION BY category,conjugation ORDER BY random()),random() LIMIT 100"
      : pool+" ORDER BY random() LIMIT 100";
    deck=(await db.prepare(sql).bind(...params).all()).results.map(c=>[c.id,dir]);
    if(mixed)shuffle(deck);
    await db.prepare("UPDATE users SET filters=? WHERE name=?").bind(JSON.stringify(f),name).run();
  }
  const id=crypto.randomUUID();
  await db.batch([db.prepare("DELETE FROM rounds WHERE owner=? AND created<unixepoch()-604800").bind(name),
    db.prepare("INSERT INTO rounds VALUES (?,?,?,unixepoch())").bind(id,name,JSON.stringify(deck))]);
  return {round:id,total:deck.length,question:await question(db,deck,0)};
}
async function submit(db,name,d,skip){
  const r=await db.prepare("SELECT deck FROM rounds WHERE id=? AND owner=?").bind(d.round,name).first();
  if(!r)reject("本轮已结束，请重新开始。");
  const deck=JSON.parse(r.deck),i=d.index;
  if(!Number.isInteger(i)||i<0||i>=deck.length)reject("题号无效。");
  const [id,dir]=deck[i], c=await db.prepare("SELECT * FROM cards WHERE id=?").bind(id).first();
  const accepted=!c?[]:dir==="de-en"?[c.english]:(c.answer||c.german).split("|");
  if(!skip&&(!c||typeof d.response!=="string"||!d.response.trim()))reject("请填写答案，或跳过本题。");
  const ok=skip?null:Number(accepted.some(a=>fold(a)===fold(d.response)));
  await db.prepare("INSERT OR IGNORE INTO events(round,idx,owner,card,direction,day,response,correct) SELECT ?,?,?,?,?,?,?,? WHERE ?=(SELECT count(*) FROM events WHERE round=?)")
    .bind(d.round,i,name,id,dir,date(),skip?null:d.response,ok,i,d.round).run();
  const saved=await db.prepare("SELECT correct FROM events WHERE round=? AND idx=?").bind(d.round,i).first();
  if(!saved)reject("题目已变更，请重新进入练习。");
  const next=await question(db,deck,i+1);
  return {skipped:saved.correct===null,correct:!!saved.correct,answer:accepted.join(" / "),next,stats:await stats(db,name)};
}
async function handle(req,env){
  const url=new URL(req.url),db=env.DB;
  if(url.pathname==="/login")return Response.redirect(url.origin+"/login.html",302);
  if(!url.pathname.startsWith("/api/"))return new Response("Not found",{status:404});
  if(req.method!=="POST"||req.headers.get("X-Trainer")!=="web"||req.headers.get("Origin")!==url.origin)reject("请求无效",403);
  const body=await req.text();if(body.length>32768)reject("请求太大。",413);
  const d=JSON.parse(body),op=url.pathname.slice(5);
  if(op==="login")return login(db,d);
  const raw=(req.headers.get("Cookie")||"").match(/(?:^|;\s*)trainer=([0-9a-f]{40})(?:;|$)/)?.[1];
  const token=raw&&await digest(raw);
  const user=token&&await db.prepare("SELECT u.* FROM users u JOIN sessions s ON u.name=s.name WHERE s.token=? AND s.expires>unixepoch()").bind(token).first();
  if(!user)reject("请登录",401);
  const name=user.name;
  if(op==="state")return response({cloud:true,shared:true,admin:!!user.admin,username:name,nickname:user.nickname,library:"default",libraries:[["default","默认词库"]],categories,directions,filters:practiceFilters(JSON.parse(user.filters)),options,sections:Object.keys(resources.tables),theme:user.theme,stats:await stats(db,name)});
  if(op==="nickname"){
    if(typeof d.nickname!=="string")reject("昵称无效。");
    const nickname=d.nickname.trim();
    if([...nickname].length>24 || /[\u0000-\u001f\u007f]/u.test(nickname))reject("昵称最多 24 个字符，请使用单行文字。");
    await db.prepare("UPDATE users SET nickname=? WHERE name=?").bind(nickname,name).run();
    return response({nickname});
  }
  if(op==="logout"){await db.prepare("DELETE FROM sessions WHERE token=?").bind(token).run();return response({});}
  if(op==="theme"){await db.prepare("UPDATE users SET theme=? WHERE name=?").bind(d.theme==="dark"?"dark":"light",name).run();return response({});}
  if(op==="stats")return response(await stats(db,name));
  if(op==="reference")return response({table:resources.tables[d.section],books:[]});
  if(op==="mistakes")return response((await db.prepare(mistakesSQL+" ORDER BY p.seq DESC").bind(name).all()).results);
  if(op==="round")return response(await start(db,name,d));
  if(op==="answer"||op==="skip")return response(await submit(db,name,d,op==="skip"));
  if(!user.admin)reject("需要管理员权限",403);
  if(op==="reset-password"){
    const target=String(d.name||"").trim().toLowerCase();
    const temporary=secret(), salt=secret(), hash=await passwordHash(temporary,salt);
    const [changed]=await db.batch([
      db.prepare("UPDATE users SET pw=?,salt=?,initial=1,failures=0,window=0 WHERE name=? AND admin=0").bind(hash,salt,target),
      db.prepare("DELETE FROM sessions WHERE name IN (SELECT name FROM users WHERE name=? AND admin=0)").bind(target)
    ]);
    if(!changed.meta.changes)reject("找不到可重置的学员账号。");
    return response({name:target,temporary});
  }
  if(op==="invite"){
    const n=String(d.name).trim().toLowerCase();
    if(!/^[\p{L}\p{N}_.-]{2,40}$/u.test(n))reject("账号名无效");
    const temporary=secret(),salt=secret();
    const result=await db.prepare("INSERT OR IGNORE INTO users(name,salt,pw) VALUES(?,?,?)").bind(n,salt,await passwordHash(temporary,salt)).run();
    if(!result.meta.changes)reject("账号已存在");
    return response({name:n,temporary});
  }
  if(op==="cards"){
    const term=String(d.term||"").trim(),cat=d.category||"",where=" WHERE (?='' OR category=?) AND (?='' OR instr(lower(english||' '||german||' '||prompt||' '||answer),lower(?))>0)";
    const args=[cat,cat,term,term];
    const count=(await db.prepare("SELECT count(*) n FROM cards"+where).bind(...args).first()).n;
    const offset=Math.max(0,Math.min(Number(d.offset)||0,Math.floor(Math.max(0,count-1)/100)*100));
    const rows=(await db.prepare("SELECT * FROM cards"+where+" ORDER BY rowid LIMIT 100 OFFSET ?").bind(...args,offset).all()).results;
    return response({count,rows,offset});
  }
  if(op==="save-card"){
    const c=d.card;
    if(!Object.hasOwn(categories,c.category)||!c.german?.trim())reject("请填写德语词条。");
    const id=c.id||crypto.randomUUID(),answer=c.answer||c.german;
    const mode=c.category!=="noun"?"正常题型":id.endsWith(".article")||["der","die","das"].includes(answer)?"只填冠词":id.endsWith(".bareplural")||c.prompt?.includes("只填复数")?"只填复数":"正常题型";
    if(!c.english?.trim() && mode==="正常题型")reject("请填写英语释义。");
    await db.prepare("INSERT INTO cards VALUES(?,?,?,?,?,?,'','',?) ON CONFLICT(id) DO UPDATE SET category=excluded.category,english=excluded.english,german=excluded.german,prompt=excluded.prompt,answer=excluded.answer,mode=excluded.mode").bind(id,c.category,c.english||"",c.german,c.prompt||"",answer,mode).run();
    return response({id});
  }
  if(op==="delete-card"){await db.prepare("DELETE FROM cards WHERE id=?").bind(d.id).run();return response({});}
  reject("未知操作",404);
}
export default {async fetch(req,env){try{return await handle(req,env);}catch(e){if(!e.status)console.error(e.message);return Response.json({error:e.status?e.message:"请求未完成，请重试。"},{status:e.status||500});}}};
