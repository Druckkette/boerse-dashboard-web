// Inputs: extracted NYSE/Nasdaq archives (see public/company-logos/SOURCES.txt)
// and a UTF-8 ticker|company name export of the public US equity universe.
// All files are local. Never query external services with portfolio data.
import fs from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import sharp from "sharp";

const [nyse, nasdaq, universe] = process.argv.slice(2);
if (!universe) throw new Error("Expected NYSE directory, Nasdaq directory and US universe file");
const names = new Map((await fs.readFile(universe,"utf8")).trim().split(/\r?\n/).map(row=>row.split("|")));
const normalize = s => s.toLowerCase().replace(/[^a-z0-9]/g, "");
// Extra listings and issuer renames checked separately.
const extra = new Set("ARM ASML BABA BNTX BRK.A BRK.B GE JPM MELI MSTR NVO RACE RKLB SAP SHOP TD TSM XOM".split(" "));
const logos = new Map();
for (const source of [nyse,nasdaq]) {
  const rows = JSON.parse(await fs.readFile(path.join(source,"without_logo.json"),"utf8"));
  for (const {symbol,name} of rows) {
    if (!/^[A-Z]{1,5}(?:\.[AB])?$/.test(symbol) || logos.has(symbol)) continue;
    const listed = normalize(names.get(symbol) || "");
    if (!extra.has(symbol) && (!normalize(name) || !listed.startsWith(normalize(name)))) continue;
    const file = path.join(source,"logos","_"+symbol+".png");
    const content = await fs.readFile(file).catch(()=>null);
    if (!content) continue;
    const {format,width,height} = await sharp(content).metadata();
    if (format !== "png" || width !== 56 || height !== 56) continue;
    logos.set(symbol,content);
  }
}
// Group common tickers to avoid loading a separate file for each holding.
const popular = "NVDA AAPL MSFT AMZN META GOOGL GOOG TSLA AMD AVGO PLTR TSM ASML NFLX ORCL V MA JPM COST WMT ADBE SAP INTC MU ARM ANET CRM COIN QCOM AMAT LLY NVO SMCI PANW CRWD APP".split(" ");
const symbols = [...new Set([...popular,...Array.from(logos.keys()).sort()])].filter(s=>logos.has(s));
const sheets=[];
const side=6, cell=56, size=side*side;
await fs.mkdir("public/company-logos",{recursive:true});
for(let start=0; start<symbols.length; start+=size) {
  const tickers=symbols.slice(start,start+size);
  const bytes=await sharp({create:{width:side*cell,height:side*cell,channels:3,background:"#fff"}})
    .composite(tickers.map((symbol,i)=>({input:logos.get(symbol),top:Math.floor(i/side)*cell,left:i%side*cell})))
    .webp({lossless:true,effort:4}).toBuffer();
  const id=createHash("sha256").update(bytes).digest("hex").slice(0,12);
  await fs.writeFile("public/company-logos/"+id+".webp",bytes);
  sheets.push([id,tickers.join(" ")]);
}
await fs.writeFile("src/components/studio/logo-sheets.json","[\n"+sheets.map(s=>"  "+JSON.stringify(s)).join(",\n")+"\n]\n");
console.log(symbols.length,"symbols,",sheets.length,"sheets");
