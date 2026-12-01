"""Tests for kv/fit/generate.py (29 Nov 2026). Run: python -X utf8 -m unittest test_generate -v   (from kv/fit; needs the local-inference-atlas folder next to the site repo).
1. every one of the 300 pages builds, with a unique title, a canonical tag, valid FAQ JSON-LD, the required links and the privacy line;
2. no page says "measured" without a measurement row in the Atlas data (and measured cells carry that row's status);
3. five pages are spot-checked against the Atlas's own fit_table.py (KV size, totals, measured status)."""
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

import generate as G

ATLAS = Path(G.HERE).parent.parent.parent / "local-inference-atlas"
spec = importlib.util.spec_from_file_location("fit_table", ATLAS / "scripts" / "fit_table.py")
FT = importlib.util.module_from_spec(spec)
spec.loader.exec_module(FT)

TMP = tempfile.TemporaryDirectory()
OUT = Path(TMP.name)
SEL, URLS = G.build(ATLAS, OUT)
MODELS, PARAMS, MEAS, SHA, GEN = G.load(ATLAS)
GB = {s: v for s, n, v in G.GPUS}
GNAME = {s: n for s, n, v in G.GPUS}


def read(slug):
    return (OUT / slug / "index.html").read_text(encoding="utf-8")


class EveryPage(unittest.TestCase):
    def test_count_and_files(self):
        self.assertEqual(len(SEL), 30)
        self.assertEqual(len(URLS), 300)
        self.assertEqual(len(set(URLS)), 300)
        for u in URLS:
            self.assertTrue((OUT / u / "index.html").is_file(), u)
        self.assertTrue((OUT / "index.html").is_file())
        sm = (OUT / "sitemap.xml").read_text(encoding="utf-8")
        self.assertEqual(sm.count("<loc>"), 306)   # index + 300 model pages + 5 card hubs
        for u in URLS:
            self.assertIn("<loc>%s/kv/fit/%s/</loc>" % (G.SITE, u), sm)

    def test_ten_nvidia_cards_no_apple(self):
        self.assertEqual(len(G.GPUS), 10)
        for s, n, v in G.GPUS:
            self.assertTrue(n.startswith("RTX "), n)
        self.assertFalse(any("apple" in u or "mac" in u or "-m1" in u for u in URLS))

    def test_titles_canonicals_jsonld_links(self):
        titles, canons = set(), set()
        for u in URLS:
            t = read(u)
            m = re.search(r"<title>(.*?)</title>", t)
            title = m.group(1)
            self.assertRegex(title, r"^Can .+ run on RTX .+\?$")
            self.assertNotIn(title, titles)
            titles.add(title)
            c = re.search(r'<link rel="canonical" href="([^"]+)">', t).group(1)
            self.assertEqual(c, "%s/kv/fit/%s/" % (G.SITE, u))
            self.assertNotIn(c, canons)
            canons.add(c)
            ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', t, re.S).group(1).replace("<\\/", "</"))
            self.assertEqual(ld["@type"], "FAQPage")
            self.assertEqual(len(ld["mainEntity"]), 3)
            for q in ld["mainEntity"]:
                self.assertTrue(q["name"] and q["acceptedAnswer"]["text"])
                self.assertIn(re.sub(r"\s+", " ", q["name"]).replace("&", "&amp;"), re.sub(r"\s+", " ", t))   # the FAQ is visible, not hidden markup
            for needle in ('href="../../table/', 'href="../../doctor/', "https://rynaut.gumroad.com/l/will-it-fit-6gb?utm_source=site", 'rel="canonical"'):
                self.assertIn(needle, t, u + " missing " + needle)
            self.assertEqual(t.count(G.PRIVACY), 1)
            self.assertEqual(t.count('<p id="privacy-line"'), 1)
            self.assertNotRegex(t, r"geolocation|getUserMedia|fetch\(|XMLHttpRequest")
        self.assertEqual(len(titles), 300)

    def test_titles_use_model_and_gpu_names(self):
        for m in SEL:
            for s, n, v in G.GPUS:
                self.assertIn("<title>Can %s run on %s?</title>" % (G.short(m["id"]), n), read("%s-on-%s" % (m["slug"], s)))


