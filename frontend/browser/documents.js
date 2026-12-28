import { unzipSync, strFromU8 } from "fflate";

export const formats = ["pdf","pptx","txt","md","csv","json"];
const maxPages = 100;
const tooLong = () => new Error("Split this file into documents of up to 100 pages or slides.");
const normalized = text => text.replace(/\s+/g, " ").trim();

async function pdfPages(bytes, signal) {
  const pdf = await import("./pdf.min.mjs");
  pdf.GlobalWorkerOptions.workerSrc = new URL("./pdf.worker.min.mjs", document.baseURI).href;
  const task = pdf.getDocument({ data:bytes, isEvalSupported:false, useWorkerFetch:false, disableFontFace:true });
  const cancel = () => task.destroy();
  signal.addEventListener("abort", cancel, {once:true});
  try {
    const doc = await task.promise;
    if (doc.numPages > maxPages) throw tooLong();
    const pages = [];
    for (let i = 1; i <= doc.numPages; i++) {
      signal.throwIfAborted();
      const page = await doc.getPage(i);
      const items = (await page.getTextContent()).items;
      pages.push({location:"Page "+i, text:normalized(items.map(t => t.str).join(" "))});
      page.cleanup();
    }
    return pages;
  } finally {
    signal.removeEventListener("abort",cancel);
    await task.destroy();
  }
}

function slidePages(bytes) {
  let budget = 16 * 1024 * 1024;
  const parts = unzipSync(bytes, {filter(entry) {
    if (!/^ppt\/(?:slides\/slide\d+\.xml|presentation\.xml|_rels\/presentation\.xml\.rels)$/.test(entry.name)) return false;
    budget -= entry.originalSize;
    if (budget < 0 || entry.originalSize > 2_000_000) throw new Error("This deck is too large. Export it as a PDF.");
    return true;
  }});
  const elements = (node,name) => Array.from(node.getElementsByTagNameNS("*",name));
  function xml(path) {
    if (!parts[path]) throw new Error("Incomplete presentation. Try exporting as PDF.");
    const text = strFromU8(parts[path]);
    if (/<!DOCTYPE|<!ENTITY/i.test(text)) throw new Error("Unsupported presentation format.");
    const doc = new DOMParser().parseFromString(text,"application/xml");
    if (doc.querySelector("parsererror")) throw new Error("Invalid slide XML.");
    return doc;
  }
  const relationships = new Map(elements(xml("ppt/_rels/presentation.xml.rels"), "Relationship")
    .map(r => [r.getAttribute("Id"),r.getAttribute("Target")]));
  const order = elements(xml("ppt/presentation.xml"),"sldId");
  if (order.length > maxPages) throw tooLong();
  return order.map((s,i) => {
    const id = Array.from(s.attributes).find(a => a.localName === "id" && a.namespaceURI)?.value;
    const target = relationships.get(id) || "";
    if (!/^(?:\/ppt\/)?slides\/slide\d+\.xml$/.test(target)) throw new Error("Could not verify slide order.");
    const doc = xml(target.startsWith("/") ? target.slice(1) : "ppt/"+target);
    return {location:"Slide "+(i+1), text:normalized(elements(doc,"t").map(el=>el.textContent).join(" "))};
  });
}

export async function readDocument(file,signal) {
  if (file.size > 16*1024*1024) throw new Error("Choose a file up to 16 MB for browser processing.");
  const bytes = new Uint8Array(await file.arrayBuffer());
  signal.throwIfAborted();
  let pages;
  if (/\.pdf$/i.test(file.name)) pages = await pdfPages(bytes,signal);
  else if (/\.pptx$/i.test(file.name)) pages = slidePages(bytes);
  else {
    const lines = new TextDecoder("utf-8",{fatal:true}).decode(bytes).split(/\r?\n/);
    pages = [];
    for (let i=0;i<lines.length;i+=60) pages.push({
      location:"Lines "+(i+1)+"–"+Math.min(i+60,lines.length), text:normalized(lines.slice(i,i+60).join(" "))
    });
  }
  if (!pages.some(p => p.text)) throw new Error("No readable text. Image-only documents need the full app’s OCR.");
  if (pages.reduce((n,p)=>n+p.text.length,0)>850000) throw new Error("Split this file into smaller documents.");
  return pages;
}

const words = s => (s.toLowerCase().match(/[\p{L}\p{N}]+/gu) || []).filter(w =>
  w.length > 1 && !/^(the|and|of|in|it|to|what|how|did|this|from|is|was|are|that|my|file|document|slides?|pages?|can|you|me|about|when|where|which|on|for|with)$/.test(w));

export function excerpts(files,question,previous) {
  const refs = [...question.matchAll(/\b(?:slide|page)s?\s*#?\s*(\d+)(?:\s*(?:-|–|to|through)\s*(\d+))?/gi)];
  const terms = new Set(words(question));
  const history = new Set(words(previous || ""));
  const hits = [];
  for (const file of files) {
    for (const page of file.pages) {
      if (refs.length) {
        const n = Number(page.location.match(/^(?:Slide|Page) (\d+)/)?.[1]);
        if (!refs.some(([,a,b]) => +a <= n && n <= +(b||a))) continue;
      }
      for (const sentence of page.text.split(/(?<=[.!?])\s+/u)) {
        for (let i=0;i<sentence.length;i+=500) {
          const quote = sentence.slice(i,i+500);
          let score=0;
          for (const word of new Set(words(quote))) {
            if (terms.has(word)) score+=4;
            else if (history.has(word)) score+=0.15;
          }
          if (score>=4 || refs.length || (!terms.size && score>0))
            hits.push({name:file.name, location:page.location, quote, score});
        }
      }
    }
  }
  return hits.sort((a,b)=>b.score-a.score).slice(0,5).map(({score,...source})=>source);
}
