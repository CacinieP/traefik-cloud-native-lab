import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import assert from "node:assert/strict";

const html = readFileSync(new URL("../playground/index.html", import.meta.url), "utf8");
const source = html.match(/<script id="engine">([\s\S]*?)<\/script>/)[1];
const predict = runInNewContext(source + "\npredict");
const pathOptions = html.split('<select id="path">')[1].split("</select>")[0];
const paths = Array.from(pathOptions.matchAll(/<option>([^<]+)<\/option>/g), match => match[1]);
const defaults = { mode:"compose", scheme:"http", host:"shop.localhost", path:"/api/orders?id=42", preview:"" };
const route = overrides => predict({ ...defaults, ...overrides });

for (const mode of ["compose", "k8s"]) {
  const prefix = mode === "k8s" ? "shop-" : "";
  assert.equal(route({mode}).upstream, "/orders?id=42");
  assert.equal(route({mode, preview:"green"}).steps[3], prefix + "green");
  assert.equal(route({mode, preview:"Green"}).steps[3], prefix + "blue");
  assert.equal(route({mode, path:"/apiary"}).status, "HTTP 404");
  assert.equal(route({mode, path:"/api"}).upstream, "/");
  assert.equal(route({mode, path:"/split"}).steps[3], "4 ∶ 1");
  assert.equal(route({mode, host:"other.localhost"}).status, "HTTP 404");
}
assert.equal(route({scheme:"https",host:"other.localhost"}).status, "TLS 失败");
assert.equal(route({mode:"k8s",path:"/limited"}).status, "HTTP 404");
assert.equal(route({path:"/limited"}).status, "200 → 429");
let count = 0;
for (const path of paths) for (const mode of ["compose", "k8s"]) {
  for (const scheme of mode === "k8s" ? ["http"] : ["http", "https"]) {
    for (const host of ["shop.localhost", "other.localhost"]) for (const preview of ["", "green", "Green"]) {
      const {cmd, steps} = route({mode, path, scheme, host, preview});
      assert.equal(steps.length, 4);
      assert.ok(!cmd.includes("undefined"));
      if (scheme === "https") {
        assert.ok(cmd.includes("--resolve " + host + ":18443:127.0.0.1"));
        assert.ok(cmd.includes("--cacert .lab/tls/shop.crt"));
      } else {
        const port = mode === "k8s" ? 18090 : 18080;
        assert.ok(cmd.includes("http://127.0.0.1:" + port + path));
      }
      ++count;
    }
  }
}
console.log("✓ 离线推演的路由边界与 " + count + " 种请求组合的本机地址");