class MeasuredClaims(unittest.TestCase):
    def test_no_measured_without_a_measurement_row(self):
        rows = {(k[0], k[1], k[2]): r for k, r in MEAS.items()}
        measured_models = {k[0] for k in MEAS}
        pages_with = 0
        for m in SEL:
            for s, n, v in G.GPUS:
                t = read("%s-on-%s" % (m["slug"], s))
                cells = re.findall(r'data-measured="([^"]+)"', t)
                if not (s == G.MEASURED_GPU and m["id"] in measured_models):
                    self.assertEqual(len(cells), 0, m["id"] + " " + s)
                    self.assertNotRegex(t, r"(?i)measured", m["id"] + " " + s + " says measured without a row")
                    continue
                want = [r["status"] for c in G.CTXS for k in ("f16", "q8_0") for r in [rows.get((m["id"], c, k))] if r]
                self.assertEqual(cells, want, m["id"])
                self.assertEqual(len(cells), 6)
                pages_with += 1
                for st in cells:
                    self.assertIn(st, ("fits", "spills", "OOM"))
        self.assertEqual(pages_with, len([m for m in SEL if m["id"] in measured_models]))
        self.assertGreaterEqual(pages_with, 4)

    def test_measured_only_in_the_q4_table(self):
        for m in SEL:
            t = read("%s-on-%s" % (m["slug"], G.MEASURED_GPU))
            parts = t.split("<h2>Q8 weights</h2>")
            if len(parts) == 2:
                self.assertNotIn("data-measured", parts[1].split("</table>")[0])


class SpotChecksAgainstFitTable(unittest.TestCase):
    """Five pages: the four models we ran on the 6 GB card, plus one we did not run on a 24 GB card."""
    def kv_cells(self, slug, table_idx=0):
        t = read(slug)
        tbl = re.findall(r"<table>(.*?)</table>", t, re.S)[table_idx]
        out = {}
        for tr in re.findall(r"<tr><th>(\d+)K context</th>(.*?)</tr>", tbl, re.S):
            ctx = int(tr[0]) * 1024
            tds = re.findall(r'<td class="(\w+)"[^>]*>([^<]+)<span class="sub">(?:calculated: )?([\d.]+) GiB of ([\d.]+) GiB', tr[1])
            out[ctx] = {"f16": tds[0], "q8_0": tds[1]}
        return out

    def test_five_pages(self):
        models_by_id, rows = FT.load(ATLAS)
        checked = 0
        for mid, gslug in [("Qwen/Qwen2.5-1.5B-Instruct", "rtx-3050-6gb"), ("meta-llama/Llama-3.1-8B-Instruct", "rtx-3050-6gb"),
                           ("allenai/OLMoE-1B-7B-0924", "rtx-3050-6gb"), ("openbmb/MiniCPM3-4B", "rtx-3050-6gb"), ("Qwen/Qwen3-8B", "rtx-4090-24gb")]:
            m = next(x for x in SEL if x["id"] == mid)
            cells = self.kv_cells("%s-on-%s" % (m["slug"], gslug))
            bpt = models_by_id[mid]["kv_bytes_per_token_fp16"]
            ft_rows = {(r["model"], r["ctx"], r["kv"]): r for r in FT.table_rows(rows, models_by_id, 6144)}
            for ctx in G.CTXS:
                for kv in ("f16", "q8_0"):
                    kv_mib = FT.kv_mib(bpt, ctx, kv)                       # fit_table.py's own KV size
                    weights = m["p"] * 1e9 * G.WB["Q4"]
                    want_total = (weights + kv_mib * 2 ** 20) / G.GiB
                    st, label, tot, use = cells[ctx][kv]
                    self.assertAlmostEqual(float(tot), want_total, places=2, msg="%s %s %s" % (mid, ctx, kv))
                    self.assertAlmostEqual(float(use), GB[gslug] - G.RESERVE_GIB, places=2)
                    # same verdict rule as the site's table page
                    usable = (GB[gslug] - G.RESERVE_GIB) * G.GiB
                    exp = "no" if want_total * G.GiB > usable else "tight" if want_total * G.GiB > 0.9 * usable else "fits"
                    if gslug == G.MEASURED_GPU:                     # the run decides the cell; the calculated total stays beside it
                        exp = "fits" if MEAS[(mid, ctx, kv)]["status"] == "fits" else "no"
                    self.assertEqual(st, exp)
            if gslug == G.MEASURED_GPU:
                t = read("%s-on-%s" % (m["slug"], gslug))
                got = re.findall(r'data-measured="([^"]+)"', t)
                ft_status = [r["measured"] for r in FT.table_rows(rows, models_by_id, 6144) if r["model"] and models_by_id and
                             next((x for x in rows if x["model_label"] == r["model"] and x["model_id"] == mid), None) and r["ctx"] in G.CTXS]
                ft_status = [r["status"] for c in G.CTXS for k in ("f16", "q8_0") for r in rows if r["model_id"] == mid and r["ctx"] == c and r["kv"] == k]
                self.assertEqual(got, ft_status, mid)
            checked += 1
        self.assertEqual(checked, 5)


