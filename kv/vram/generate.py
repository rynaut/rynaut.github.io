"""Programmatic VRAM reference pages: one static page per Atlas model (88 models).

Reads Local Inference Atlas data (data/models.json, data/table_params.json, data/measurements.jsonl)
and generates:
  - kv/vram/<slug>/index.html for all 88 Atlas models
  - kv/vram/index.html (all-models hub)
  - kv/vram/sitemap.xml (hub + all 88 model URLs)
  - Updates root sitemap.xml with /kv/vram/

Rules enforced here:
  - Every figure is derived directly from config.json parameters or measurements.jsonl runs.
  - Compressed (MLA) caches show calculated figures with no fit verdict unless measured.
  - Models without derivable KV (8 sliding/hybrid models missing layer pattern in config.json) show weights + 'Not derived' cleanly.
  - Only the 5 models with RTX 3050 6GB runs in measurements.jsonl display measured overrides; the other 83 never claim 'measured'.
  - Zero banned public wording (testing/verification/audit/compliance); preserves TRADEMARK + PRIVACY lines.
"""
from __future__ import annotations

import argparse
import html
import importlib.util
import json
import re
import shutil
from datetime import date
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
SITE_ROOT = HERE.parent.parent
SITE = "https://rynaut.github.io"
DEFAULT_ATLAS = (SITE_ROOT.parent / "local-inference-atlas").resolve()

GiB = 2 ** 30
MIB = 2 ** 20
WB = {"Q4": 0.6, "Q8": 1.07}
KV_BYTES = {"f16": 1.0, "q8_0": 34 / 64}
CTXS = [4096, 8192, 32768, 131072]
RESERVE_GIB = 0.3
TIGHT = 0.9
MEASURED_EXPERIMENT = "matrix-6gb-2026-11-14"
MEASURED_GPU = "rtx-3050-6gb"
LASTMOD = "2026-12-01"

TRADEMARK = "Not affiliated with NVIDIA or any model maker; names are trademarks of their owners."
PRIVACY = (
    "Privacy: this page runs in your browser and your inputs are never sent anywhere. It counts visits and tool runs by name only: "
    "no cookies, no fingerprinting, no sensor or location reads, and nothing is counted if your browser sends Do Not Track."
)
PACK_URL = "https://rynaut.gumroad.com/l/will-it-fit-6gb"

GPUS = [
    ("rtx-3050-6gb", "RTX 3050 6GB", 6),
    ("rtx-4060-8gb", "RTX 4060 8GB", 8),
    ("rtx-3080-10gb", "RTX 3080 10GB", 10),
    ("rtx-3060-12gb", "RTX 3060 12GB", 12),
    ("rtx-4070-12gb", "RTX 4070 12GB", 12),
    ("rtx-4060-ti-16gb", "RTX 4060 Ti 16GB", 16),
    ("rtx-4080-16gb", "RTX 4080 16GB", 16),
    ("rtx-3090-24gb", "RTX 3090 24GB", 24),
    ("rtx-4090-24gb", "RTX 4090 24GB", 24),
    ("rtx-5090-32gb", "RTX 5090 32GB", 32),
]
HUBS = {
    6: "rtx-3050-6gb",
    8: "rtx-4060-8gb",
    10: "rtx-4070-12gb",
    12: "rtx-4070-12gb",
    16: "rtx-4080-16gb",
    24: "rtx-3090-24gb",
    32: "rtx-3090-24gb",
}
BOX_IDS = {
    "Qwen/Qwen3-0.6B", "Qwen/Qwen2.5-1.5B-Instruct", "Qwen/Qwen3-1.7B", "Qwen/Qwen2.5-3B", "Qwen/Qwen3-4B",
    "openbmb/MiniCPM3-4B", "Qwen/Qwen2.5-7B-Instruct", "mistralai/Mistral-7B-v0.3", "Qwen/Qwen3-8B",
    "meta-llama/Llama-3.1-8B-Instruct", "ibm-granite/granite-3.1-8b-base", "mistralai/Mistral-Nemo-Base-2407",
    "Qwen/Qwen3-14B", "microsoft/phi-4", "Qwen/Qwen3-30B-A3B", "Qwen/Qwen2.5-32B",
}

