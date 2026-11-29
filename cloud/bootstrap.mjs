import {writeFileSync} from "node:fs";
import {secret,passwordHash} from "./auth.mjs";
const [file,name="admin"]=process.argv.slice(2);
if (!file || !/^[a-z0-9_-]{2,40}$/.test(name)) throw Error("Usage: node bootstrap.mjs bootstrap-admin.sql admin");
const temporary=secret(),salt=secret(),hash=await passwordHash(temporary,salt);
writeFileSync(file,"INSERT INTO users(name,salt,pw,admin) VALUES ('"+name+"','"+salt+"','"+hash+"',1);\n",{flag:"wx",mode:0o600});
console.log(temporary);