class CardHubs(unittest.TestCase):
    """One hub per memory tier for F04 (30 Nov 2026): /kv/fit/<card>/ with every figure labelled measured or calculated."""
    def test_five_hubs_listed_in_index_and_sitemap(self):
        self.assertEqual(G.HUBS, ["rtx-3050-6gb", "rtx-4060-8gb", "rtx-4070-12gb", "rtx-4080-16gb", "rtx-3090-24gb"])
        index = (OUT / "index.html").read_text(encoding="utf-8")
        sm = (OUT / "sitemap.xml").read_text(encoding="utf-8")
        for s in G.HUBS:
            self.assertTrue((OUT / s / "index.html").is_file(), s)
            self.assertIn('href="%s/"' % s, index)
            self.assertIn("<loc>%s/kv/fit/%s/</loc>" % (G.SITE, s), sm)

    def test_every_model_linked_with_canonical_title_privacy(self):
        for s in G.HUBS:
            t = read(s)
            self.assertIn("<title>What runs on %s? %d open models</title>" % (GNAME[s], len(SEL)), t)
            self.assertIn('<link rel="canonical" href="%s/kv/fit/%s/">' % (G.SITE, s), t)
            for m in SEL:
                self.assertIn('href="../%s-on-%s/"' % (m["slug"], s), t)
            for needle in ('href="../../table/?v=%d' % GB[s], 'href="../../doctor/', G.PACK, G.TRADEMARK, "../../../assets/counter.js"):
                self.assertIn(needle, t, s + " " + needle)
            self.assertEqual(t.count('<p id="privacy-line"'), 1)
            self.assertNotRegex(t, r"geolocation|getUserMedia|fetch\(|XMLHttpRequest")

    def test_labels_every_cell_and_measured_only_with_a_row(self):
        for s in G.HUBS:
            t = read(s)
            cells = len(SEL) * len(G.HUB_COLS)
            measured = len(re.findall(r'data-measured="', t))
            calculated = len(re.findall(r'data-calculated="', t))
            self.assertEqual(measured + calculated, cells, s)
            want = sum(1 for m in SEL for ctx, kv in G.HUB_COLS if s == G.MEASURED_GPU and (m["id"], ctx, kv) in MEAS)
            self.assertEqual(measured, want, s)
            if s != G.MEASURED_GPU:
                self.assertIn("We have not measured this card", t)
            else:
                self.assertGreater(measured, 0)

    def test_counts_match_the_cells(self):
        for s in G.HUBS:
            t = read(s)
            for ctx, kv in G.HUB_COLS:
                st = [G.cell(m, GB[s], "Q4", ctx, kv, MEAS, s)["st"] for m in SEL]
                line = "%s, %s: %d fit, %d tight, %d do not fit" % (G.ctx_label(ctx), kv, st.count("fits"), st.count("tight"), st.count("no"))
                self.assertIn(line, t, s)

    def test_pack_is_described_as_6gb_only(self):
        for s in G.HUBS:
            self.assertIn("6 GB card only", read(s))


RUN = {"fits": "fits", "spills": "spills into shared memory", "OOM": "out of memory"}


def visible(fragment):
    return " ".join(re.sub(r"<[^>]+>", " ", fragment).replace("&#x27;", "'").split())


