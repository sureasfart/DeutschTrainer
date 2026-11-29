const enc = new TextEncoder();
const hex = bytes => Array.from(new Uint8Array(bytes), n=>n.toString(16).padStart(2,"0")).join("");
export const secret = () => hex(crypto.getRandomValues(new Uint8Array(20)));
export async function digest(text) {return hex(await crypto.subtle.digest("SHA-256",enc.encode(text)));}
export async function passwordHash(password,salt) {
  const key=await crypto.subtle.importKey("raw",enc.encode(password),"PBKDF2",false,["deriveBits"]);
  return hex(await crypto.subtle.deriveBits({name:"PBKDF2",salt:enc.encode(salt),hash:"SHA-256",iterations:100000},key,256));
}
export function reject(message,status=400) {throw Object.assign(new Error(message),{status});}
export async function login(db,d) {
  const name=String(d.name).trim().toLowerCase(), password=String(d.password);
  const now=Math.floor(Date.now()/1000);
  if(password.length>128) reject("密码无效。");
  const row=await db.prepare("UPDATE users SET failures=CASE WHEN window<=? THEN 1 ELSE failures+1 END,window=CASE WHEN window<=? THEN ? ELSE window END WHERE name=? AND (window<=? OR failures<10) RETURNING *").bind(now,now,now+120,name,now).first();
  if(!row || await passwordHash(password,row.salt)!==row.pw) reject("登录失败，请检查账号密码或稍后再试。");
  if(row.initial && !d.new) return Response.json({first:true});
  const token=secret();
  let activeHash=row.pw;
  if(row.initial) {
    if(typeof d.new!=="string" || d.new.length<8 || d.new.length>128 || d.new===password) reject("请另设 8 至 128 个字符的密码。");
    const salt=secret(),hash=await passwordHash(d.new,salt);
    const changed=await db.prepare("UPDATE users SET pw=?,salt=?,initial=0 WHERE name=? AND initial=1 AND pw=?").bind(hash,salt,name,row.pw).run();
    activeHash=hash;
    if(!changed.meta.changes) reject("密码已变更，请重新登录。");
  }
  const results=await db.batch([db.prepare("UPDATE users SET failures=0 WHERE name=? AND pw=?").bind(name,activeHash),
    db.prepare("DELETE FROM sessions WHERE expires<=?").bind(now),
    db.prepare("INSERT INTO sessions SELECT ?,name,? FROM users WHERE name=? AND pw=? AND initial=0").bind(await digest(token),now+604800,name,activeHash)]);
  if(!results[2].meta.changes) reject("密码已变更，请重新登录。");
  return Response.json({}, {headers:{"Set-Cookie":"trainer="+token+"; Path=/; HttpOnly; SameSite=Strict; Max-Age=604800; Secure","Cache-Control":"no-store"}});
}
