// This module runs in a dedicated browser worker. Only model assets are fetched.
import { env, pipeline, TextStreamer } from "./transformers.min.js";

env.allowLocalModels = false;
env.backends.onnx.wasm.wasmPaths = new URL("./",self.location.href).href;
env.backends.onnx.wasm.numThreads = 1;
const model = "onnx-community/Qwen2.5-0.5B-Instruct";
let generator;
self.onmessage = async ({data:{messages,limit}}) => {
  try {
    if (!generator) {
      generator = await pipeline("text-generation",model,{
        device:"wasm",dtype:"q8",
        revision:"22942cb7d7ba4cc81bb4673549ca4d4614469b5e",
        progress_callback(event) {
          if (event.status==="progress" && event.file.endsWith(".onnx") && event.total)
            postMessage({status:"Loading AI on this device · "+Math.round(event.loaded/event.total*100)+"%"});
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