E = html.escape
CSS = (
    ":root{--bg:#F3F3F0;--panel:#FBFBF9;--ink:#0B0B0C;--ink2:#46464A;--mute:#86868B;--line:#D9D9D4;"
    "--soft:#E7E7E2;--em:#047857;--embg:#E3F2EC;--emink:#FFFFFF}"
    "@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#0B0B0C;--panel:#121214;--ink:#F2F2EF;"
    "--ink2:#B4B4B0;--mute:#77777B;--line:#2A2A2D;--soft:#1C1C1F;--em:#34D399;--embg:#0F2A21;--emink:#052E21}}"
    "*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);"
    "font:14px/1.55 ui-sans-serif,system-ui,-apple-system,'Segoe UI',Roboto,Arial,sans-serif;-webkit-font-smoothing:antialiased}"
    ".mono,td,th,code{font-family:ui-monospace,'Cascadia Mono','SF Mono',Consolas,Menlo,monospace;font-variant-numeric:tabular-nums}"
    ".bar{max-width:980px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:16px;flex-wrap:wrap;border-bottom:1px solid var(--line)}"
    ".brand{display:flex;align-items:center;gap:10px;font-weight:800;margin-right:auto;text-decoration:none;color:inherit}"
    ".logo{width:28px;height:28px;background:var(--ink);color:var(--bg);display:grid;place-items:center;font-weight:900;border-radius:4px}"
    ".nav a{font-weight:700;font-size:12.5px;color:var(--ink2);text-decoration:none;margin-left:14px}"
    "main{max-width:980px;margin:0 auto;padding:24px 16px 40px}"
    ".kick{font:700 11px/1 ui-monospace,Consolas,monospace;letter-spacing:.12em;text-transform:uppercase;color:var(--em);margin:0 0 10px}"
    "h1{font-size:clamp(26px,4vw,40px);letter-spacing:-1.4px;line-height:1.08;margin:0 0 12px;font-weight:850}"
    "h2{font-size:17px;margin:26px 0 8px;letter-spacing:-.3px}"
    ".lead{color:var(--ink2);max-width:780px;margin:8px 0 14px}"
    ".note{border-left:3px solid var(--em);background:var(--embg);padding:10px 14px;border-radius:4px;margin:14px 0;max-width:780px}"
    ".note.warn{border-left-color:var(--ink);background:var(--soft)}"
    "table{border-collapse:collapse;width:100%;margin:10px 0;font-size:13px;background:var(--panel);border:1px solid var(--ink)}"
    "th,td{border:1px solid var(--line);padding:7px 9px;text-align:left;vertical-align:top}th{background:var(--soft)}"
    "td.fits{background:var(--embg);color:var(--em);font-weight:800}"
    "td.tight{outline:1.5px dashed var(--ink);outline-offset:-3px;font-weight:800}"
    "td.no{background:var(--soft);color:var(--ink2);font-weight:700}"
    "td.none{color:var(--ink2);font-style:italic}"
    ".links{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}"
    ".btn{border:1.5px solid var(--ink);background:var(--panel);color:var(--ink);border-radius:4px;padding:9px 14px;font-weight:700;font-size:13px;text-decoration:none}"
    ".btn.em{background:var(--em);border-color:var(--em);color:var(--emink)}"
    ".chips a{display:inline-block;margin:2px 8px 2px 0;font-size:12.5px;color:var(--ink2)}"
    ".foot{margin-top:28px;color:var(--mute);font-size:12px;border-top:1px solid var(--line);padding-top:12px;max-width:860px}"
    "@media (max-width:700px){table{font-size:12px}th,td{padding:6px}.nav{display:none}}"
)


def short_name(mid: str) -> str:
    return mid.split("/", 1)[1]


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def fmt_gib(val_bytes: float) -> str:
    return f"{val_bytes / GiB:.2f} GiB"


def ctx_label(c: int) -> str:
    return f"{c // 1024}K"


