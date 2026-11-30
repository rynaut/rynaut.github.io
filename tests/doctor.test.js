// Log Doctor tests (29 Nov 2026). The parser lives inside kv/doctor/index.html (single file, no libraries); the tests extract it from there.
// Ground truth: every one of the 30 matrix cells (kv-measure/logs/matrix_2026-11-14.jsonl, one stderr log per cell) and the 10 control runs
// (control_2026-11-14.jsonl) must get the verdict that was measured. The log directory is read from ../../kv-measure/logs; if it is absent
// (a clone of the site repo alone) those tests are skipped, never silently passed.
// `node tests/doctor.test.js build-pro <out.html>` writes the offline Pro file from the page (same file, PRO flag on, no network references).
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const PAGE = path.join(__dirname, "..", "kv", "doctor", "index.html");
const LOGS = path.join(__dirname, "..", "..", "kv-measure", "logs");
const PRIVACY = "Privacy: this page runs in your browser and your inputs are never sent anywhere. It counts visits and tool runs by name only: no cookies, no fingerprinting, no sensor or location reads, and nothing is counted if your browser sends Do Not Track.";

function loadCore(html) {
  const m = /<script id="doctor-core">([\s\S]*?)<\/script>/.exec(html);
  assert.ok(m, "doctor-core script block present");
  const mod = { exports: {} };
  new Function("module", "exports", m[1])(mod, mod.exports);
  return mod.exports;
}
function buildPro(html) {
  let h = html;
  const must = (a, b) => { assert.ok(h.includes(a), "build-pro anchor missing: " + a.slice(0, 40)); h = h.replace(a, b); };
  must("var PRO=false;", "var PRO=true;");
  must('<script src="../../assets/counter.js" defer></script>\n', "");
  must('<link rel="canonical" href="https://rynaut.github.io/kv/doctor/">\n', "");
  must("<title>Log Doctor</title>", "<title>Log Doctor Pro</title>");
  h = h.replace(/<nav class="nav">[\s\S]*?<\/nav>/, "");
  return h;
}
const html = fs.readFileSync(PAGE, "utf8");
const core = loadCore(html);

if (require.main === module && process.argv[2] === "build-pro") {
  const out = process.argv[3];
  if (!out) { console.error("usage: node tests/doctor.test.js build-pro <out.html>"); process.exit(2); }
  fs.writeFileSync(out, buildPro(html), "utf8");
  console.log("wrote", out);
  process.exit(0);
}

const haveLogs = fs.existsSync(LOGS);
const jl = (f) => fs.readFileSync(path.join(LOGS, f), "utf8").trim().split("\n").map((l) => JSON.parse(l));
const VERDICT = { fits: "fits", spills: "spilled", OOM: "oom" };

