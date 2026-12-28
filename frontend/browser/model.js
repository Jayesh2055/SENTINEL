// This module runs in a dedicated browser worker. Only model assets are fetched.
import { env, pipeline, TextStreamer } from "./transformers.min.js";

env.allowLocalModels = false;
env.backends.onnx.wasm.wasmPaths = new URL("./",self.location.href).href;
env.backends.onnx.wasm.numThreads = 1;
const model = "HuggingFaceTB/SmolLM2-135M-Instruct";
let generator;
self.onmessage = async ({data:{messages,limit}}) => {
  try {
    if (!generator) {
      let lastPercent = -1;
      generator = await pipeline("text-generation",model,{
        device:"wasm",dtype:"q8",
        revision:"12fd25f77366fa6b3b4b768ec3050bf629380bac",
        progress_callback(event) {
          if (event.status !== "progress" || !event.file?.endsWith(".onnx")) return;
          const percent = Math.min(100, Math.round(event.loaded / (event.total || 137147981) * 100));
          if (percent === lastPercent) return;
          lastPercent = percent;
          postMessage({status:percent === 100 ? "Starting AI on this device…" : "Loading AI on this device · "+percent+"%"});
        }
      });
    }
    postMessage({status:"Generating on this device…"});
    const streamer = new TextStreamer(generator.tokenizer,{
      skip_prompt:true,skip_special_tokens:true,callback_function:delta => postMessage({delta})
    });
    const output = await generator(messages,{max_new_tokens:limit,do_sample:false,streamer});
    const text = output[0].generated_text.at(-1).content.trim();
    if (!text) throw new Error();
    postMessage({text});
  } catch {
    postMessage({failed:true});
  }
};
