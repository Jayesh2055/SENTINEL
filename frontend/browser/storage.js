// One IndexedDB transaction per mutation, so a late answer cannot restore a deleted chat.
let database;
export async function transaction(mode,operation) {
  database ||= new Promise((resolve,reject)=>{
    const req = indexedDB.open("sentinel-web:"+location.pathname,1);
    req.onupgradeneeded = ()=>req.result.createObjectStore("chats",{keyPath:"chat"});
    req.onerror = ()=>reject(new Error("Enable browser storage to open this workspace."));
    req.onsuccess = ()=>resolve(req.result);
  });
  const db = await database;
  return new Promise((resolve,reject)=>{
    const tx=db.transaction("chats",mode);
    let result;
    tx.oncomplete=()=>resolve(result);
    tx.onabort=()=>reject(new Error("Could not save this chat. Check available browser storage."));
    operation(tx.objectStore("chats"),value=>{result=value;},err=>{reject(err);tx.abort();});
  });
}
export function list() {
  return transaction("readonly",(store,done)=>{
    const rows=[];
    const req=store.openCursor();
    req.onsuccess=()=>{
      const cursor=req.result;
      if (!cursor) return done(rows.sort((a,b)=>b.pin-a.pin || b.updated-a.updated));
      const {chat,title,pin,updated}=cursor.value;
      rows.push({id:chat,title,pin,updated});
      cursor.continue();
    };
  });
}
export function read(id,update) {
  return transaction(update ? "readwrite":"readonly",(store,done,fail)=>{
    const req=store.get(id);
    req.onsuccess=()=>{
      const chat=req.result;
      if (!chat) return fail(Object.assign(new Error("Chat not found in this browser."),{status:404}));
      if (update) {
        try { update(chat);store.put(chat); }
        catch(err) { return fail(err); }
      }
      done(chat);
    };
  });
}
