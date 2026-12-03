// Tiny Chrome DevTools Protocol helper.
// Usage: bin/cdp <command> [arg]
//   goto <url>          navigate the first tab
//   shot <file.png>     screenshot the first tab
//   eval <js>           evaluate JS in the page, print result
import { writeFileSync } from "node:fs";

const [cmd, arg] = process.argv.slice(2);
const tabs = await (await fetch("http://127.0.0.1:9222/json")).json();
const tab = tabs.find((t) => t.type === "page");
if (!tab) throw new Error("no page tab");

const ws = new WebSocket(tab.webSocketDebuggerUrl);
let id = 0;
const pending = new Map();
ws.onmessage = (e) => {
  const msg = JSON.parse(e.data);
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id);
    pending.delete(msg.id);
    msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
  }
};
const send = (method, params = {}) =>
  new Promise((resolve, reject) => {
    pending.set(++id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
await new Promise((r) => (ws.onopen = r));

if (cmd === "goto") {
  await send("Page.enable");
  await send("Page.navigate", { url: arg });
  await new Promise((r) => setTimeout(r, 3000));
  console.log("navigated:", arg);
} else if (cmd === "shot") {
  const { data } = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(arg, Buffer.from(data, "base64"));
  console.log("saved", arg);
} else if (cmd === "eval") {
  const { result } = await send("Runtime.evaluate", { expression: arg, returnByValue: true, awaitPromise: true, userGesture: true });
  console.log(JSON.stringify(result.value, null, 2));
} else {
  console.log("unknown command");
}
ws.close();