def q_table(page, wq):
    """{(ctx, kv): (css class, main label, whole cell text)} for one weights table."""
    table = re.search(r"<h2>%s weights</h2><table>(.*?)</table>" % wq, page, re.S).group(1)
    out = {}
    for ctx, cells in re.findall(r"<tr><th>(\d+)K context</th>(.*?)</tr>", table, re.S):
        for kv, (cls, body) in zip(("f16", "q8_0"), re.findall(r'<td class="(\w+)"[^>]*>(.*?)</td>', cells, re.S)):
            out[(int(ctx) * 1024, kv)] = (cls, visible(body.split("<span")[0]), visible(body))
    return out


def headline(page):
    cls, body = re.search(r'<span class="verdict ([\w-]+)">(.*?)</span>', page, re.S).groups()
    return cls, visible(body)


class MeasuredOverrides(unittest.TestCase):
    """1 Dec 2026: where we ran the cell on the 6 GB card, the run is the headline; a calculation never contradicts it unlabelled."""
    def measured_models(self):
        ran = {k[0] for k in MEAS}
        return [m for m in SEL if m["id"] in ran]

    def page_6gb(self, mid):
        m = next(x for x in SEL if x["id"] == mid)
        return read("%s-on-%s" % (m["slug"], G.MEASURED_GPU))

    def test_headline_is_the_run_wherever_one_exists_and_nowhere_else(self):
        for m in SEL:
            for s, n, v in G.GPUS:
                cls, text = headline(read("%s-on-%s" % (m["slug"], s)))
                row = MEAS.get((m["id"], 32768, "f16")) if s == G.MEASURED_GPU else None
                if row:
                    self.assertEqual(text, "Measured: %s at Q4, 32K context, f16 KV" % RUN[row["status"]], m["id"])
                    self.assertEqual(cls, "v-fits" if row["status"] == "fits" else "v-no", m["id"])
                else:
                    self.assertNotIn("Measured", text, m["id"] + " " + s)

    def test_a_contradicted_calculation_is_said_under_the_headline(self):
        t = self.page_6gb("openbmb/MiniCPM3-4B")
        self.assertIn("A calculation from config.json says this fits. Our run contradicts it.", t)
        for mid in ("meta-llama/Llama-3.1-8B-Instruct", "Qwen/Qwen2.5-1.5B-Instruct"):
            self.assertNotIn("Our run contradicts it", self.page_6gb(mid), mid)

    def test_q4_cells_lead_with_the_run(self):
        for m in self.measured_models():
            cells = q_table(self.page_6gb(m["id"]), "Q4")
            for key, (cls, label, whole) in cells.items():
                st = MEAS[(m["id"], *key)]["status"]
                self.assertEqual(label, "Measured: " + RUN[st], "%s %s" % (m["id"], key))
                self.assertEqual(cls, "fits" if st == "fits" else "no", "%s %s" % (m["id"], key))
                self.assertIn("calculated:", whole)
        bad = q_table(self.page_6gb("openbmb/MiniCPM3-4B"), "Q4")[(32768, "q8_0")][2]
        self.assertIn("our run contradicts this", bad)

    def test_q8_never_fits_where_the_run_says_it_cannot(self):
        for m in self.measured_models():
            cells = q_table(self.page_6gb(m["id"]), "Q8")
            for key, (cls, label, whole) in cells.items():
                r = MEAS[(m["id"], *key)]
                if r["status"] != "fits":
                    self.assertEqual((cls, label), ("no", "Doesn't fit"), "%s %s" % (m["id"], key))
                    self.assertIn("smaller Q4 file", whole)
                elif cls != "no":
                    total = G.weights_bytes(m, "Q8") + r["kv_buffer_mib"] * 2 ** 20
                    self.assertLessEqual(total, G.usable_bytes(6), "%s %s" % (m["id"], key))
        cls, label, whole = q_table(self.page_6gb("openbmb/MiniCPM3-4B"), "Q8")[(4096, "f16")]
        self.assertEqual((cls, label), ("no", "Doesn't fit"))
        self.assertIn("KV buffer we measured (3,100 MiB)", whole)

    def test_lead_sentence_names_a_context_that_ran(self):
        for m in self.measured_models():
            t = visible(self.page_6gb(m["id"]))
            self.assertNotIn("does not exceed the limit", t, m["id"])
            hit = re.search(r"In our runs at Q4, the largest context in the grid that fitted is (\d+)K \((\w+) KV cache\)", t)
            self.assertTrue(hit, m["id"])
            self.assertEqual(MEAS[(m["id"], int(hit.group(1)) * 1024, hit.group(2))]["status"], "fits", m["id"])
        self.assertIn("fitted is 4K (f16 KV cache)", visible(self.page_6gb("openbmb/MiniCPM3-4B")))

    def test_description_and_questions_report_the_runs(self):
        for m in self.measured_models():
            t = self.page_6gb(m["id"])
            desc = re.search(r'<meta name="description" content="([^"]*)"', t).group(1)
            st = MEAS[(m["id"], 4096, "f16")]["status"]
            self.assertIn("at 4K: %s in our run" % {"fits": "fits", "spills": "spills", "OOM": "out of memory"}[st], desc, m["id"])
            ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', t, re.S).group(1).replace("<\\/", "</"))
            answers = [q["acceptedAnswer"]["text"] for q in ld["mainEntity"]]
            for a in answers:
                self.assertNotRegex(a, r"\((Fits|Tight|Doesn't fit)\b", m["id"])
                self.assertIn("our", a.lower(), m["id"])
        answers = visible(self.page_6gb("openbmb/MiniCPM3-4B"))
        self.assertIn("32K context ran out of memory", answers)
        self.assertIn("with q8_0 it ran out of memory", answers)

    def test_the_formula_gap_is_stated_only_where_there_is_one(self):
        line = "llama.cpp allocated a 3,100 MiB KV cache buffer at 4K with f16, where the calculation from config.json gives 139.5 MiB"
        self.assertIn(line, visible(self.page_6gb("openbmb/MiniCPM3-4B")))
        for mid in ("meta-llama/Llama-3.1-8B-Instruct", "allenai/OLMoE-1B-7B-0924", "Qwen/Qwen2.5-1.5B-Instruct"):
            self.assertNotIn("where the calculation from config.json gives", visible(self.page_6gb(mid)), mid)

    def test_hub_counts_use_the_runs(self):
        t = read("rtx-3050-6gb")
        for line in ("32K, f16: 8 fit, 2 tight, 20 do not fit", "32K, q8_0: 12 fit, 0 tight, 18 do not fit"):
            self.assertIn(line, t)
        self.assertIn("a measured run replaces the calculation", t)
        self.assertIn("our run contradicts this", t)
        for s in G.HUBS[1:]:
            self.assertIn("<h2>Calculated counts</h2>", read(s))

    def test_measured_cells_are_not_struck_through(self):
        for page in [self.page_6gb(m["id"]) for m in self.measured_models()] + [read("rtx-3050-6gb")]:
            for tag in re.findall(r'<td class="no" data-(?:measured|override)[^>]*>', page):
                self.assertIn("text-decoration:none", tag)


