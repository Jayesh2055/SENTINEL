// Only this entry point replaces the local API and password form.
import { build } from "esbuild";
import { copyFile, mkdir, readFile, writeFile } from "node:fs/promises";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const web = resolve(root, "frontend");
const browser = resolve(web, "browser");
const out = resolve(root, "dist");
const repo = process.env.GITHUB_REPOSITORY ||
  (process.env.VERCEL_GIT_REPO_OWNER && process.env.VERCEL_GIT_REPO_SLUG ?
    process.env.VERCEL_GIT_REPO_OWNER + "/" + process.env.VERCEL_GIT_REPO_SLUG : "Jayesh2055/SENTINEL");
await mkdir(out, { recursive: true });
await build({
  entryPoints: [resolve(web, "src/main.jsx")], outfile: resolve(out, "ui.js"),
  bundle: true, minify: true, jsx: "automatic", loader: { ".txt": "text" },
  define: { __REPOSITORY__: JSON.stringify("https://github.com/" + repo) },
  plugins: [{ name: "browser-edition", setup(builder) {
    builder.onResolve({filter: /^\.\/api$/}, () => ({path:resolve(browser, "api.js")}));
    builder.onResolve({filter: /^\.\/Login$/}, () => ({path:resolve(browser, "Welcome.jsx")}));
    builder.onResolve({filter: /^\.\/pdf\.min\.mjs$/}, args => ({path:args.path,external:true}));
  }}],
});
const read = file => readFile(resolve(web,file),"utf8");
await writeFile(resolve(out,"style.css"),await read("style.css")+"\n"+await read("browser/browser.css"));
const html = (await read("index.html")).replaceAll('="/','="./')
  .replace("Sentinel · Private chat","Sentinel · Browser edition")
  .replace("<head>",'<head>\n    <meta name="referrer" content="no-referrer" />');
await writeFile(resolve(out,"index.html"),html);
await copyFile(resolve(browser,"model.js"),resolve(out,"model.js"));
for (const [pkg, files] of [
  ["@huggingface/transformers/dist",["transformers.min.js","ort-wasm-simd-threaded.jsep.mjs","ort-wasm-simd-threaded.jsep.wasm"]],
  ["pdfjs-dist/build",["pdf.min.mjs","pdf.worker.min.mjs"]],
]) {
  for (const file of files) await copyFile(resolve(browser,"node_modules",pkg,file),resolve(out,file));
}
const notices = [(await read("../README.md")).split("## Third-party notices")[1]];
for (const pkg of ["@huggingface/transformers","@huggingface/jinja","pdfjs-dist","fflate"]) {
  notices.push(pkg, await read("browser/node_modules/"+pkg+"/LICENSE"));
}
notices.push("ONNX Runtime Web",await read("browser/ONNX-RUNTIME-LICENSE.txt"));
await writeFile(resolve(out,"licenses.txt"),notices.join("\n\n"));