def load_atlas(atlas_root: Path) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, list[dict[str, Any]]], Any]:
    data_dir = atlas_root / "data" if (atlas_root / "data").exists() else atlas_root
    models_raw = json.loads((data_dir / "models.json").read_text(encoding="utf-8"))
    params = json.loads((data_dir / "table_params.json").read_text(encoding="utf-8"))
    meas_rows = [
        json.loads(line)
        for line in (data_dir / "measurements.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    meas_by_model: dict[str, list[dict[str, Any]]] = {}
    for row in meas_rows:
        if row.get("experiment") == MEASURED_EXPERIMENT:
            meas_by_model.setdefault(row["model_id"], []).append(row)

    spec = importlib.util.spec_from_file_location("atlas_build_dataset", atlas_root / "scripts" / "build_dataset.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return models_raw["models"], params, meas_by_model, mod.kv_bytes


def kv_computable(row: dict[str, Any]) -> bool:
    if row.get("attention") is None:
        return False
    if row["attention"] == "sliding":
        return all(row.get(k) is not None for k in ("layers", "global_layers", "kv_heads", "head_dim", "window"))
    return bool(row.get("kv_elems_per_token"))


def assign_unique_slugs(models: list[dict[str, Any]]) -> dict[str, str]:
    counts: dict[str, int] = {}
    for m in models:
        base = slugify(short_name(m["id"]))
        counts[base] = counts.get(base, 0) + 1
    slug_map: dict[str, str] = {}
    used: set[str] = set()
    for m in models:
        cand = slugify(short_name(m["id"]))
        if counts[cand] > 1 or cand in used:
            cand = slugify(m["id"])
        while cand in used:
            cand += "-v"
        used.add(cand)
        slug_map[m["id"]] = cand
    return slug_map


def existing_fit_slugs() -> set[str]:
    fit_dir = SITE_ROOT / "kv" / "fit"
    if not fit_dir.exists():
        return set()
    return {p.name for p in fit_dir.iterdir() if p.is_dir() and "-on-" in p.name}


def classify_fit(total_bytes: float, usable_b: float) -> str:
    if total_bytes > usable_b:
        return "no"
    if total_bytes > TIGHT * usable_b:
        return "tight"
    return "fits"


def attention_summary(m: dict[str, Any]) -> str:
    att = m.get("attention")
    if att is None:
        return (
            "Its config.json leaves out the full layer-type breakdown needed to derive KV cache size automatically "
            "(%s)." % (m.get("notes") or "sliding or mixed layers not derived")
        )
    if att == "mla":
        return (
            "It uses multi-head latent attention (MLA, compressed cache). Config math predicts %.0f KiB/token at f16 "
            "(kv_lora_rank=%s, qk_rope_head_dim=%s), though runtime memory allocation can exceed the compressed rank, "
            "so no fit verdict is assigned without a run."
            % (
                (m.get("kv_bytes_per_token_fp16") or 0) / 1024.0,
                m.get("kv_lora_rank"),
                m.get("qk_rope_head_dim"),
            )
        )
    if att == "hybrid":
        return (
            "It is a hybrid attention architecture where %s of %s layers keep full KV tensors (%s bytes/token at f16); "
            "recurrent/linear state uses a separate fixed buffer not included in the KV-only total."
            % (m.get("attn_layers"), m.get("layers"), format(int(m.get("kv_bytes_per_token_fp16") or 0), ","))
        )
    if att == "sliding":
        return (
            "It alternates %s global layers with sliding-window local layers (window=%s tokens), bounding local KV growth "
            "once context passes the window size." % (m.get("global_layers"), format(int(m.get("window") or 0), ","))
        )
    return (
        "It uses %s attention across %s layers (%s KV heads, head_dim=%s), requiring %s bytes per token in f16 KV."
        % (
            str(att).upper(),
            m.get("layers"),
            m.get("kv_heads"),
            m.get("head_dim"),
            format(int(m.get("kv_bytes_per_token_fp16") or 0), ","),
        )
    )


def resolve_params(m: dict[str, Any], params: dict[str, Any]) -> tuple[float | None, bool, str]:
    """Return (params_b_or_None, moe, basis_note) without fabricating unverified parameter counts."""
    mid = m["id"]
    p_info = params.get(mid)
    if p_info is not None:
        raw_p = p_info.get("p")
        moe = bool(p_info.get("moe"))
        basis = str(p_info.get("basis") or "")
        return (float(raw_p) if raw_p is not None else None), moe, basis
    raw_m_p = m.get("params_b")
    return (float(raw_m_p) if raw_m_p is not None else None), bool(m.get("moe")), "models.json params_b"


def build_model_page(
    m: dict[str, Any],
    slug: str,
    p_info: tuple[float | None, bool, str],
    meas_runs: list[dict[str, Any]],
    kv_fn: Any,
    fit_dirs: set[str],
    neighbors: list[tuple[str, str]],
) -> str:
    mid = m["id"]
    name = short_name(mid)
    org = mid.split("/", 1)[0]
    p_b, moe, p_basis = p_info
    w_q4 = p_b * 1e9 * WB["Q4"] if p_b is not None else None
    w_q8 = p_b * 1e9 * WB["Q8"] if p_b is not None else None
    att = m.get("attention")
    computable = kv_computable(m)
    is_mla = att == "mla"
    has_runs = bool(meas_runs)

    title = f"How much VRAM does {name} need? (Q4, Q8 & KV cache) — Rynaut"
    canon = f"{SITE}/kv/vram/{slug}/"

    # Compute per-context table values
    ctx_rows_html: list[str] = []
    ctx_vals: dict[tuple[int, str], float] = {}
    for ctx in CTXS:
        if computable and w_q4 is not None and w_q8 is not None:
            k_f16 = float(kv_fn(m, ctx, 2 * KV_BYTES["f16"]))
            k_q8 = float(kv_fn(m, ctx, 2 * KV_BYTES["q8_0"]))
            ctx_vals[(ctx, "f16")] = k_f16
            ctx_vals[(ctx, "q8_0")] = k_q8
            ctx_rows_html.append(
                f"<tr><th>{ctx_label(ctx)} ({ctx:,})</th>"
                f"<td>{fmt_gib(k_f16)}</td><td>{fmt_gib(k_q8)}</td>"
                f"<td>{fmt_gib(w_q4 + k_f16)} / {fmt_gib(w_q4 + k_q8)}</td>"
                f"<td>{fmt_gib(w_q8 + k_f16)} / {fmt_gib(w_q8 + k_q8)}</td></tr>"
            )
        elif computable:
            k_f16 = float(kv_fn(m, ctx, 2 * KV_BYTES["f16"]))
            k_q8 = float(kv_fn(m, ctx, 2 * KV_BYTES["q8_0"]))
            ctx_vals[(ctx, "f16")] = k_f16
            ctx_vals[(ctx, "q8_0")] = k_q8
            ctx_rows_html.append(
                f"<tr><th>{ctx_label(ctx)} ({ctx:,})</th>"
                f"<td>{fmt_gib(k_f16)}</td><td>{fmt_gib(k_q8)}</td>"
                f"<td class=\"none\">Weights not derived</td>"
                f"<td class=\"none\">Weights not derived</td></tr>"
            )
        else:
            w4_txt = f"{fmt_gib(w_q4)} weights + KV not derived" if w_q4 is not None else "Not derived"
            w8_txt = f"{fmt_gib(w_q8)} weights + KV not derived" if w_q8 is not None else "Not derived"
            ctx_rows_html.append(
                f"<tr><th>{ctx_label(ctx)} ({ctx:,})</th>"
                f"<td class=\"none\">Not derived</td><td class=\"none\">Not derived</td>"
                f"<td class=\"none\">{w4_txt}</td>"
                f"<td class=\"none\">{w8_txt}</td></tr>"
            )

    # GPU fit breakdown table linking directly to /kv/fit/ hubs and exact /kv/fit/<model>-on-<gpu>/ when present
    gpu_rows_html: list[str] = []
    fit_4k_cards: list[str] = []
    label_map = {"fits": "Fits", "tight": "Tight", "no": "Doesn't fit", "none": "No verdict", "nd": "KV not derived"}
    for gslug, gname, vram in GPUS:
        usable_b = (vram - RESERVE_GIB) * GiB
        fit_pair = f"{slug}-on-{gslug}"
        hub_slug = HUBS[vram]
        link_href = f"../../fit/{fit_pair}/" if fit_pair in fit_dirs else f"../../fit/{hub_slug}/"
        link_text = "Open fit breakdown" if fit_pair in fit_dirs else f"See {vram} GB hub"

        if w_q4 is None or w_q8 is None:
            cells = [
                "<td class=\"none\">Weights not derived</td>",
                "<td class=\"none\">Weights not derived</td>",
                "<td class=\"none\">Weights not derived</td>",
            ]
        elif not computable:
            st_4k = classify_fit(w_q4, usable_b)
            cells = [
                f"<td class=\"none\">Weights {fmt_gib(w_q4)} ({label_map[st_4k]} before KV)</td>",
                "<td class=\"none\">KV not derived</td>",
                "<td class=\"none\">KV not derived</td>",
            ]
        elif is_mla:
            cells = [
                f"<td class=\"none\">No verdict<span class=\"sub\">{fmt_gib(w_q4 + ctx_vals[(4096, 'q8_0')])} calc vs {fmt_gib(usable_b)}</span></td>",
                f"<td class=\"none\">No verdict<span class=\"sub\">{fmt_gib(w_q4 + ctx_vals[(32768, 'q8_0')])} calc</span></td>",
                f"<td class=\"none\">No verdict<span class=\"sub\">{fmt_gib(w_q8 + ctx_vals[(4096, 'q8_0')])} calc</span></td>",
            ]
        else:
            st4 = classify_fit(w_q4 + ctx_vals[(4096, "q8_0")], usable_b)
            st32 = classify_fit(w_q4 + ctx_vals[(32768, "q8_0")], usable_b)
            stq8 = classify_fit(w_q8 + ctx_vals[(4096, "q8_0")], usable_b)
            if st4 in ("fits", "tight"):
                fit_4k_cards.append(gname)
            cells = [
                f"<td class=\"{st4}\">{label_map[st4]}<span class=\"sub\">{fmt_gib(w_q4 + ctx_vals[(4096, 'q8_0')])} / {fmt_gib(usable_b)}</span></td>",
                f"<td class=\"{st32}\">{label_map[st32]}<span class=\"sub\">{fmt_gib(w_q4 + ctx_vals[(32768, 'q8_0')])} / {fmt_gib(usable_b)}</span></td>",
                f"<td class=\"{stq8}\">{label_map[stq8]}<span class=\"sub\">{fmt_gib(w_q8 + ctx_vals[(4096, 'q8_0')])} / {fmt_gib(usable_b)}</span></td>",
            ]
        gpu_rows_html.append(
            f"<tr><th>{E(gname)} ({vram} GB)</th>{''.join(cells)}"
            f"<td><a href=\"{link_href}\">{E(link_text)}</a></td></tr>"
        )

    # Measured 6GB override section ONLY on the 5 models that have runs in measurements.jsonl.
    # For the 83 unmeasured models, NEVER emit the word "measured".
    measured_section = ""
    if has_runs:
        m_rows: list[str] = []
        for r in sorted(meas_runs, key=lambda row: (int(row["ctx"]), str(row["kv"]))):
            buf = f"{round(r['device_buffers_mib']):,} MiB" if r.get("device_buffers_mib") else "n/a"
            kv_b = f"{round(r['kv_buffer_mib']):,} MiB" if r.get("kv_buffer_mib") else "n/a"
            m_rows.append(
                f"<tr><th>{ctx_label(int(r['ctx']))}</th><td>{E(str(r['kv']))}</td>"
                f"<td><strong>{E(str(r['status']))}</strong></td><td>{buf}</td><td>{kv_b}</td></tr>"
            )
        measured_section = (
            "<h2>Measured 6 GB laptop GPU runs (llama.cpp b12340)</h2>"
            "<p class=\"lead\">Where local runs exist on an RTX 3050 Laptop GPU (6,143 MiB), observed allocations decide fit over formula math:</p>"
            "<table><thead><tr><th>Context</th><th>KV</th><th>Observed Outcome</th><th>Device Buffers</th><th>Measured KV Buffer</th></tr></thead>"
            f"<tbody>{''.join(m_rows)}</tbody></table>"
        )

    mla_notice = (
        "<div class=\"note warn\"><strong>Compressed KV cache (MLA):</strong> Formula figures from <code>config.json</code> are shown for reference, "
        "without a fit verdict. Runtime KV buffers can allocate full tensors well above the compressed rank.</div>"
        if (is_mla and not has_runs)
        else ""
    )
    nd_parts = []
    if w_q4 is None:
        nd_parts.append(f"Parameter count for weights is not derived ({E(p_basis or 'packed checkpoint weights')}).")
    if not computable:
        nd_parts.append("KV cache growth could not be derived automatically from <code>config.json</code> layer metadata.")
    nd_notice = (
        f"<div class=\"note warn\"><strong>Incomplete config derivation:</strong> {' '.join(nd_parts)} "
        "Paste your startup log into <a href=\"../../doctor/\">Log Doctor</a> to inspect actual buffer allocations.</div>"
        if nd_parts
        else ""
    )

    best_tier_phrase = (
        f"Starts fitting comfortably at 4K Q4 (q8_0 KV) on {E(fit_4k_cards[0])} and larger cards."
        if fit_4k_cards
        else (
            "Exceeds 32 GB consumer GPU VRAM at these quantizations."
            if (computable and not is_mla and w_q4 is not None)
            else "Inspect runtime buffer logs with Log Doctor for exact card fit."
        )
    )

    moe_note = "Mixture-of-Experts weights still load all parameters into GPU memory unless split or offloaded." if moe else "Dense weights stay resident per layer inside VRAM."

    if p_b is not None and w_q4 is not None and w_q8 is not None:
        weight_lead = (
            f"<strong>{E(name)}</strong> ({E(org)}, {p_b:g}B parameters, license: {E(str(m.get('license') or 'see model card'))}) "
            f"needs approximately <strong>{fmt_gib(w_q4)}</strong> for 4-bit (Q4) weights and <strong>{fmt_gib(w_q8)}</strong> for 8-bit (Q8) weights "
            f"using Rynaut byte-per-parameter planning estimates (0.6 B/param Q4, 1.07 B/param Q8, leaving 0.3 GiB reserve for compute scratch buffers)."
        )
        weight_summary_line = f"Estimated weights: <strong>Q4 = {fmt_gib(w_q4)}</strong> &middot; <strong>Q8 = {fmt_gib(w_q8)}</strong>."
        desc = f"{name} VRAM calculator: Q4 {fmt_gib(w_q4)}, Q8 {fmt_gib(w_q8)}, KV cache at 4K/8K/32K/128K (f16 & q8_0), and NVIDIA GPU fit links."
    else:
        weight_lead = (
            f"<strong>{E(name)}</strong> ({E(org)}, license: {E(str(m.get('license') or 'see model card'))}) "
            f"does not have a verified weight parameter count in the Atlas table ({E(p_basis or 'weights packed in checkpoint')}), "
            f"so Rynaut shows Not derived rather than guessing a byte-per-parameter estimate."
        )
        weight_summary_line = "Estimated weights: <strong>Not derived</strong>."
        desc = f"{name} VRAM reference: config.json architecture analysis, KV cache behavior, and NVIDIA GPU planning links."

    prose_html = (
        f"<p class=\"lead\">{weight_lead} {E(moe_note)}</p>"
        f"<p class=\"lead\">{E(attention_summary(m))} {best_tier_phrase}</p>"
    )

    if computable and w_q4 is not None and w_q8 is not None:
        q1 = f"How much VRAM does {name} need at Q4 and 4K context?"
        a1 = (
            f"{name} uses about {fmt_gib(w_q4)} for Q4 weights plus {fmt_gib(ctx_vals[(4096, 'f16')])} for f16 KV cache "
            f"({fmt_gib(w_q4 + ctx_vals[(4096, 'f16')])} total), or {fmt_gib(w_q4 + ctx_vals[(4096, 'q8_0')])} total with a q8_0 KV cache."
            + (" Compressed MLA caches carry no fit verdict without a runtime log." if is_mla else "")
        )
        q2 = f"How much extra VRAM does {name} need at 32K and 128K context?"
        a2 = (
            f"With f16 KV cache, KV memory is {fmt_gib(ctx_vals[(32768, 'f16')])} at 32K tokens and "
            f"{fmt_gib(ctx_vals[(131072, 'f16')])} at 128K tokens, bringing Q4 totals to "
            f"{fmt_gib(w_q4 + ctx_vals[(32768, 'f16')])} (32K) and {fmt_gib(w_q4 + ctx_vals[(131072, 'f16')])} (128K)."
        )
        q3 = f"How much memory does q8_0 KV cache save on {name}?"
        a3 = (
            f"Enabling quantized q8_0 KV cache scales KV allocations by 34/64 (~53%), cutting 32K KV cache from "
            f"{fmt_gib(ctx_vals[(32768, 'f16')])} to {fmt_gib(ctx_vals[(32768, 'q8_0')])}."
        )
    else:
        q1 = f"How much VRAM do {name} weights alone need?"
        a1 = (
            f"Q4 weights need roughly {fmt_gib(w_q4)} and Q8 weights need roughly {fmt_gib(w_q8)}, plus compute reserve and runtime KV buffers."
            if (w_q4 is not None and w_q8 is not None)
            else f"Weight memory is listed as Not derived because {p_basis or 'total parameter count is absent from config metadata'}."
        )
        q2 = f"Why are some VRAM numbers for {name} listed as not derived?"
        a2 = f"The HuggingFace checkpoint omits layer-level KV dimensions or an explicit unpacked parameter count ({m.get('notes') or p_basis or 'unavailable'})."
        q3 = f"How do I check actual {name} memory usage on my GPU?"
        a3 = "Run a single server startup in llama.cpp and paste the buffer lines into the free Rynaut Log Doctor tool."

    qs = [(q1, a1), (q2, a2), (q3, a3)]
    ld_json = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in qs],
        }
    )
    faq_html = "".join(
        f"<h3 style=\"font-size:14px;margin:14px 0 3px\">{E(q)}</h3><p style=\"margin:0;color:var(--ink2)\">{E(a)}</p>"
        for q, a in qs
    )

    table_url = f"../../table/?m={mid}&w=Q4&c=32768&k=f16"
    box_btn = f"<a class=\"btn\" href=\"../../box/?m={mid}\">Open 3D Memory Box</a>" if mid in BOX_IDS else ""
    rel_links = "".join(f"<a href=\"../{E(nslug)}/\">{E(nname)}</a>" for nslug, nname in neighbors)

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)}</title>
<meta name="description" content="{E(desc)}">
<link rel="canonical" href="{E(canon)}">
<script src="../../../assets/counter.js" defer></script>
<script type="application/ld+json">{ld_json}</script>
<style>{CSS}</style></head><body>
<div class="bar"><a class="brand" href="../"><span class="logo">R</span>VRAM reference</a><nav class="nav"><a href="../../table/">Fit table</a><a href="../../box/">3D box</a><a href="../../doctor/">Log Doctor</a><a href="../../fit/">Fit pages</a></nav></div>
<main>
<p class="kick">Rynaut · {E(org)} · config.json {E(str(m.get('commit') or '')[:10])}</p>
<h1>How much VRAM does {E(name)} need?</h1>
{prose_html}
{mla_notice}{nd_notice}
<h2>1. Weights &amp; KV cache across context windows</h2>
<p class="lead">{weight_summary_line} Total figures add Q4/Q8 weights plus KV cache (remember 0.30 GiB compute buffer headroom).</p>
<table><thead><tr><th>Context</th><th>KV (f16)</th><th>KV (q8_0)</th><th>Q4 Weights + KV (f16 / q8_0)</th><th>Q8 Weights + KV (f16 / q8_0)</th></tr></thead><tbody>{''.join(ctx_rows_html)}</tbody></table>
{measured_section}
<h2>2. Which NVIDIA GPUs fit {E(name)}?</h2>
<p class="lead">Each card reserves {RESERVE_GIB:.1f} GiB for runtime scratch buffers. Tight means total memory lands above 90% of usable VRAM.</p>
<table><thead><tr><th>GPU Card</th><th>Q4 · 4K · q8_0 KV</th><th>Q4 · 32K · q8_0 KV</th><th>Q8 · 4K · q8_0 KV</th><th>Per-Card Fit Link</th></tr></thead><tbody>{''.join(gpu_rows_html)}</tbody></table>
<div class="links">
  <a class="btn em" href="../../doctor/?utm_source=site&utm_medium=vram&utm_campaign={E(slug)}">Paste llama.cpp log into Log Doctor</a>
  <a class="btn" href="{E(table_url)}">Open in Fit Table</a>
  {box_btn}
  <a class="btn" href="../../fit/rtx-3050-6gb/">Browse 6 GB GPU Hub</a>
  <a class="btn" href="{PACK_URL}">6 GB Data Pack</a>