class Selection(unittest.TestCase):
    def test_four_measured_then_official_newest_first_at_most_72b(self):
        measured = sorted({k[0] for k in MEAS} & {m["id"] for m in G.eligible(MODELS, PARAMS, official_only=False)})
        self.assertEqual(len(measured), 4)
        self.assertEqual([m["id"] for m in SEL[:4]], measured)
        rest = SEL[4:]
        self.assertEqual(len(rest), 26)
        for m in rest:
            self.assertIn(m["id"].split("/")[0], G.OFFICIAL_ORGS, m["id"])
            self.assertLessEqual(m["p"], G.MAX_PARAMS_B)
        dates = [(m["released"], m["id"]) for m in rest]
        self.assertEqual(dates, sorted(dates, reverse=True))
        for bad in ("nvidia/", "NousResearch/", "ccore/", "xtools-at/", "webAI-Official/", "dphn/", "farbodtavakkoli/", "taobao-mnn/"):
            self.assertFalse(any(m["id"].startswith(bad) for m in SEL), bad)

    def test_2026_models_have_sourced_params(self):
        for mid in ("google/gemma-4-E4B-it", "google/gemma-4-12B-it", "google/gemma-4-31B-it", "Qwen/Qwen3.8-27B", "Qwen/Qwen3.5-0.8B", "ibm-granite/granite-4.1-3b",
                    "ibm-granite/granite-4.1-8b", "LiquidAI/LFM3-1.7B", "Qwen/Qwen3.6-35B-A3B", "Qwen/Qwen3.8-Flash-Next", "zai-org/GLM-5.3-Flash"):
            e = PARAMS[mid]
            self.assertTrue(e["p"] and e["source"].startswith("https://huggingface.co/"), mid)
        for mid in ("Qwen/Qwen3.8-Flash-Next", "zai-org/GLM-5.3-Flash", "Qwen/Qwen3.6-35B-A3B"):
            self.assertTrue(PARAMS[mid]["moe"] and PARAMS[mid]["active"] and PARAMS[mid]["active_source"], mid)
        self.assertIsNone(PARAMS["deepseek-ai/DeepSeek-V4-Pro-0813"]["p"])      # blank when neither the safetensors index nor the card gives a count