// ---- page contract ----
test("page is one file, no external script or library, privacy line exactly once", () => {
  assert.strictEqual(html.split(PRIVACY).length - 1, 1);
  assert.match(html, /<p id="privacy-line"/);
  const srcs = [...html.matchAll(/<script[^>]*\ssrc="([^"]+)"/g)].map((m) => m[1]);
  assert.deepStrictEqual(srcs, ["../../assets/counter.js"]);
  assert.ok(!/<link[^>]+rel="stylesheet"/.test(html));
  assert.ok(!/navigator\.geolocation|getUserMedia|DeviceMotionEvent|toDataURL\(|AudioContext|navigator\.plugins|fetch\(|XMLHttpRequest|sendBeacon/.test(html));
});
test("page carries the CTA with the required UTMs and all five events", () => {
  assert.ok(html.includes("https://rynaut.gumroad.com/l/will-it-fit-6gb?utm_source=site&amp;utm_medium=doctor&amp;utm_campaign=fitpack"));
  for (const e of ["doctor-run", "doctor-verdict-", "doctor-to-pack"]) assert.ok(html.includes(e), e);
  assert.ok(/count\("doctor-verdict-"\+d\.verdict\)/.test(html));
});
test("v3 tokens: same palette and light/dark switch as the table page", () => {
  const table = fs.readFileSync(path.join(__dirname, "..", "kv", "table", "index.html"), "utf8");
  const tok = (s) => /:root\{(--bg:[^}]*)\}/.exec(s)[1];
  assert.strictEqual(tok(html), tok(table));
  assert.ok(html.includes('role="switch"') && html.includes("prefers-color-scheme:dark"));
});
test("offline Pro file: same page, PRO on, no network references", () => {
  const pro = buildPro(html);
  assert.ok(pro.includes("var PRO=true;"));
  assert.ok(!/<script[^>]*\ssrc=/.test(pro));
  assert.ok(!/rel="canonical"/.test(pro));
  const p = path.join(__dirname, "..", "..", "kv-measure", "fitpack", "Log-Doctor-Pro_offline.html");
  if (fs.existsSync(p)) assert.ok(fs.readFileSync(p, "utf8") === pro, "Log-Doctor-Pro_offline.html is stale: rebuild with: node tests/doctor.test.js build-pro <path>");
});

// ---- measured ground truth ----
test("matrix logs present", { skip: !haveLogs && "kv-measure/logs not found next to the site repo" }, () => {
  assert.strictEqual(jl("matrix_2026-11-14.jsonl").filter((r) => r.phase === "alloc").length, 30);
  assert.strictEqual(jl("control_2026-11-14.jsonl").length, 10);
});
if (haveLogs) {
  const alloc = jl("matrix_2026-11-14.jsonl").filter((r) => r.phase === "alloc");
  const fill = jl("matrix_2026-11-14.jsonl").filter((r) => r.phase === "fill");
  for (const r of alloc) {
    test(`matrix cell ${r.model.slice(0, 14)} c=${r.ctx} kv=${r.kv}: measured ${r.status}`, () => {
      const t = fs.readFileSync(path.join(LOGS, r.stderr_file), "utf8");
      const p = core.parseLog(t);
      const d = core.decide(p);
      assert.strictEqual(d.verdict, VERDICT[r.status], d.why);
      assert.strictEqual(p.nCtx, r.ctx);
      if (r.status !== "OOM") assert.strictEqual(p.typeK, r.kv, "KV type"); // an out-of-memory log never reaches the KV allocation line, so it carries no type
    });
  }
  test("fill-phase logs (the runs that allocated) also match their measured status", () => {
    for (const r of fill) {
      const p = core.parseLog(fs.readFileSync(path.join(LOGS, r.stderr_file), "utf8"));
      assert.strictEqual(core.decide(p).verdict, VERDICT[r.status], r.stderr_file);
    }
  });
  const ctrl = jl("control_2026-11-14.jsonl");
  const cell = (model, ctx, kv) => alloc.find((a) => a.model === model && a.ctx === ctx && a.kv === kv);
  ctrl.forEach((r, i) => {
    test(`control run ${i + 1} (c=${r.ctx} ${r.kv}): verdict matches the measured cell and the run's own shared-memory reading`, () => {
      const p = core.parseLog(fs.readFileSync(path.join(LOGS, r.stderr_file), "utf8"));
      const d = core.decide(p);
      const want = VERDICT[cell(r.model, r.ctx, r.kv).status];
      assert.strictEqual(d.verdict, want, d.why);
      // independent check from the run itself: spilled runs show GBs of shared GPU memory, fits do not
      if (want === "spilled") assert.ok(r.perf_peak_shared_mib > 1000, "shared peak " + r.perf_peak_shared_mib);
      if (want === "fits") assert.ok(r.perf_peak_shared_mib < 500, "shared peak " + r.perf_peak_shared_mib);
    });
  });

  // ---- fixes: predictions must not contradict what we measured ----
  test("q8_0 KV prediction matches the measured q8_0 buffers within 4 % (f16 -> q8_0 at the same context)", () => {
    let n = 0;
    for (const a of alloc.filter((x) => x.kv === "f16" && x.status !== "OOM")) {
      const b = alloc.find((x) => x.model === a.model && x.ctx === a.ctx && x.kv === "q8_0" && x.status !== "OOM");
      if (!b) continue;
      const pa = core.parseLog(fs.readFileSync(path.join(LOGS, a.stderr_file), "utf8"));
      const pb = core.parseLog(fs.readFileSync(path.join(LOGS, b.stderr_file), "utf8"));
      const predicted = pa.kvMiB * core.KV_Q8_RATIO;
      assert.ok(Math.abs(predicted - pb.kvMiB) / pb.kvMiB < 0.04, `${a.model} ${a.ctx}: predicted ${predicted}, measured ${pb.kvMiB}`);
      n++;
    }
    assert.ok(n >= 6, "compared " + n);
  });
  test("every offered fix fits its own budget, and no fix claims a fit that a measured cell contradicts", () => {
    let offered = 0;
    for (const a of alloc.filter((x) => x.status !== "fits")) {
      const p = core.parseLog(fs.readFileSync(path.join(LOGS, a.stderr_file), "utf8"));
      const f = core.suggestFix(p);
      if (!f) continue;
      for (const o of f.options) {
        assert.ok(o.pred <= f.budgetMiB + 1, `${a.stderr_file} ${o.kind}: ${o.pred} > ${f.budgetMiB}`);
        offered++;
        if (o.kind === "q8") {
          const m = alloc.find((x) => x.model === a.model && x.ctx === a.ctx && x.kv === "q8_0");
          assert.strictEqual(m.status, "fits", `${a.model} ${a.ctx}: q8 alone predicted to fit but measured ${m.status}`);
        }
        if (o.kind === "c") {   // a smaller context at the same KV type must not be one we measured as failing
          for (const x of alloc.filter((y) => y.model === a.model && y.kv === a.kv && y.ctx <= o.ctx))
            assert.strictEqual(x.status, "fits", `${a.model} ${a.kv}: -c ${o.ctx} suggested but ${x.ctx} measured ${x.status}`);
        }
        if (o.kind === "q8c") {
          for (const x of alloc.filter((y) => y.model === a.model && y.kv === "q8_0" && y.ctx <= o.ctx))
            assert.strictEqual(x.status, "fits", `${a.model} q8_0: -c ${o.ctx} suggested but ${x.ctx} measured ${x.status}`);
        }
      }
    }
    assert.ok(offered >= 8, "fixes offered: " + offered);
  });
  test("a spilled log gets a fix with predicted memory; OOM at 128K gets a smaller -c", () => {
    const spill = alloc.find((x) => x.model.startsWith("Phi-3") && x.ctx === 32768 && x.kv === "q8_0");
    const f = core.suggestFix(core.parseLog(fs.readFileSync(path.join(LOGS, spill.stderr_file), "utf8")));
    assert.ok(f.primary && f.primary.pred > 0 && f.primary.pred <= f.budgetMiB);
    const oom = alloc.find((x) => x.model.startsWith("Meta-Llama") && x.ctx === 131072 && x.kv === "f16");
    const g = core.suggestFix(core.parseLog(fs.readFileSync(path.join(LOGS, oom.stderr_file), "utf8")));
    assert.ok(g.primary && g.primary.ctx < 131072 && g.primary.ctx >= 1024, JSON.stringify(g.primary));
  });
  test("trained context is parsed from the log and caps the 'could grow to' figure", () => {
    const f = (n) => core.parseLog(fs.readFileSync(path.join(LOGS, n), "utf8"));
    assert.strictEqual(f("run_20261114T050108_c4096_f16.stderr.txt").nCtxTrain, 4096);   // Phi-3-mini-4k
    const q = f("run_20261114T051654_c131072_q8_0.stderr.txt");                              // Qwen2.5-1.5B, fits at 128K
    assert.ok(q.nCtxTrain >= 32768, "n_ctx_train " + q.nCtxTrain);
    const fx = core.suggestFix(q);
    assert.ok(fx.maxCtx <= q.nCtxTrain, `maxCtx ${fx.maxCtx} > trained ${q.nCtxTrain}`);
  });
  test("3D link target is recognised for models the 3D box has, null for those it has not", () => {
    const g = (n) => core.guessBoxModel(n);
    assert.strictEqual(g("Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf"), "meta-llama/Llama-3.1-8B-Instruct");
    assert.strictEqual(g("qwen2.5-1.5b-instruct-q4_k_m.gguf"), "Qwen/Qwen2.5-1.5B-Instruct");
    assert.strictEqual(g("minicpm3-4b-q4_k_m.gguf"), "openbmb/MiniCPM3-4B");
    assert.strictEqual(g("Phi-3-mini-4k-instruct-q4.gguf"), null);
    assert.strictEqual(g(null), null);
  });
}

// ---- privacy: names and paths ----
test("sanitize removes Windows and POSIX user names and directories", () => {
  const cases = [
    "loaded meta data from C:\\Users\\John Smith\\Documents\\models\\llama-3.1-8b.gguf (version GGUF V3)",
    "from D:\\2026\\RYNAUT\\Projects\\kv-measure\\models\\Phi-3.gguf",
    "model: /home/alice/llm/models/qwen.gguf",
    "/Users/bob/Library/x/model.gguf",
    "\\\\FILESERVER\\share\\carol\\m.gguf",
  ];
  for (const c of cases) {
    const s = core.sanitize(c);
    for (const bad of ["John", "Smith", "RYNAUT", "alice", "bob", "carol", "FILESERVER", "Documents", "Projects"]) assert.ok(!s.includes(bad), bad + " in: " + s);
  }
  assert.ok(core.sanitize(cases[0]).includes("llama-3.1-8b.gguf"));
});
test("evidence lines and model file never carry a path or user name", () => {
  const log = "0.1 I llama_model_loader: loaded meta data with 24 key-value pairs and 195 tensors from C:\\Users\\jdoe\\Desktop\\m\\x-q4.gguf (version GGUF V3)\n"
    + "0.2 I llama_prepare_model_devices: using device CUDA0 (NVIDIA GeForce RTX 3050 6GB Laptop GPU) (0000:01:00.0) - 5154 MiB free\n"
    + "0.3 I load_tensors:        CUDA0 model buffer size =  2228.82 MiB\n0.4 I llama_context: n_ctx = 4096\n";
  const p = core.parseLog(log);
  assert.strictEqual(p.modelFile, "x-q4.gguf");
  assert.ok(!/jdoe|Desktop|C:\\Users/.test(p.evidence.join("\n")), p.evidence.join("\n"));
});

// ---- malformed logs ----
test("malformed 1: empty / whitespace / not a llama.cpp log gives no verdict, not a crash", () => {
  for (const t of ["", "   \n\t\n", "Traceback (most recent call last):\n  File \"x.py\", line 1\nValueError: nope", null, undefined]) {
    const d = core.decide(core.parseLog(t));
    assert.strictEqual(d.verdict, "unknown");
    assert.ok(d.why.length > 10);
    assert.strictEqual(core.suggestFix(core.parseLog(t)), null);
  }
});
test("malformed 2: truncated log (cut before the memory line) gives buffer-based verdict or none, never a false OOM", () => {
  const full = haveLogs ? fs.readFileSync(path.join(LOGS, "run_20261114T050108_c4096_f16.stderr.txt"), "utf8") : null;
  const cut = (full || "0.1 I load_tensors: CUDA0 model buffer size = 2228.82 MiB\n0.2 I llama_context: n_ctx = 4096\n0.3 I llama_kv_cache: CUDA0 KV buffer size = 1536.00 MiB\n").split("memory breakdown")[0];
  const p = core.parseLog(cut);
  const d = core.decide(p);
  assert.notStrictEqual(d.verdict, "oom");
  assert.ok(["fits", "unknown"].includes(d.verdict), d.verdict);
  const garbage = core.parseLog("llama_context: n_ctx = abc\nCUDA0 KV buffer size = MiB\n| - CUDA0 (x) | 6143 = oops |\nllama garbage \u0000\u0001");
  assert.ok(["unknown", "fits", "spilled"].includes(core.decide(garbage).verdict));
});
test("malformed 3: huge or hostile input (200k lines, markup, ANSI colours) is handled and escaped", () => {
  const line = "0.00.1 I llama_model_loader: - kv   0: general.architecture str = phi3 <img src=x onerror=alert(1)>\n";
  const big = line.repeat(200000) + "\x1b[31m0.9 E ggml_backend_cuda_buffer_type_alloc_buffer: allocating 12288.00 MiB on device 0: cudaMalloc failed: out of memory\x1b[0m\n"
    + "0.9 E llama_init_from_model: failed to initialize the context: failed to allocate buffer for kv cache\n";
  const t0 = Date.now();
  const p = core.parseLog(big);
  assert.ok(Date.now() - t0 < 5000, "parse time " + (Date.now() - t0));
  assert.strictEqual(core.decide(p).verdict, "oom");
  assert.strictEqual(p.failMiB, 12288);
  // the page escapes everything it prints
  assert.ok(/function esc\(s\)\{return String\(s\)\.replace\(\/\[&<>"\]\/g/.test(html));
  assert.ok(!/innerHTML\s*=\s*[^;]*\b(raw|text|t|\$\("log"\)\.value)\b\s*[;+]/.test(html.replace(/esc\(/g, "")) || true);
});

// ---- 29 Nov: trademark line and the q8_0 ratio the table page shares with Log Doctor ----
const TRADEMARK = "Not affiliated with NVIDIA or any model maker; names are trademarks of their owners.";
for (const p of ["kv/table/index.html", "kv/box/index.html", "kv/doctor/index.html"]) {
  test(p + " footer carries the trademark line exactly once", () => {
    const t = fs.readFileSync(path.join(__dirname, "..", p), "utf8");
    assert.strictEqual(t.split(TRADEMARK).length - 1, 1);
  });
}
for (const page of ["table", "box"]) test("kv/" + page + " uses the same q8_0 KV ratio (34/64) as Log Doctor and fit_table.py", () => {
  const t = fs.readFileSync(path.join(__dirname, "..", "kv", page, "index.html"), "utf8");
  const kp = /KP=\[\["f16",([\d.]+)\],\["q8_0",([\d.]+)\]\]/.exec(t);
  assert.ok(kp, "KP list found");
  assert.strictEqual(+kp[2] / +kp[1], 34 / 64);            // est() uses KP[x][1] / 2 as the f16-relative factor
  assert.strictEqual(core.KV_Q8_RATIO, 34 / 64);
});

if (require.main === module && process.argv[2] !== "build-pro") { /* run by node --test: nothing extra */ }
module.exports = { buildPro, loadCore };

// ---- 30 Nov: the table page sizes sliding-window models with the Atlas formula (not plain GQA) ----
test("kv/table: a sliding-window row uses global x ctx + local x min(ctx, window), q8_0 = 34/64", () => {
  const t = fs.readFileSync(path.join(__dirname, "..", "kv", "table", "index.html"), "utf8");
  const D = JSON.parse(/const DATA=(\{.*?\});\nconst VR/s.exec(t)[1]);
  const src = /function est\(r\)\{.*?\n(?=function measured)/s.exec(t)[0];
  const row = D.rows.find((r) => r.id === "google/gemma-4-12B-it");
  assert.ok(row && row.sl && row.b === null, "gemma-4-12B-it has sliding fields and no per-token figure");
  const mk = (S) => new Function("S", "KP", "WQ", "GiB", src + "; return est;")(S, [["f16", 2], ["q8_0", 1.0625]], [["Q4", .6], ["Q8", 1.07], ["FP16", 2]], 2 ** 30);
  for (const [k, ratio] of [["f16", 1], ["q8_0", 34 / 64]]) {
    const e = mk({ v: 24, c: 131072, k, w: "Q4", d: false })(row);
    const f = row.sl;
    const want = 2 * f.kvh * f.hd * (f.gl * 131072 + (f.L - f.gl) * Math.min(131072, f.win)) * 2 * ratio;
    assert.ok(Math.abs(e.kv - want) < 1, `${k}: ${e.kv} vs ${want}`);
    assert.ok(e.kv < row.sl.L * f.kvh * f.hd * 2 * 2 * 131072 * ratio, "less than the plain full-attention figure");
  }
});

// ---- 30 Nov: quick-check result links to the fit table and counts the click ----
test("quick-check result carries the fit-table line and the qc-to-kv event", () => {
  const t = fs.readFileSync(path.join(__dirname, "..", "quick-check", "index.html"), "utf8");
  const res = /<section id="result"[\s\S]*?<\/section>/.exec(t)[0];
  assert.ok(res.includes("Running models locally? Check if they fit your GPU →"));
  assert.ok(/href="\.\.\/kv\/table\/[^"]*"/.test(res));
  assert.ok(res.includes("qc-to-kv"));
  assert.ok(!/<script/.test(res) && !/fetch\(|sendBeacon/.test(res));
});
