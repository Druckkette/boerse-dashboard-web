// Run on the operator Mac with Node 22+. Uses only randomly created, disposable accounts.
import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
// Disposable local test cluster only. Never seed or mutate live accounts.
const beta = "http://localhost:13936";
const random = () => randomBytes(18).toString("hex");
const operator={};
async function manage(input) {
  return call(operator,"admin/accounts",input);
}
async function call(actor,path,data,expected=200,method=data?"POST":"GET") {
  const headers = {origin:beta,"content-type":"application/json"};
  if (actor?.cookie) headers.cookie=actor.cookie;
  if (actor?.id) headers["x-member-context"]=actor.id;
  const res = await fetch(beta+"/api/v1/"+path,{method,headers,body:JSON.stringify(data),redirect:"error"});
  assert.equal(res.status,expected,method+" "+path+" returned "+res.status);
  const cookie=res.headers.get("set-cookie");
  if (cookie && actor) {
    for (const attr of ["HttpOnly","Secure","SameSite=Lax"]) assert.ok(cookie.toLowerCase().includes(attr.toLowerCase()),attr);
    actor.cookie=cookie.split(";")[0];
  }
  return res.json();
}
const created = [];
async function invite(){
  const email="smoke-"+random()+"@example.invalid";
  const {link}=await manage({action:"invite",email,name:"Beta-Funktionstest"});
  created.push(email);
  const token=link.split("#invite=")[1];
  assert.ok(token);
  const credentials={email,token,password:random()};
  const user={email};
  await call(null,"account/login",{email,password:credentials.password},401);
  await call(user,"account/login",credentials);
  await call(null,"account/login",credentials,401);
  user.id=(await call(user,"account/me")).id;
  user.password=credentials.password;
  return user;
}
assert.ok(process.env.LAB_OWNER_PASSWORD);
await call(operator,"account/login",{email:"1@example.invalid",password:process.env.LAB_OWNER_PASSWORD});
const profile=await call(operator,"account/me");
assert.equal(profile.is_admin,true);
operator.id=profile.id;
try {
  await call(null,"portfolio/positions",undefined,401);
  const a=await invite(), b=await invite();
  console.log("Activation only by invitation, single-use links and secure cookies OK");
  await call(a,"admin/accounts",undefined,403);
  const design=(await call(a,"account/me")).design;
  assert.ok(["product","studio"].includes(design));
  await call(a,"account/me",{design:"journal"},200,"PATCH");
  assert.equal((await call(a,"account/me")).design,"journal");
  assert.equal((await call(b,"account/me")).design,design);
  await call(a,"account/me",{design:"studio"},200,"PATCH");
  await call({...a,id:b.id},"portfolio/positions",undefined,401);
  await call(a,"settings/database-target",undefined,403);
  const desktop=await call(a,"desk/state");
  await call(a,"desk/accounts?revision="+desktop.revision,{name:"Testkonto",currency:"EUR"});
  const watch=await call(a,"desk/state");
  await call(a,"desk/watchlists?revision="+watch.revision,{name:"Testliste",items:[]});
  const imported=await call(a,"portfolio/imports/positions",{content:"ticker,shares,entry_price\nMSFT,2,100\n",dry_run:false});
  assert.equal(imported.rows_imported,1);
  const defaults=await call(b,"settings");
  assert.equal(defaults.market_ampel_logic,"ibd");
  const baseline=defaults.risk_per_position_pct;
  const changed=baseline===1?0.5:1;
  await call(a,"settings",{risk_per_position_pct:changed},200,"PATCH");
  assert.equal((await call(a,"settings")).risk_per_position_pct,changed);
  assert.equal((await call(a,"settings")).market_ampel_logic,"ibd");
  await call(a,"settings",{market_ampel_logic:"current"},200,"PATCH");
  assert.equal((await call(a,"settings")).market_ampel_logic,"current");
  assert.equal((await call(b,"settings")).market_ampel_logic,"ibd");
  assert.equal((await call(b,"settings")).risk_per_position_pct,baseline);
  assert.equal((await call(a,"portfolio/positions")).positions.length,1);
  assert.equal((await call(b,"portfolio/positions")).positions.length,0);
  assert.ok(JSON.stringify(await call(a,"desk/state")).includes("Testliste"));
  assert.ok(!JSON.stringify(await call(b,"desk/state")).includes("Testliste"));
  assert.ok(!JSON.stringify(await call(b,"desk/state")).includes("Testkonto"));
  console.log("Import, separate positions, secondary portfolios, watchlists and settings OK");
  const prior={...a};
  const next=random();
  await call(a,"account/password",{password:a.password,new_password:next});
  await call(prior,"account/me",undefined,401);
  await call(a,"account/me");
  const reset=(await manage({action:"link",id:a.id})).link.split("#reset=")[1];
  await manage({action:"revoke",id:a.id});
  await call(null,"account/login",{email:a.email,password:random(),token:reset},401);
  const current=(await manage({action:"link",id:a.id})).link.split("#reset=")[1];
  const fresh={};
  await call(fresh,"account/login",{email:a.email,password:random(),token:current});
  await call(a,"account/me",undefined,401);
  await manage({action:"disable",id:a.id});
  await call(fresh,"account/me",undefined,401);
  await manage({action:"enable",id:a.id});
  await call(fresh,"account/me",undefined,401);
  await call(b,"account/logout",{});
  await call(b,"account/me",undefined,401);
  console.log("Password change, revoked links, reset, lockout and logout OK");
} finally {
  for (const row of await manage()) {
    if (!created.includes(row.email)) continue;
    await manage({action:"disable",id:row.id});
    await manage({action:"delete",id:row.id,email:row.email});
  }
}