class AtlasKvFormula(unittest.TestCase):
    """Hybrid and sliding-window KV use the Atlas formula, not plain GQA (layers x kv_heads x head_dim x 2 x bytes x ctx)."""
    def page_totals(self, slug):
        t = read(slug)
        tbl = re.findall(r"<table>(.*?)</table>", t, re.S)[0]
        out = {}
        for tr in re.findall(r"<tr><th>(\d+)K context</th>(.*?)</tr>", tbl, re.S):
            tds = re.findall(r'<span class="sub">([\d.]+) GiB of', tr[1])
            out[int(tr[0]) * 1024] = (float(tds[0]), float(tds[1]))
        return out

    def test_sliding_window_model(self):
        m = next(x for x in SEL if x["id"] == "google/gemma-4-12B-it")
        r = m["row"]
        self.assertEqual(m["att"], "sliding")
        shown = self.page_totals("%s-on-rtx-4090-24gb" % m["slug"])
        for ctx in G.CTXS:
            atlas = G.ATLAS_KV(r, ctx, 2)
            plain = r["layers"] * r["kv_heads"] * r["head_dim"] * 2 * 2 * ctx
            want = (G.weights_bytes(m, "Q4") + atlas) / G.GiB
            self.assertAlmostEqual(shown[ctx][0], want, places=2, msg="ctx %d" % ctx)
            if ctx > r["window"]:
                self.assertLess(atlas, plain)                                   # sliding layers stop growing at the window
                self.assertNotAlmostEqual(shown[ctx][0], (G.weights_bytes(m, "Q4") + plain) / G.GiB, places=2)
            local = r["layers"] - r["global_layers"]
            expect = 2 * r["kv_heads"] * r["head_dim"] * (r["global_layers"] * ctx + local * min(ctx, r["window"])) * 2
            self.assertEqual(round(G.kv_bytes(m, ctx, "f16")), expect)
        self.assertIn("sliding-window formula", read("%s-on-rtx-4090-24gb" % m["slug"]))

    def test_hybrid_model(self):
        m = next(x for x in SEL if x["id"] == "Qwen/Qwen3.8-27B")
        r = m["row"]
        self.assertEqual(m["att"], "hybrid")
        shown = self.page_totals("%s-on-rtx-4090-24gb" % m["slug"])
        for ctx in G.CTXS:
            expect = 2 * r["attn_layers"] * r["kv_heads"] * r["head_dim"] * 2 * ctx   # full-attention layers only
            plain = r["layers"] * r["kv_heads"] * r["head_dim"] * 2 * 2 * ctx          # what a plain GQA reading of config.json would give
            self.assertEqual(round(G.kv_bytes(m, ctx, "f16")), expect)
            self.assertLess(expect, plain)
            self.assertAlmostEqual(shown[ctx][0], (G.weights_bytes(m, "Q4") + expect) / G.GiB, places=2)
        t = read("%s-on-rtx-4090-24gb" % m["slug"])
        self.assertIn("recurrent", t)                                               # the Atlas note: recurrent state is a separate cost, not counted
        self.assertIn("full-attention layers only", t)


class Trademark(unittest.TestCase):
    def test_footer_line_on_every_page_and_the_index(self):
        for u in URLS:
            self.assertEqual(read(u).count(G.TRADEMARK), 1, u)
        self.assertEqual((OUT / "index.html").read_text(encoding="utf-8").count(G.TRADEMARK), 1)


if __name__ == "__main__":
    unittest.main()
