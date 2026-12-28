let worker;
let accepted = false;

export function generate(messages,detail,signal,emit) {
  signal.throwIfAborted();
  if (!accepted) {
    accepted = window.confirm("Enable on-device AI? The first chat downloads about 160 MB from Hugging Face and this site. Your messages stay in this browser. File search works without the download.");
    if (!accepted) throw new Error("Download cancelled. Try sample notes or choose Source extracts to search a file.");
  }
  if (!worker) worker = new Worker("./model.js",{type:"module"});
  emit({status:"Loading on-device AI…"});
  return new Promise((resolve,reject)=>{
    const timer = setTimeout(failed,600000);
    function cleanup(stop=false) {
      clearTimeout(timer);
      signal.removeEventListener("abort",abort);
      worker.onmessage=worker.onerror=null;
      if (stop) {
        worker.terminate();
        worker=undefined;
      }
    }
    function abort() {
      cleanup(true);
      reject(new DOMException("Stopped","AbortError"));
    }
    function failed() {
      cleanup(true);
      reject(new Error("AI could not run. Check your connection and available memory, or use Source extracts without AI."));
    }
    signal.addEventListener("abort",abort,{once:true});
    worker.onerror=failed;
    worker.onmessage=({data})=>{
      if (data.failed) failed();
      else if (data.text) {
        cleanup();
        resolve(data.text);
      } else emit(data);
    };
    worker.postMessage({messages,limit:detail==="short"?96:detail==="detailed"?448:256});
  });
}
