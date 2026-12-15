# rynaut.github.io

Free, browser-only tools from Rynaut ([https://www.youtube.com/channel/UCwNVZ4uMCIuU40-CUR-iUxQ?sub_confirmation=1](https://www.youtube.com/channel/UCwNVZ4uMCIuU40-CUR-iUxQ?sub_confirmation=1)). Nothing you type leaves your browser.

| Tool | What it does |
|---|---|
| [`/kv/`](https://rynaut.github.io/kv/) | **Where does my GPU memory go?** Weights, KV cache (reserved vs paged), gradients, optimizer states, activations and logits for LLM inference and training. |
| [`/tokens/`](https://rynaut.github.io/tokens/) | **What will my LLM bill be, and what cuts it?** Monthly bill and the saving from each lever: retries, context trimming, prompt caching, model routing. |
| [`/quick-check/`](https://rynaut.github.io/quick-check/) | **AI Agent Boundary Quick Check.** 10 yes/no questions, one per production boundary. |

## Use it, fork it
Licensed under [Apache-2.0](LICENSE). Use the tools, fork them, adapt the formulas for your own stack. Each page is a single HTML file with no build step and no dependencies. Every formula and its source is shown on the page.

Found a wrong number or want a model preset added? Open an issue with the source (the model's `config.json` or the paper).

Estimates, not guarantees. Not a certification or audit.