</div>
<h2>Frequently asked questions</h2>
{faq_html}
<h2>Other Atlas models</h2>
<div class="chips">{rel_links}</div>
<div class="foot">
  <p>{E(TRADEMARK)}</p>
  <p id="privacy-line">{E(PRIVACY)}</p>
</div>
</main></body></html>"""


def build_hub_page(entries: list[dict[str, Any]]) -> str:
    rows = []
    for e in entries:
        p_txt = f"{e['p']:g}B" if e["p"] is not None else "n/a"
        q4_txt = fmt_gib(e["w_q4"]) if e["w_q4"] is not None else "Not derived"
        q8_txt = fmt_gib(e["w_q8"]) if e["w_q8"] is not None else "Not derived"
        rows.append(
            f"<tr><th><a href=\"./{E(e['slug'])}/\">{E(e['name'])}</a></th>"
            f"<td>{E(e['org'])}</td><td>{p_txt}</td><td>{E(e['att'])}</td>"
            f"<td>{q4_txt}</td><td>{q8_txt}</td>"
            f"<td>{e['kv32']}</td></tr>"
        )
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LLM VRAM Reference (All {len(entries)} Atlas Models) — Rynaut</title>
<meta name="description" content="How much VRAM do {len(entries)} open-weight LLMs need? Q4/Q8 weights plus 4K, 8K, 32K, and 128K KV cache across NVIDIA GPUs.">
<link rel="canonical" href="{SITE}/kv/vram/">
<script src="../../assets/counter.js" defer></script>
<style>{CSS}</style></head><body>
<div class="bar"><a class="brand" href="../fit/"><span class="logo">R</span>VRAM reference</a><nav class="nav"><a href="../table/">Fit table</a><a href="../box/">3D box</a><a href="../doctor/">Log Doctor</a><a href="../fit/">Fit pages</a></nav></div>
<main>
<p class="kick">Rynaut · Local Inference Atlas · {len(entries)} Models</p>
<h1>How much VRAM does each local LLM need?</h1>
<p class="lead">Static weight and KV-cache breakdowns for all {len(entries)} models in the Local Inference Atlas across Q4 (0.6 B/param), Q8 (1.07 B/param), 4K–128K contexts, and f16 vs q8_0 KV quantization.</p>
<div class="links">
  <a class="btn em" href="../doctor/">Log Doctor (paste llama.cpp log)</a>
  <a class="btn" href="../fit/">GPU Card Fit Hubs</a>
  <a class="btn" href="../table/">Interactive Fit Table</a>
  <a class="btn" href="{PACK_URL}">6 GB Data Pack</a>
</div>
<table><thead><tr><th>Model</th><th>Maker</th><th>Params</th><th>Attention</th><th>Q4 Weights</th><th>Q8 Weights</th><th>32K f16 KV</th></tr></thead><tbody>{''.join(rows)}</tbody></table>
<div class="foot">
  <p>{E(TRADEMARK)}</p>
  <p id="privacy-line">{E(PRIVACY)}</p>
</div>
</main></body></html>"""


