// Only same-origin calls. All file contents and prompts stay on the app server.
let account;
const fragment = window.location.hash.slice(1);
export const setupKey = /^[a-f0-9]{64}$/i.test(fragment) ? fragment : "";
if (setupKey) window.history.replaceState(null, "", "/");

export function chatLink(id) {
  return window.location.origin + "/#chat=" + encodeURIComponent(id);
}
export function linkedChat() {
  return new URLSearchParams(window.location.hash.slice(1)).get("chat");
}
export function showChatAddress(id) {
  window.history.replaceState(null, "", id ? chatLink(id) : "/");
}
export function clearAccount() {
  account = null;
}
async function post(path, data, options = {}) {
  const { raw, headers, signal } = options;
  const res = await fetch("/" + path, {
    method: "POST",
    redirect: "error",
    signal,
    headers: {
      "Content-Type": "application/json",
      "X-Sentinel": "local",
      ...(account ? { "X-Sentinel-Account": account } : {}),
      ...headers,
    },
    body: raw ?? JSON.stringify(data ?? {}),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw Object.assign(
      new Error(detail.error || "Connection failed. Reload to try again."),
      { status: res.status },
    );
  }
  return res;
}
export async function api(path, data, options) {
  return (await post(path, data, options)).json();
}
export async function connect() {
  const info = await api("state");
  account = info.user.id;
  return info;
}
export async function upload(chat, file, signal, progress, visionModel) {
  const response = await post("upload", null, {
    raw: file,
    signal,
    headers: {
      "Content-Type": "application/octet-stream",
      "X-Chat": chat,
      ...(progress ? { "X-Visual-Scan": "1", "X-Vision-Model": encodeURIComponent(visionModel || "") } : {}),
      "X-Name": encodeURIComponent(file.name),
    },
  });
  return progress ? packets(response, p => progress(p.status)) : response.json();
}
export async function ask(request, signal, onPacket) {
  const res = await post("ask", request, { signal });
  return packets(res, onPacket);
}
async function packets(res, onPacket) {
  let pending = "";
  for await (const chunk of res.body.pipeThrough(new TextDecoderStream())) {
    const packets = (pending + chunk).split("\n");
    pending = packets.pop();
    for (const line of packets) {
      if (!line.trim()) continue;
      const packet = JSON.parse(line);
      if (packet.error === "Choose an answer mode.")
        throw new Error("The running SENTINEL server is out of date. Restart it with npm start, then refresh this page.");
      if (packet.error) throw new Error(packet.error);
      if (packet.pair || packet.added) return packet;
      onPacket(packet);
    }
  }
  throw new Error(
    "The response was interrupted. Reopen this chat to check what was saved.",
  );
}
export function download(title, messages) {
  const transcript = messages
    .map((m) =>
      [
        (m.role === "user" ? "You" : "Sentinel") +
          (m.kind ? " · " + m.kind : ""),
        ...(m.files || []).map((f) => f.name),
        m.text,
        ...(m.cites || []).map(
          (c, i) =>
            "[" + (i + 1) + "] " + c.name + " · " + c.location + "\n" + c.quote,
        ),
      ].join("\n"),
    )
    .join("\n\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([title + "\n\n" + transcript], {
      type: "text/plain;charset=utf-8",
    }),
  );
  a.download =
    "Sentinel-" + title.replace(/[^\p{L}\p{N} -]/gu, "").slice(0, 54) + ".txt";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