def update_root_sitemap(sitemap_path: Path, loc: str) -> None:
    txt = sitemap_path.read_text(encoding="utf-8")
    if loc in txt:
        return
    entry = f"  <url><loc>{loc}</loc><lastmod>{LASTMOD}</lastmod></url>\n"
    txt = txt.replace("</urlset>", entry + "</urlset>")
    sitemap_path.write_text(txt, encoding="utf-8")


def generate_all(atlas_root: Path = DEFAULT_ATLAS) -> dict[str, Any]:
    models, params, meas_by_model, kv_fn = load_atlas(atlas_root)
    slug_map = assign_unique_slugs(models)
    fit_dirs = existing_fit_slugs()

    ordered = sorted(models, key=lambda m: (m["id"].split("/")[0].lower(), short_name(m["id"]).lower()))
    all_pairs = [(slug_map[m["id"]], short_name(m["id"])) for m in ordered]

    # Clean stale generated model directories before writing fresh set of 88
    for p in HERE.iterdir():
        if p.is_dir() and p.name not in ("__pycache__",):
            shutil.rmtree(p)

    hub_entries = []
    urls = [f"{SITE}/kv/vram/"]
    for idx, m in enumerate(ordered):
        mid = m["id"]
        slug = slug_map[mid]
        p_info = resolve_params(m, params)
        p_b, _, _ = p_info
        meas_runs = meas_by_model.get(mid, [])
        neighbors = [pair for j, pair in enumerate(all_pairs) if j != idx][:12]
        page_html = build_model_page(m, slug, p_info, meas_runs, kv_fn, fit_dirs, neighbors)
        out_dir = HERE / slug
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "index.html").write_text(page_html, encoding="utf-8")
        urls.append(f"{SITE}/kv/vram/{slug}/")

        computable = kv_computable(m)
        kv32 = fmt_gib(float(kv_fn(m, 32768, 2 * KV_BYTES["f16"]))) if computable else "Not derived"
        hub_entries.append(
            {
                "id": mid,
                "slug": slug,
                "name": short_name(mid),
                "org": mid.split("/", 1)[0],
                "p": p_b,
                "att": str(m.get("attention") or "not derived"),
                "w_q4": p_b * 1e9 * WB["Q4"] if p_b is not None else None,
                "w_q8": p_b * 1e9 * WB["Q8"] if p_b is not None else None,
                "kv32": kv32,
            }
        )

    (HERE / "index.html").write_text(build_hub_page(hub_entries), encoding="utf-8")
    sm_lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm_lines.append(f"  <url><loc>{E(u)}</loc><lastmod>{LASTMOD}</lastmod></url>")
    sm_lines.append("</urlset>")
    (HERE / "sitemap.xml").write_text("\n".join(sm_lines) + "\n", encoding="utf-8")

    update_root_sitemap(SITE_ROOT / "sitemap.xml", f"{SITE}/kv/vram/")
    return {"models_count": len(ordered), "sitemap_urls": len(urls)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--atlas", type=Path, default=DEFAULT_ATLAS)
    args = ap.parse_args()
    res = generate_all(args.atlas)
    print(f"Generated {res['models_count']} /kv/vram/ pages ({res['sitemap_urls']} sitemap URLs).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
