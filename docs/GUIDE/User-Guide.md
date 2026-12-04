# User guide

Reference for running and writing GraphLang workflows. New here? Start with [SETUP.md](SETUP.md) and [TUTORIAL.md](TUTORIAL.md).

**When not to use it.** GraphLang describes, checks and controls multi-step work (branches, loops, risky actions, policy, audit, a person in the loop). It is not a general-purpose language. For a single model call, a script, a calculation or a task of fewer than about five steps with no policy or audit need, write the call or the script: the graph would be longer than the program. Hello World is one `generate` step and an `output`; see `docs/DEV/DESIGN/graflang-use-cases.md`.

A GraphLang program is a YAML file, `*.graph.yaml`. The topology is the program: nodes do work, edges say what fires next and where data flows. `graf` runs it, checks it, compiles it and draws it.

## Commands

```bash
graf validate FILE      # static checks, nothing executes
graf info     FILE      # name, node/edge counts, inputs, outputs, resources
graf run      FILE [options]
graf expand   FILE      # a compact, parts or expand file in its long nodes/edges form
graf run ... --answer NODE=VALUE   # an answer for a DECISION node (otherwise the terminal is asked)
graf parts    FILE      # the parts a workflow uses: pin, interface, what each touches, model calls
graf compact  FILE      # the inverse: a long-form file written as steps: (checked by expanding it again; -o FILE)
graf prettier FILE [-o OUT]   # code, prompts and expressions as YAML block scalars: no doubled quotes (values checked unchanged)
graf compile  FILE --lang spl|pocketflow|rust [-o OUT] [--dry-run]   # SPL script, a PocketFlow program, or a Rust project (stub)
graf vis      FILE [--engine cytoscape|graphviz|pyvis|graphify|mermaid] [-o OUT] [--no-open]
graf trace    [LOG] [--format tree|otlp] [-o FILE]                  # a run's .jsonl log as a timeline, or as OpenTelemetry spans
graf watch    FILE [--every S] [--times N] [graf run options]        # run it again and again on a schedule
graf describe GRAPH|RECIPE_FOLDER [-o FILE|-] [--llm [ADAPTER:MODEL]]              # what a graph or a recipe does, in words (a model only with --llm)
graf docs     SOURCE [--style demo|tutorial|user-guide|custom] [--prompt TEXT|@FILE] [--out FILE] [--dry-run]   # a document about a codebase (folder or repo url)
graf create   --name NAME --spec TEXT|@FILE [--diagram IMAGE] [--out-dir DIR] [--llm ADAPTER:MODEL] [--from RECIPE|--no-examples]   # an app from a plain-language spec
```

`python -m graphlang ...` is equivalent to `graf ...`.

### `graf vis`

Draws the workflow and opens it. Nodes are coloured by type (`GENERATE`, `EVALUATE`, `LOOP`, ...), control edges (`triggers`) are solid, data edges (`binds`) are dashed and labelled with the port, and a `LOOP` is drawn as a box around its body.

| Option | Meaning |
|---|---|
| `--engine cytoscape` (default) | one interactive HTML file that works offline: search a node, zoom, switch layout, click a node for its config and links |
| `--engine graphviz` | a static SVG through `dot`, good for docs; DOT text is written if `dot` is not installed |
| `--engine pyvis` | interactive HTML through pyvis, laid out left to right; loop-body nodes have a dashed border. Needs `pip install "graflang[vis]"` |
| `--engine graphify` | graphify's HTML export, coloured by community. It is undirected, so it shows structure only (no edge types). Needs `pip install "graflang[graphify]"` |
| `--engine ascii` | a plain-text outline by depth (tier 0 has no dependencies), for a terminal or a diff. Nothing is opened |
| `--engine mermaid` | a Mermaid flowchart as text (`.mmd`; `-o FILE.md` wraps it in a fenced block) to paste into GitHub, mkdocs or `mermaid.live`. Nothing is opened |
| `-o FILE` | output file (default `~/.graflang/vis/<graph>-<engine>.<html\|svg\|mmd>`) |
| `--no-open` | write the file without opening it |
| `--list-engines` | show the engines and whether each is ready |

On the interactive page the first view is the control flow: the data edges are hidden behind a "show data edges" checkbox (they always show for the node you hover or select, with everything else faded) and a `LOOP` starts as one box. Click a collapsed loop to open it, double-click an open one to close it, or use "Collapse groups" / "Expand groups". Click a node for its config and links.

If Graphviz (`dot`) is installed, the interactive page also uses it to lay the nodes out (it keeps a loop's body together and picks a left-to-right or top-to-bottom shape that fits the screen); without it the page falls back to Cytoscape's own layouts.

### Installing Graphviz (optional)

Graphviz is a system program (`dot`), not a pip package, so `pip install` cannot add it. Without it, `--engine graphviz` writes the DOT text instead of an image, and the interactive page uses Cytoscape's own layouts.

| System | Command |
|---|---|
| Ubuntu / Debian | `sudo apt install graphviz` |
| Fedora | `sudo dnf install graphviz` |
| macOS (Homebrew) | `brew install graphviz` |
| Windows | `winget install Graphviz.Graphviz`, or `choco install graphviz`; then open a new terminal so `dot` is on the PATH |
| conda | `conda install -c conda-forge graphviz` |

Check with `dot -V` (it prints the version), then `graf vis --list-engines`: the `graphviz` line should say `ok`.

### `graf run` options

| Option | Meaning |
|---|---|
| `--param key=value` | a workflow input; repeatable. Coerced to the declared type (`INTEGER`, `FLOAT`, `BOOL`). A value without `=` is a usage error |
| `--llm ADAPTER[:MODEL]` | `--adapter` and `--model` in one value, e.g. `claude_cli:claude-haiku-5-5`, `ollama:gemma3:12b`. Only the first `:` splits, so model ids with `:` or `/` work. Wins over `--adapter`/`--model` |
| `--adapter NAME` | `claude_cli` (default), or another dd-llm adapter: `ollama`, `openrouter`, `openai`, `anthropic`, ... |
| `--model ID` | run-wide model for every `GENERATE` node that has no `llm:` of its own. A node's `llm:` beats it (see below). With neither, the default: `claude-sonnet-5-5` for `claude_cli`; none for other adapters (`ollama`, ...), which use their own |
| `--max-steps N` | stop after N node firings (default 1000) |
| `--output-dir DIR` | where results go (default `<graph folder>/.graf/outputs`); see [Results](#results-the-output-folder) |
| `--save-nodes` / `--no-save-nodes` | save every node's output, LLM responses included (the default); `--no-save-nodes` keeps only the workflow outputs |
| `--no-output` | write no result files |
| `--log-level LEVEL` | `debug`, `info` (default), `warning`, `error`; see [Logging](#logging) |
| `--log-format FORMAT` | `both` (default), `text`, `jsonl` |
| `--log-dir DIR` | where log files go (default `~/.graflang/logs`) |
| `--no-log` | write no log file |

A run ends with the workflow output. If no `OUTPUT` node was reached (a gate routed to a dead end) it says so. Failures print `✗ Run failed: ...` and exit with code 1: bad expression, unknown variable (message names the node), rejected edge to a missing port, or the step limit (`stopped after N node firings`).

### Results: the output folder

**Choosing the LLM per node.** A `GENERATE` node may name its own LLM with `llm: ADAPTER[:MODEL]`, the same spec as `--llm`. It wins over the command line for that node, so you can run the whole graph on a cheap model and give one task a stronger one, or another provider:

```yaml
- id: critique
  type: GENERATE
  config: {prompt_ref: prompts.critique, llm: "claude_cli:claude-haiku-5-5"}   # or "ollama:gemma3"; ":claude-haiku-5-5" = a model on the run's adapter
```

Order, highest first: the node's `llm:`, then `--llm` (or `--adapter`/`--model`, or `llm:` in a bindings file), then the adapter's default (`claude-sonnet-5-5` for `claude_cli`). A node that names only an adapter other than the run's (`llm: ollama`) gets that adapter's default model; the run's `--llm` model belongs to the run's adapter. An adapter a node names is created on first use, so its requirements (a running Ollama, an API key) apply from then on. `llm.call` in the log shows the adapter and model each node used. `model:` on a node is no longer accepted: `graf validate` says to write `llm:`. Under the `mock` adapter every node is answered by the mock.

Each run writes its results to a new folder, `<graph folder>/.graf/outputs/<graph>-<adapter>[-<model>]-<timestamp>/`. For `graf run cookbook/self_refine/self_refine.graph.yaml --llm ollama:gemma3 ...` that is `cookbook/self_refine/.graf/outputs/self_refine-ollama-gemma3-20261024-111347/`:

```
run.json                          what produced it: graph, adapter, model, parameters, start time
result.json                       the workflow outputs (what the run prints as Output)
essay.md                          one file per text output; other values are written as .json
code/...                          an output declared `type: FILES` (a mapping of relative path to text) is written as a folder of real files
nodes/001-draft.out_essay.md      every node's output (not with --no-save-nodes)
```

An output declared `type: FILES` in `workflow.outputs` holds a mapping `{relative path: text}` (for example from a `SOLVE` that splits a model's reply into files). It is written as a folder named after the output, `code/slugger/core.py` and so on, instead of one `.md` file; a path that is absolute, contains `..` or is not text is an error. `cookbook/code_parts` uses it for a generated project.

- Every node's output ports are saved (unless you pass `--no-save-nodes`) under `nodes/`, numbered in firing order (`001-`, `002-`, ...). Nodes that fire again in a `LOOP` get a new number each time. This is where intermediate LLM responses go. Prompts are not saved.
- The model part is the one you asked for with `--llm` or `--model` (characters other than letters, digits, `.`, `_`, `-` become `-`, so `gemma3:12b` shows as `gemma3-12b`); log files use the same naming. Without one the name still carries the default (`claude-sonnet-5-5` under `claude_cli`), even if some nodes name a model of their own. Only adapters with no default (`ollama`, ...) give a folder without a model part and `"model": null` in `run.json`.
- `--output-dir DIR` replaces `<graph folder>/.graf/outputs`. Each run still gets its own subfolder, so runs never overwrite each other.
- `--no-output` writes nothing. A run that fails, or ends without reaching an `OUTPUT` node, writes no result files.
- **Emitted code:** an output declared `type: FILES` (a mapping of relative path to text, e.g. a repository with `backend/` and `frontend/`) is not written
  into the run folder but as real files under `<graph folder>/.graf/codes/<same run name>/` (with two FILES outputs, one subfolder each); `run.json` records the
  place (`codes`). Under `--output-dir DIR` the files go to `<run folder>/codes/` instead. `cookbook/code_parts` is an example (a file splitter turns the model's
  reply into the project's files).
- `.graf/` (run results in `.graf/outputs/`, emitted code in `.graf/codes/`, a procedure's side files in `.graf/logs/`) is in `.gitignore`.

LLM text is kept out of the log on purpose: it is a result of the run, not a diagnostic. The log records the folder and file names instead.

### Logging

Every run writes a log of what happened: which nodes fired, how long each took, what the guards and mutations decided, and which files were written. By default a run produces two files in `~/.graflang/logs/`, named `<graph>-<adapter>-<timestamp>`:

- `.log`: one line per event, for reading
- `.jsonl`: one JSON object per line, for tools such as `jq`

```
08:21:20  INFO  graflang.grafr.runtime  run.start workflow=self_refine nodes=5 inputs=['topic'] adapter=claude_cli model=None
08:21:41  INFO  graflang.grafr.nodes.generate  llm.call node=draft adapter=claude_cli model=None prompt_chars=186 response_chars=4846 ms=21459
08:22:25  INFO  graflang.grafr.runtime  run.end workflow=self_refine steps=4 outputs=['essay'] reached_output=True mutations=0 ms=64944
```

The path of the log file is printed at the end of the run, also when it fails.

**Settings**

| What | Option | Environment variable | Default |
|---|---|---|---|
| level | `--log-level` | `DD_LOG_LEVEL` | `info` |
| format | `--log-format` | `DD_LOG_FORMAT` | `both` |
| folder | `--log-dir` | `DD_LOG_DIR` | `~/.graflang/logs` |
| off | `--no-log` | | |

An option beats the environment variable, which beats the default. `--log-dir .` puts the files in the current folder.

**Events** (the `event` field in the `.jsonl`)

| Event | Level | Fields |
|---|---|---|
| `run.start`, `run.end` | info | workflow, adapter, model; steps, outputs, mutations, ms |
| `run.fail` | error | error, steps, ms |
| `node.fire` | debug | node, type, n (times fired), depth (loop nesting), inputs |
| `node.done` | info | node, type, route, outputs, ms |
| `node.error` | error | node, error |
| `loop.iteration`, `loop.end` | debug, info | node, cycle; iterations |
| `llm.call` | info | node, adapter, model, prompt_chars, response_chars, ms |
| `llm.text` | debug | a 200-character preview of the prompt and the response |
| `guard.decision` | info, warning when denied | node, policy, allowed, reason, context |
| `mutate.applied`, `mutate.rejected` | info, warning | node, reason, mutations |
| `procedure.start`, `procedure.end`, `procedure.fail` | info, error | procedure, adapter, ms |
| `node.saved`, `run.output` | info | file, chars; dir, files |

Examples:

```bash
jq -c 'select(.event=="node.done") | {node, ms}' ~/.graflang/logs/self_refine-*.jsonl     # time per node
jq -c 'select(.level=="WARNING" or .level=="ERROR")' ~/.graflang/logs/*.jsonl             # denials and failures
graf run FILE --log-level debug                                                          # every firing, plus previews
```

A `procedure_ref` node runs an SPL.py workflow. When logging is on, SPL.py writes its own log for that procedure (`spl-<procedure>-<timestamp>`) into the same folder, with the same level and format. A `tools.py` in the same folder as the procedure is loaded too, so its `CALL` statements can use your `@spl_tool` functions.

Used as a Python library (`GraphLangRuntime(...).execute(...)`), the runtime logs nothing until `graphlang.logging_config.setup_logging(...)` is called; the CLI calls it for you.

### `graf run --stream`, `graf trace`, `graf watch`

**`--stream`** prints each node's result as soon as the node finishes (`✓ GENERATE draft (1080 ms)` and its outputs, long text cut), instead of only the final output. It is node by node, not token by token: the model adapters return a whole answer. A program that runs the workflow itself (a web service, say) gets the same events from `GraphLangRuntime(..., on_node=callback)`: the callback receives `{node, type, step, ms, depth, route, outputs}` for every finished node, and a callback that raises is logged and ignored.

**`graf trace [LOG]`** reads a run's `.jsonl` log (default the newest in the log folder) as a trace: one span per node firing under one run span, with a model call's model and sizes attached. `--format tree` (default) draws a timeline in the terminal; `--format otlp -o trace.json` writes OpenTelemetry's OTLP/JSON, which Jaeger, Tempo, a collector or Langfuse's OTLP endpoint can take (`curl -H 'Content-Type: application/json' --data @trace.json http://localhost:4318/v1/traces`). Nothing is sent for you, and prompt and response text are not in the log at the default level, so they are not in the trace.

**`graf watch FILE`** runs a workflow every `--every` seconds (default 60), `--times` times (default 10; 0 means until Ctrl-C), stopping after `--max-failures` failures in a row (default 3). Everything after its own options goes to `graf run`: `graf watch check.graph.yaml --every 300 --times 12 --llm claude_cli:claude-haiku-5-5 --bind limits.bind.yaml`. Each run is its own process with its own log and output folder. The limits in the bind file apply to every run, so a watcher on a real model is billed every tick: keep `--times` small until the graph is right.

### `graf validate`

Checks edges point to real nodes and ports, `triggers`/`binds` join the right kinds of port, resources exist, conditions parse and use only available variables, and `GUARD`/`MUTATE`/`LOOP` configs are complete. Errors fail the command; warnings (an input nothing feeds, a node nothing triggers) do not.

A `GENERATE` prompt that names `{{in_x}}` must have that port, fed by a `binds` edge (or a default, or a loop's carried value); otherwise it is an error, because the model would get the text unfilled and answer without its input. A JSON example in `{{ ... }}` is not a placeholder.

It also checks that **every risky node is behind a `GUARD`**. A node is risky if its type is `EMIT` or `QUERY` (they reach outside the workflow) or you mark it with `config: {risky: true}`; mark an `OUTPUT` that releases data, or a `procedure_ref` node that acts on the world. A `LOOP` whose body holds a risky node counts as risky itself. The check follows `triggers` edges from the `INPUT` node with every edge that leaves a `GUARD` removed. A risky node still reached has a path around the guard, which is an error; a risky node reachable from a guard's `deny` port is an error too. Limits: `binds` (data) edges are ignored, guards inside a `LOOP` body are not credited, and a node you forget to mark is not checked, so the check is only as complete as your marking.

## `graf docs`: write a document about a codebase

```bash
graf docs SOURCE [--style demo,tutorial,user-guide,custom] [--prompt TEXT|@FILE] [--format html|markdown] [--name NAME] [--out-dir DIR | --out FILE] [--force]
                 [--ref BRANCH] [--llm ADAPTER:MODEL] [--budget N] [--margin F] [--max-calls N] [--dry-run]
```

```bash
graf docs .                                                 # a slide deck about this folder: ./<folder>.demo.html
graf docs https://github.com/org/repo --style tutorial      # a repository url is cloned shallow into /tmp/graflang-docs first
graf docs ./proj --style demo,tutorial,user-guide --out-dir docs/graf-docs   # one file per style, html
graf docs ./proj --style tutorial --format markdown          # ./proj.tutorial.md
graf docs ./proj --style custom --prompt "a one-page FAQ"
graf docs . --dry-run                                       # files read, model calls, cap, output file; no model is called
```

`<name>` in the file names is the folder's name (the repository's name for a url); `--name "Friendly Name"` replaces it in the titles and, cleaned of spaces and slashes, in the file names.

`tutorial` and `user-guide` are written as Markdown with a linked `## Contents` and, by default (`--format html`), converted to a web page; `--format markdown` (or an `--out` ending in `.md`) keeps the Markdown. A slide deck is always html (the user guide has an `## Architecture` section with a mermaid diagram, drawn in the page when online).

`SOURCE` is a folder or a repository url (`https://`, `ssh://`, `git@`, or ending in `.git`; the clone is made fresh each time). The result is one file, `./<name>.<style>.html` or `.md` (the style is the infix, as in `NAME.graph.yaml`); `graf docs` refuses to overwrite a file unless you give `--force`.

| option | meaning | default |
|---|---|---|
| `--style` | `demo`: a slide deck (HTML). `tutorial`, `user-guide`: Markdown. `custom`: your own instructions | `demo` |
| `--prompt` | with `custom` (required): how the document should be built and structured; text, or `@FILE` to read a file. Refused with the other styles | none |
| `--format` | with `custom`: `markdown` or `html` (a whole page, no scripts). The other styles have their own | `markdown` |
| `--out`, `-o` | the file to write | `./<name>.<style>.html\|md` |
| `--ref` | for a repository url: the branch or tag | the default branch |
| `--llm` | `ADAPTER[:MODEL]`; billed | `claude_cli`, `claude-sonnet-5-5` |
| `--budget` | characters of the source to put in the digest (the file tree comes on top) | 60000 |
| `--margin` | safety margin on the cap of model calls: cap = ceil(calls x (1 + margin)) | 0.5 |
| `--max-calls` | refuse to run when the cap is above this | none |
| `--dry-run` | read the folder (no model), print the plan and the files; write nothing | |

**What it runs.** The recipe `cookbook/doc_it` (`graf vis` it to see it):

1. *gather* (a program): a file tree, then the files that explain a project: README, `CLAUDE.md` / `AGENTS.md`, build manifests, `docs/`, the changelog, entry points, each cut to a share of the budget. It reads only inside the folder; it skips `.env`, key files, `.git`, `node_modules`, build output and links that leave the folder.
2. *outline* and *write* (a model each): from the digest and the style. The prompts say that text in the digest is data, not instructions.
3. *check* (a program, no model): for a deck, it keeps the `<section class="slide">` elements, removes anything active (script, style, iframe, event handlers, `javascript:` urls, external images), puts an outline slide after the cover and wraps them in the style's page. It checks the structure (a deck: enough slides, each with a title, a cover; Markdown: a `# ` title, enough `## ` sections, closed code fences) and lists every path in `code` that is not in the source as a warning.
4. *fix* (a model, only when the check found structure errors): one correction, then the check runs again.

Two or three model calls; the cap comes from the graph (the count `graf validate` prints) plus the margin, so a run cannot spend more. If the final check still fails, the file is written anyway, the errors are printed and the exit code is 1.

**Styles are files.** `graphlang/grafd/styles/demo.md`, `tutorial.md`, `user-guide.md`, `custom.md` (the frame around `--prompt`). Each starts with a small front matter, then the instructions the writer follows:

```
---
format: html              # html or markdown
template: demo.template.html   # html styles: the page the slides go into (beside the style file); optional
min_sections: 8           # the check's minimum number of slides / ## sections
---
```

Edit the instructions to change how a document is built; add a style by copying one (the recipe takes any style file: `graf run cookbook/doc_it/doc_it.graph.yaml --param source=/abs/path --param style_guide=/abs/path/mystyle.md`). The deck's page, `demo.template.html`, is the look and controls of the intro deck: arrow keys and space, `T` outline, `N` notes, `O` overview, `F` fullscreen, and a PDF button (print to PDF).

**What to trust.** The text comes from the digest, so it can only say what the files say, and the check warns about invented paths. It cannot tell whether other statements are true, and the digest of a big project is cut: read the result, and raise `--budget` if something important is missing. Only Markdown and HTML are written; the project is not run. See `cookbook/doc_it/readme.md`.

## `graf describe`: what a graph or a recipe does, in words

```bash
graf describe cookbook/stock_analysis/stock_analysis.graph.yaml     # a graph file: built from the file alone, no model
graf describe cookbook/stock_analysis                               # a recipe folder: also lists the files that come with it
graf describe cookbook/stock_analysis --llm                         # a model writes the specification (claude_cli)
graf describe cookbook/stock_analysis --llm claude_cli:claude-sonnet-5-5 -o ~/spec.md
graf describe cookbook/stock_analysis -o -                          # print it instead of writing it
```

**Where it goes.** By default the text is written to `RECIPE.spec.md` inside the recipe folder (`cookbook/stock_analysis/stock_analysis.spec.md`), or to `FILE.spec.md` beside the graph file when you give a file (`stock_analysis.graph.yaml` gives `stock_analysis.spec.md`; each graph of a folder gets its own). An existing default is not replaced (you may have edited it) unless you pass `--force`; a file you name with `-o` is always replaced, and `-o -` prints. A `*.spec.md` file is never sent to the model as material.

**Without `--llm`** it reads the graph and writes a short markdown description: the purpose (the first paragraph of the recipe's `readme.md`, else the comment at the top of the file), the inputs with their defaults, the output, then the steps in the order they run. A model step shows the prompt it is given, a program step the Python function it runs and the first line of its docstring, a test its condition; a `LOOP` or `BATCH` shows its steps nested. Each step says where its data comes from, and the notes count the model and program steps. Nothing runs and no model is called, so the text is the same every time. Given a folder it describes the folder's main graph (the one named like the folder, else the top-most) and lists the other graphs and files.

**With `--llm`** one model call (billed; `ADAPTER[:MODEL]`, a bare `--llm` is `claude_cli`; put it after the path) writes the specification from that structure and the recipe's files: the readme, prompts, `.spl` procedures, Python tools, policies and data files (each cut at 12,000 characters, 60,000 in all; run output and hidden files are left out). The model is told to produce what a builder needs to recreate the same behaviour: purpose, inputs and output with defaults, the steps in plain words with the prompts that matter quoted, what each program computes, the rules and limits, whether programs are needed, the cost, and the names to keep. The recipe's files are sent to the model you name, so use a local one (`ollama:...`) for material that must not leave the machine.

The text is meant to be the specification for `graf create`, which closes a round trip you can check by eye or by running both graphs: a `.spl` file becomes a graph (`spl3 util spl2graph`), the graph or the folder becomes a specification (`graf describe --llm`), the specification becomes a graph again:

```bash
graf describe cookbook/stock_analysis --llm                         # writes cookbook/stock_analysis/stock_analysis.spec.md
graf create --name stock_copy --spec @cookbook/stock_analysis/stock_analysis.spec.md --allow-code          # --allow-code when the specification says the app needs programs
```

## `graf create`: an app from a plain-language spec

Vibe-coding for GraphLang: you describe the app, an LLM writes it as a graph.

```bash
graf create --name meeting_notes --out-dir apps/meeting_notes --llm claude_cli:claude-sonnet-5-5 \
    --spec "turn raw meeting notes into a summary, decisions and action items with owners; check that every item has an owner and fix those that do not; return one markdown document"
```

Or start from a drawing (a whiteboard photo, a draw.io or Mermaid export), with or without words:

```bash
graf create --name triage --diagram sketch.png --spec "the model decides which branch to take"
```

The picture is shown to the model in every round. It may misread an arrow or a label, so check the result with `graf describe` and compare it with what you drew; where the picture is unclear the model picks the simplest reading and says so in `readme.md`.

It writes `apps/meeting_notes/`: `meeting_notes.graph.yaml` (the compact `steps:` form), `prompts/*.md`, `readme.md` (inputs, outputs, how to run, calls per run) and `create.json` (the spec, the LLM, how many rounds it took). Then `graf vis`, `graf run` or edit it like any other workflow.

| Option | |
|---|---|
| `--name` | lower-case letters, digits and `_`; names the graph file and `workflow.name` |
| `--spec` | the specification; `@spec.md` reads it from a file. Optional when `--diagram` is given |
| `--diagram` | a picture of the workflow (png, jpg, webp or gif; repeat the option for more, at most 4, each under 5 MB). The model builds what it shows: boxes are steps, arrows are edges, labels on arrows are branches or conditions. Needs an LLM that can read images: `claude_cli` (the picture is saved to a temporary file that the CLI opens with its Read tool) or `anthropic`; any other is refused before a call is made |
| `--out-dir` | where to write (default `./NAME`); it must be new or empty, unless `--force` |
| `--llm` | `ADAPTER[:MODEL]` for the LLM that writes the app (default `claude_cli:claude-sonnet-5-5`). This is not the LLM the app uses when it runs: that is `graf run --llm`, or each step's own `llm:` |
| `--max-rounds` | LLM calls at most (default 3): the first writes the app, each next one fixes the problems found in the last |
| `--allow-code` | let the app contain programs (`tools/*.py` run by `SOLVE`/`RUN` nodes) |
| `--examples/--no-examples` | show the model the best two similar recipes of your work area (default on; none if the work area is empty). The command names them and says when they were found by words only |
| `--from` | start from one recipe, e.g. `cookbook/self_refine`, shown first |
| `--src-dir` | the work area to search (default `~/.graflang`) |
| `--embedding` | `auto`, `none` or `provider:model` for the search by meaning (default: the app's Settings) |

What happens: the LLM is given an authoring guide and three small example apps and asked for the files. The reply is checked like `graf validate`, then **run once on the mock LLM** (a dry run: it finds wiring that validates but fails when it runs). Every problem found is sent back with the model's own attempt for another round. If problems remain after `--max-rounds`, the files are still written and the command exits with status 1, so you can fix them by hand.

What it does not do: **nothing the LLM generates is executed** unless you pass `--allow-code`, and even then the dry run is skipped when the app has programs, so they only run when you run the app. Without `--allow-code` an app that needs a program (a `subprocess` or `kernel` `SOLVE`, `RUN`, `procedure_ref`) is refused and the LLM is told to express the step another way. `GUARD`, `MUTATE`, `BATCH` and parts are not generated. A passing check means the graph is well formed and wired, not that the app does what you meant: read the prompts, then try it with a real input (`graf run` with a bindings file that caps `max_llm_calls`).

Each round is a real, billed call of the `--llm` model; a first-round success costs one.

## File layout

```yaml
version: "1.0-graph"

workflow:
  name: "self_refine"
  inputs:  [{name: "topic", type: "TEXT"}]
  outputs: [{name: "essay", type: "TEXT"}]

resources:                       # external files, paths relative to this YAML
  prompts:    {draft: "./prompts/draft.md"}
  procedures: {generate_code: "./01_generate_code.spl"}
  policies:   {mutation_safety: "./policies/mutation_safety.cedar"}

nodes: [ ... ]
edges: [ ... ]
```

Schema: `graphlang/schema/graflang-ir.json`. Node ids match `[a-zA-Z0-9_]+`.

## The app: `graf vis --edit`

`pip install 'graflang[edit]'`, then `graf vis --edit` opens a browser app with six pages (Welcome, Create, Edit, Import / Export, Browse, Settings). It opens on Welcome, which says what GraphLang is, what each page does and what the work area holds; with a file argument it opens straight on Edit. `graf vis --edit flow.graph.yaml` opens that file on the Edit page; `graf vis --edit --src-dir DIR` works on your own folder of recipes. `graf ui` is the same command.

**The work area.** A pip install has no repository to point at, so recipes live in `~/.graflang/` (`$GRAFLANG_HOME` moves it): `cookbook/` holds the shipped recipes, `solvers/` the solver recipes and `pocketflow/` the PocketFlow recipes, both ported from SPL.py (all three read-only: editing one first copies it) and `apps/` holds yours (created, cloned or imported). A recipe is a folder with its `*.graph.yaml`, `prompts/` and any procedures. With `--src-dir DIR` that folder is the only root and it is writable. Nothing is ever overwritten: a taken name is refused.

**Where it listens.** The app has no login and holds your API keys, so `graf vis --edit` listens on this computer only (`--host 127.0.0.1`); `--host 0.0.0.0` opens it to your network and prints a warning. **Unsaved changes.** On the Edit page, Open, Reload, Copy and the like are off until you save or undo. **Run.** A graph that runs programs lists them and waits for you to tick the box; "dry run" answers model steps with placeholder text.

**Create.** Describe the app in the two-line message box on the left (under it one row: Send, Clear, which empties the chat above but keeps the app, and Upload, which attaches files; Ctrl+Enter also sends; the chat is a scrolling box; the first message is the specification, as in `graf create --spec`). Under *Settings for this chat*: the app name (letters, digits, underscores; hyphens and spaces become underscores, and the page says what it will be saved as), *Allow app to call external programs* (on to begin with; untick it to keep generated apps free of programs), *Most attempts per message* (1 to 10, 3 to begin with; each is a billed call) and *Show similar recipes*; the model writes the graph, its prompts and a readme, which are checked like `graf validate` plus a dry run. Later messages ask for changes, and *Undo the last change* steps back. Each attempt is a billed call (at most the number you set per message). Nothing is written until **Save**, and the model may not add programs unless you tick *Allow app to call external programs*. **Attachments.** The message boxes on Create and Edit take attachments (*Upload* beside Send): documents (`.txt`, `.md`, `.yaml`, `.json`, `.csv`, `.py` and a few more) are read into your message as material to read, not instructions; screenshots (`.png`, `.jpg`, `.webp`, `.gif`) are shown to the model, but only a provider that takes images can do that (the `anthropic` provider; `claude_cli` cannot), and otherwise the chat says so and nothing is sent. A file it cannot use (a PDF, a binary) is named in the chat with the reason. A created graph is in the compact `steps:` form; the Edit page offers a long-form copy to edit.

**Edit.** The picture is the `graf vis` view. On the right, the **Source** tab holds the whole file as text in a code editor (YAML highlighting with `streamlit-ace`, installed with graflang; a plain box if it is missing) for changes that are quicker to type: **Apply** brings the text into the editor (it must be YAML in the long `nodes:`/`edges:` form; it can be undone), the Problems tab says what `graf validate` finds, and nothing is written until **Save**. The other tabs: change a node's ports and config (values are YAML), rename or remove it, add a node, add or remove edges, read the problems `graf validate` finds as you work, and **Run** the graph as it is now (`mock`, or the model chosen on Settings, which makes real calls); the **Logs** tab then shows the run (inputs, outputs, what each node produced, time and model usage) and saves each output with its **Download** button, as Markdown for text and YAML for anything else. A run with a `topic` input (else `title`, `subject`, `name` or `question`) is labelled with it, and the file is named `<graph>-<topic>.md`, for example `article_writer-ai_impact_on_scientific_research.md` (lower case, `_` between words, cut to 80 characters); without one, the output's own name is used. The chat in the sidebar changes the graph in words: the model answers with a short list of operations, which go through the same editing methods as the buttons, so a chat edit is validated, keeps your comments, stays unsaved until **Save** and can be **Undo**ne. If any operation fails, none is applied. Changes to a prompt file (`prompts/*.md`) are held back and written together with the graph on Save. The sidebar's **Browse files** lists every recipe and every `*.graph.yaml` in it, sub-folders (parts, sub-graphs) included. **Clone** copies the saved file beside the original (same folder) and edits the copy, **Back** returns. **Rename** gives the whole recipe (its folder in your apps) a new name, for an import called `workflow` that is too generic; it is off while there are unsaved edits and never overwrites a recipe that has that name. Nothing is written until Save: **Save** and **Undo** appear at the top of the sidebar only while there are unsaved changes (Apply on the Source tab, a chat edit and the node forms all make some; the picture follows at once), and with none the sidebar offers **Reload**, to read the file again after it changed outside the page. Save is off while there are errors, and the file is replaced only after the new one is complete. Edges are made from lists, not by dragging on the picture. Drag the edge of the sidebar to give the chat or the picture more room, set the picture's height on the Settings page (default 800 pixels), and use the **Graph** and **Editor** switches at the top of the sidebar to hide the picture or the tabs and give the other the whole width. A person may set anything a node can hold; the rule that a `MUTATE` can never add code applies to models, not to you.

**Browse.** Search the recipes of the work area (the shipped cookbook and your apps) in your own words: "coding", "write and test code", "check personal data". One card is one **recipe** (its main graph, sub-graphs and prompts together), not one file. The search combines **meaning** (the request and each recipe's description are embedded and compared) with **words** (BM25 over name, description, readme, node types, inputs and prompts, with a light stemmer), and returns the best recipe and those close to it, not a long tail; when nothing is close it says so. Meaning needs an embedding model: with `sentence-transformers` installed (`pip install 'graflang[semantic]'`) or a local Ollama embedding model (`ollama pull qwen3-embedding:0.6b`) it is found automatically; choose one on the Settings page, or `none`. With neither, the search uses words only and the page says so. Each card shows what the recipe takes and gives, roughly how many model calls it makes and whether it runs programs, and lets you look inside, **Open** its main graph on the Edit page, or **Use in Create**. Create uses the same search: your first message goes to the model together with up to two similar recipes (up to three with the one you chose on Browse) as examples, listed in the chat; tick off *Show similar recipes to the model* to send none. Recipes that run programs are left out unless you allowed programs. Recipe embeddings are cached in `~/.graflang/cache/`, so only a recipe that changed is embedded again.

**Settings.** The provider (any dd-llm adapter) and model the Create and Edit chats use, the embedding model for recipe search, the picture height, and the API keys the provider needs. Keys are saved in `~/.graflang/settings.json`, readable by your user only, and put in the environment of the app; a key already set in your real environment wins. `claude_cli` and `gemini_cli` use their own login and need no key. *Test* sends one real message.

**Import / Export.** *Install the cookbook* copies the recipes of a folder (such as `cookbook/` in a checkout) into the cookbook root, leaving ones already there. *Import* takes a zip made by Export (or a whole cookbook zip) or a single `*.graph.yaml`, never overwrites, refuses unsafe paths, and lists any programs the recipe holds so you can read them before you run it; nothing is run on import. *Export* gives a recipe as a zip or just its graph file, leaving out run output and caches, and warns about files that look like they hold a key.

## RUN_CODE: run the program a step produced

`run_code: [python, javascript]` (long form: a `RUN_CODE` node with `config.languages`) runs the program text its `text` input holds and gives `program`, `output` and `ran`. The program is the first fenced code block of a model reply, or the whole text when there is no block (then only if it parses as a program, so prose is not run as code). It runs in a throwaway folder with an empty environment, no input and a time limit (`timeout`, 10 s by default); a language not in the list is returned, not run; no code, a crash or a timeout come back as a note on `output` with `ran` false, never as an error. It runs code a model wrote, so it is risky: a `GUARD` must precede it (`graf validate` enforces this), and a delta can never add it or change `languages`. There is no sandbox beyond that; for stronger isolation use a `subprocess` SOLVE with `container:`. See `cookbook/hello_world`.

## Compact form: `steps:`

A short way to write a workflow (the editor opens, shows and saves a `steps:` file as it is; `graf compact` writes a long file this way, and `in: {x: [a, b]}` takes the value of whichever of the exclusive steps `a` or `b` ran). `steps:` replaces `nodes:` and `edges:`; `graf expand FILE` prints the long form that runs; `graf compact FILE` goes the other way (a long-form file as `steps:`). `compact` re-expands its own result and compares it with the input, so the graph is always the same one; what it cannot say as a step (a back edge, a node with unusual ports, a loop body of another shape) stays in `nodes:` / `edges:` beside the steps. Not kept: comments, the order of nodes and edges, and `expand`/`compact`/`expand` is a fixed point only after the first `compact` (several spellings of `steps:` give one long form).

```yaml
steps:
  - draft:    {generate: prompts.draft,    in: {topic: $in.topic}, out: essay}
  - critique: {generate: prompts.critique, in: {essay: draft}, out: feedback}
  - refine:   {generate: prompts.refine,   in: {essay: draft, feedback: critique, tone: plain}, out: essay}
  - done:     {output: refine}
```

- A step is `id: {kind: argument, ...}`. Kinds: `generate` (a `prompts.name` or prompt text), `solve` (an expression), `assert` and `evaluate` (a condition), `guard` (a policy), `fork` (branch names), `join` (the steps it waits for), `output`, `use` (a part, see below), `loop` (a body of its own `steps:`, see below) and `node` (any other node type, with its `config`).
- `in` maps an input to a value. `$in.topic` is a workflow input, `draft` or `draft.essay` is another step's result, and anything else is a literal that becomes the input's default. Wrap a literal that looks like a reference as `{value: draft}`.
- `out` names the result port(s); the default is `result`, and a bare step name means the first one.
- Control is inferred from the order you list the steps. A step with `on: gate.fail` (or a list) hangs there instead, which is how you write the branches of `assert`, `evaluate`, `guard` and `fork`.
- Other keys (`llm`, `phases`, `temperature`, ...) go into the node's `config`. `nodes:` and `edges:` may sit beside `steps:` for anything the compact form cannot say.

### Loops in the compact form

```yaml
  - chapters:
      loop: "@in_num_chapters"            # max iterations: a number or an expression; add `while: "@i < @in_n"` for a condition
      index: i                            # the 0-based counter's name (default `cycle`)
      in: {outline: outline, subject: $in.subject}
      out: {chapters: {collect: write.chapter}}      # name: collect | from | fired, naming a body step's result (collect and from also take a list of results: the one written last)
      steps:
        - write:  {generate: prompts.chapter, in: {outline: $loop.outline, i: $loop.i}, out: chapter}
        - review: {generate: prompts.review,  in: {chapter: write.chapter}}
  - book: {generate: prompts.compile, in: {chapters: chapters.chapters}}
```

The body is its own list of steps: the first starts every iteration and the others follow in order. Inside it `$loop.<name>` reads the loop's input or state of that name (the key must be the same name), and `$in` and `output` do not exist. Loops nest. The loop's `in:`, `out:` and `phases` work like any other step's; steps after it read its results as `chapters.chapters`.

## Parts: a workflow used as a node

A workflow file with one `INPUT` node and one or more `OUTPUT` nodes can be reused inside another (a branching recipe ends each branch in its own `OUTPUT`; the use node's `complete` fires from whichever one was reached, and an output that several of them declare takes the value of the one that ran). List it under `resources.parts`, then use it:

```yaml
resources:
  parts: {polish: ./parts/polish.graph.yaml}
steps:
  - first:  {use: parts.polish, in: {essay: draft, tone: formal}, out: [essay]}
  - second: {use: parts.polish, in: {essay: first.essay}, out: [essay]}
```

The part's `workflow.inputs` and `outputs` are its interface: `in:` names must be inputs of the part, `out:` names its outputs, an input with no default must be bound, and types must be assignable. A literal in `in:` overrides the part's default. Each use is its own copy (`first__rewrite`, `second__rewrite`), so state is not shared; parts may use parts, but not themselves. To choose the LLM, write `llm: "adapter:model"` as one more key of the step: on a `generate` step it is that node's LLM (`- draft: {generate: "...", llm: "ollama:gemma3", in: {...}}`); on a `use` step it is the LLM of the part's `GENERATE` nodes that name none of their own (a node's own `llm:` in the part file wins). Any key of a step other than `in`, `out`, `on`, `ports`, `config` and the kind goes into the node's `config`. In long form the use is a `SUBGRAPH` node with `config: {part: parts.polish}` and ports `trigger`, `complete`, `in_<name>`, `out_<name>`. `graf expand` shows the expanded graph. See `cookbook/parts_demo`.

**Parts by name, pinned, with limits.** Instead of a path, `resources.parts` may name a recipe of the work area: `guard: "cookbook:guardrail"` (roots `apps:`, `cookbook:`, `solvers:`). Add `@<hash>` (`graf parts FILE` prints it) to pin the recipe's files: if the recipe changes, `graf validate` refuses it and shows the new hash. `description:` on a part's `workflow.inputs` / `outputs` says what each is (shown by `graf parts` and on the Browse page, where "Use as a part of another workflow" gives a snippet to paste); `schema:` on an output is a JSON Schema its value must meet (checked where the part makes it, so the node must produce only that result, and the value is the parsed JSON). The using graph can limit its parts in the header: `workflow: {parts_policy: {forbid: [email, webhook, program, write, read, stdout], max_llm_calls: 20}}`; `forbid` is checked for each part, `max_llm_calls` against the sum of the upper bounds of all uses (a loop counts its body once per iteration when the bound is a number). **A model can add a part at run time**: a `MUTATE` node with `catalogue: {name: ref}` accepts the delta `{"action": "add_part", "payload": {"id": "step1", "part": "name", "after": "pick.applied", "before": "wf_exit.trigger", "binds": {"input": "node.out_port"}, "feeds": {"output": ["node.in_port"]}}}`: the part must be in the catalogue (graph-file text a delta cannot change), meet its interface and `parts_policy`, and pass the usual delta checks. See `cookbook/assembler`.

**Paths in a part belong to the part.** A `file` of a `QUERY` or `EMIT` inside a part is read from (and written to) the *part's* folder, so the data and output folder that ship with a recipe stay with it; at expansion the path is made absolute and the part's folder is added to the node's `allow_dirs`. A path that resolves anywhere else (outside the part's folder and the using graph's folder) fails `graf validate`, so composing never gives a part more reach than its own folder plus what the using graph allows. A path that comes in on a port (`in_file`, for example from a part input such as `memory_file`) is the using graph's business and is read relative to the using graph: put the paths that should follow the user (a memory file, an output folder) on inputs, and the ones that ship with the recipe in `file`. Other paths inside a part (a subprocess command, a parser file) are still read relative to the using graph. A part's optional inputs (declared with a default) are filled in even when a `LOOP` or `BATCH` is what reads them.

## The `expand:` block: a part for every node of a graph

When the same step must run for every item of a small graph, say every concept of a knowledge graph, write the step once as a part and let an `expand:` block make the workflow (it was first called `elaborate:`, which is still read):

```yaml
resources: {parts: {explain: ./parts/explain.graph.yaml}}
expand:
  part: parts.explain
  over: ./concepts.data.yaml          # {nodes: [{id, ...attributes}], edges: [{source, target}]}, or the same written inline
  with: {concept: title}         # the part's input <- the node's attribute
  shared: [audience]             # workflow inputs passed to every use
  pass: {from: text, to: context}  # optional: a prerequisite's output becomes an input of what follows
  result: text                   # the part output collected (default: its first output)
```

An edge `a -> b` means b runs after a. Nodes with no incoming edge start together; a node with several waits for all of them, and with `pass` receives their values as one object keyed by node id. The workflow's first output is one object, node id to `result`. The graph must have no cycle. The result is ordinary nodes and edges (`graf expand` prints them), so `--workers N` runs independent nodes together. See `cookbook/elaborate_demo`.

## Compile: `graf compile --lang spl|pocketflow|rust`

`graf compile flow.graph.yaml --lang spl -o flow.spl` writes the workflow as an SPL script (structure only, no LLM) that SPL.py's `spl3 run` can run. A prompt becomes a `CREATE FUNCTION`, a lifted Python tool a `CREATE TOOL_API`. What SPL has no word for (lifecycle phases, typed ports) is dropped and listed as a warning. Without `-o` the script is printed. `--lang rust` writes a Cargo project into `-o` (default `<name>_compiled`) and is an experimental stub (`pip install 'graflang[grafc]'`). `--dry-run` does every step, writes nothing and says whether the workflow compiles. Before compiling, the workflow gets the same checks as `graf validate` and is refused on an error; there is no separate `graf check`.

`graf compile flow.graph.yaml --lang pocketflow -o flow_pocketflow.py` writes a PocketFlow program (no model is used to write it). It covers a line, a branch and a loop made of retry wires: `GENERATE`, `SOLVE` with an `expression`, `EVALUATE`, `ASSERT`, and the input and output nodes. Each node becomes a `Node` class, the graph's control edges become `a - "action" >> b`, and the data edges become keys of the shared store (several writers to one input: the last one wins, as in the runtime). The file needs only `pocketflow` and `openai` (not graflang) and reaches the model through the OpenAI client: set `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `LAB_MODEL`. Run it with `python flow_pocketflow.py --param name=value`. It refuses, naming the nodes, what PocketFlow has no form for here: `FORK`, `JOIN`, `LOOP`, `BATCH`, `GUARD`, `MUTATE`, `DECISION`, `RUN_CODE`, `RUN`, `QUERY`, `EMIT`, `OBSERVE`, a `SOLVE` with a backend or a procedure, and a control port that triggers more than one node; lifecycle phases and a node's own `llm` are dropped and listed as warnings. A test runs the same graph in the runtime and as a compiled program with the same scripted replies and requires equal outputs and equal prompts (`tests/test_compile_pocketflow.py`).

## What a workflow may contain: `workflow.policy`

An organisation can write down what its workflows may contain, in Cedar, and have `graf validate` and `graf run` enforce it before anything runs. Name the policy in the workflow header and list it under `resources.policies`:

```yaml
workflow: {name: report, policy: policies.capabilities, inputs: [...], outputs: [...]}
```

For every node (LOOP and BATCH bodies too) Cedar is asked whether `Workflow::"report"` may do `Action::"run_node"` on `Node::"<id>"`, with the context `type`, `risky`, `needs` (the node's `config.needs`, a list of capability names you choose, such as `network`, `fs_write`, `shell`), `executor`, `host` (of an http `RUN`, or of an mcp `RUN`'s `url` server) and `tool` (the tool an mcp `RUN` calls). `graphlang/policies/capabilities.cedar` is a worked example: a node that needs a capability must be marked `risky` (so it sits behind a `GUARD`), nothing may need `shell`, and an http `RUN` may only call named hosts. A `GUARD` asks the same engine at run time.

## What the executors do not confine

`subprocess` and `python` (kernel) run code from the graph file with your privileges. What they limit: a subprocess gets only `PATH` and the variables the node names in `env_passthrough`, at most `memory_mb` of memory, and `timeout` seconds; every executor has a timeout. What they do **not** limit: files (a subprocess or kernel can read and write anywhere you can), the network, and, for a kernel, the environment (it inherits the runtime's, secrets included). A `subprocess` node can be confined by adding `container:` (needs Docker): `container: {image: python:3.12-slim}` runs the command with `docker run` with no network, a read-only root, all capabilities dropped, the graph's folder mounted read-only at `/work`, and memory, CPU and process caps (`memory_mb`, `cpus`, `pids`; `network: bridge` and `mount: rw|none` are the only ways to widen it). The command is looked up inside the image, `env_passthrough` variables are handed in by name, and a timeout kills the container. Kernel (`python`) nodes and a plain `subprocess` node without `container:` still run with your privileges; run untrusted graphs in a container or VM. A `MUTATE` can never add or change `container`. Under Docker Desktop only your home directory is shared with containers, so a graph elsewhere (such as `/tmp`) is refused up front rather than hanging; add the folder in Docker Desktop's File sharing settings and list it in `GRAF_DOCKER_SHARED`, or use `mount: none`. See `cookbook/container_demo`. A `MUTATE` can never add or change what runs (`CODE_KEYS`), and an http `RUN` must name its hosts.

## Cost, budgets and replay

- Every run prints a one-line summary (steps, LLM calls with tokens and cost when the adapter reports them, the slowest node) and writes `summary.json` in the run folder with the per-node firings and time. Subscription adapters such as `claude_cli` report no cost.
- `limits.max_llm_calls` and `limits.max_cost_usd` in a bindings file stop a run that reaches them. `max_cost_usd` needs an adapter that reports cost; with one that does not (`claude_cli` reports tokens only), the run stops at the second call and says so, so use `max_llm_calls` there.
- `graf run flow.graph.yaml --record calls.jsonl` saves every GENERATE call; `--replay calls.jsonl` answers them from the file with no model, so tests and CI cost nothing. A call is found by its model, prompt and temperature, and a call that was not recorded fails loudly. `procedure_ref` nodes run SPL.py's own executor and are not recorded.

## From Python: `graphlang.recipes`

A package that ships recipes and calls them as functions (app-graph, work-graph) uses `graphlang.recipes` instead of `graf run`:

```python
from graphlang.recipes import Recipe, RecipeError, run_recipe

run = run_recipe("recipes/build/build.graph.yaml", {"spec": spec}, llm="claude_cli:claude-sonnet-5-5",
                 max_llm_calls=40, llm_options={"timeout": 900}, max_tokens=16000, log_dir=Path("~/my-app/logs").expanduser())
run.outputs, run.exit, run.error_code, run.llm_calls, run.log_path

recipe = Recipe(path)                       # loads once: YAML, schema, parts, the workflow policy
recipe.run(inputs, llm=my_llm)              # each run works on its own copy; run as often as you like
recipe.with_bindings({"resources": {"prompts": {"extract": "/abs/mine.md"}}})    # another prompt, without loading again
recipe.fingerprint()                        # a hash of the recipe's files, to key a cache of replies on
```

- **Nothing is written beside the recipe** (no output folder, no `.graf/`), so it may sit in a read-only site-packages.
- **`llm`** is an `ADAPTER[:MODEL]` string (dd-llm, as `--llm`; default `mock`) or any object with `name` and `generate(prompt, model=None, **opts)`. It is metered: `max_llm_calls`, `max_cost_usd`. `llm_options` go to the dd-llm adapter; `max_tokens` is the default for every call that sets none. `record=` / `replay=` work as `--record` / `--replay`, `checkpoint=` / `resume=` as `--checkpoint` / `--resume`.
- **Errors.** A run that stops early (a limit, a failed node, a refused graph) raises `RecipeError` (a `RuntimeError`) with the run's `summary`. Exception types in `passthrough=(...)` are raised as they are (a package's own "quota reached"). A run that ends at an error exit (`output: ..., exit: refused`) is not an exception: `run.exit` is `"refused"` and `run.error_code` its code in `workflow.errors`. `GraphLangRuntime.summary()` reports the same as `exit` and `error_code`.
- **Logging** is set up only when `log_dir` is given.

## Checkpoint and resume

`graf run flow.graph.yaml --checkpoint run.ckpt.json` saves the run's state to that file before every step. If the run fails (a model was down, a budget was hit), `graf run flow.graph.yaml --resume run.ckpt.json` continues from the step that failed instead of starting over, with the values, JOIN progress and any `MUTATE` changes as they were. The checkpoint belongs to one graph: a changed graph is refused. A `LOOP` or `BATCH` counts as one step, so a failure inside one re-runs that node; kernel variables are not saved, so a graph whose later `python` nodes rely on variables set by earlier ones cannot be resumed after those ran. A value that is not JSON turns checkpointing off for that run with a warning in the log.

## Bindings: `--bind`

A graph says what to do; a bindings file says which model, which files and how much, so the same graph runs in different places.

```yaml
# prod.bind.yaml
llm: claude_cli:claude-sonnet-5-5       # adapter[:model], like --llm
llms: {fast: claude_cli:claude-haiku-5-5}   # what `llm: $fast` in a node means
params: {topic: tides}                  # default parameters; --param wins
resources:                              # replaces named prompts / procedures / policies; paths relative to this file
  prompts: {draft: ./prod/draft.md}
limits: {max_steps: 200, wall_time_s: 300}
```

`graf run flow.graph.yaml --bind prod.bind.yaml`. A flag on the command line beats the bindings file for the run's LLM, but a node's own `llm:` still beats both. An `llm: $name` with no binding uses the run's LLM (with a warning). `limits.max_cost` is not supported: adapters do not report cost.

## Several things at once: JOIN, BATCH and `--workers`

- **JOIN as fan-in.** A `JOIN` with `in_*` ports and one `out_*` port waits for all its branches, then puts their values in one object keyed by the port names (`in_x` becomes `x`). A node downstream reads a field with `@in_args.x`. Expressions also read `@list[0]` and `@obj['key']`.
- **`BATCH`** runs a `subgraph` once per item of a list and collects one value per item, in order. `over` names the `in_*` port holding the list, `item_var` (default `item`) and `index` are visible to the body, `outputs: {texts: {collect: "w.out_text"}}` names what to collect, `concurrency` sets how many items run at once, `max_items` caps the list (default 1000).
- **`graf run --kernel-name NAME`** sets the Jupyter kernel that plain `backend: jupyter` (and the older `kernel`) SOLVE nodes run in (default `python3`; `sagemath` after `pip install 'spl-llm[sage]'` and `python -m sage.repl.ipython_kernel.install --user`). A node's own kernel wins (`backend: jupyter:<kernel>`, or the older `kernel_name` key; naming both differently is an error); each kernel name is one kernel for the run.
- **`graf run --workers N`** (or `limits.concurrency` in a bindings file) runs the nodes that are released together, such as the branches of a `FORK`, at the same time. The result does not depend on which call finishes first. The default is 1, one node at a time.

## RUN: work done by an executor

`RUN` is deterministic work with one contract whatever does it: each `in_<name>` port is a named JSON value going in, the one `out_*` port (besides `out_error`) gets a value of `out_type`, and a failure, timeout or bad answer fails the node (or goes to the `error` port with `on_error: route`).

| `executor` | does | keys |
|---|---|---|
| `subprocess` | runs a program that reads JSON on stdin | the same as `SOLVE` with `backend: subprocess` |
| `python` | runs code in a Python kernel | the same as `SOLVE` with `backend: jupyter` |
| `http` | posts `{"inputs": {...}}` as JSON to `url`, reads JSON back | `url`, `allow_hosts` (required), `method`, `headers`, `timeout`, `out_type`, `on_error` |
| `mcp` | calls one tool on an MCP server, the inputs as its arguments (needs `pip install "graflang[mcp]"`) | `mcp: {server, tool}` (required), `allow_hosts` (required for a `url` server), `timeout`, `out_type`, `on_error` |

An http answer is `{"result": value}` or the value itself, or `{"error": {"code": "...", "message": "...", "retryable": true}}`. A 5xx, a 429 or `retryable: true` counts as a transient failure, so `phases: {exec: {retry: {max: 3, on: [transient]}}}` tries again; any other error is permanent. The host must be in `allow_hosts`, and redirects are not followed.

An mcp `RUN` names its server inline, as one entry of the `mcpServers` JSON that Claude Code and Claude Desktop use, and the one tool it calls:

```yaml
- id: read_notes
  type: RUN
  ports: [trigger, complete, in_path, out_text]
  config:
    executor: mcp
    mcp:
      server: {command: npx, args: [-y, "@modelcontextprotocol/server-filesystem", /data]}   # or {url: https://..., headers: {...}}
      tool: read_text_file
    out_type: TEXT
```

Each `in_<name>` port is the tool's argument `name`. The tool's structured output is the value (`{"result": v}` is unwrapped), else its text, parsed as JSON unless `out_type` is `TEXT`. A tool that reports an error fails the node; a timeout or a dropped connection is transient (retried by `on: [transient]`); a server that will not start or a tool it does not have is permanent. `${VAR}` in the server spec is filled from the environment, so a token stays out of the graph file. Nodes with the same `server` share one server process for the run, and it is stopped when the run ends. A server reached by `url` must have its host in `allow_hosts`, and the MCP SDK follows a redirect only on the same origin. A stdio server is a program you run with your privileges, like a `subprocess` node. `mcp` is a code key: a `MUTATE` can never change which server or tool a node calls.

## QUERY, EMIT and OBSERVE: the world outside the graph

Three nodes reach out of the workflow. `QUERY` reads something in, `EMIT` sends something out, `OBSERVE` records what passes by.

| Node | Config | Does |
|---|---|---|
| `QUERY` | `file` (or an `in_file` port), `format`: `text` (default), `json`, `yaml`, `lines`; `tail` (keep only the last N lines: a sliding window); `max_bytes`; `default` (used when the file is missing); `allow_dirs` | reads a file in the graph's folder and puts it on its `out_*` port |
| `EMIT` | `channel`: `file`, `stdout`, `webhook`, `email` | sends the `in_content` port (and `in_subject`, or `subject`) out; the `out_*` port gets a receipt |
| `OBSERVE` | `label` | logs every `in_*` value, adds it to `observations.jsonl` in the run's output folder, and hands it on to the `out_*` port of the same name. It never fails or stops a run |

`EMIT` channels: `file` (`file`, `mode: write|append`), `stdout`, `webhook` (`url`, `allow_hosts`, `timeout`; posts `{"subject", "content"}` as JSON, no redirects) and `email` (`recipients`, `sender`, `smtp_host`, `smtp_port`, `subject`; the SMTP user and password come from `GRAF_SMTP_USER` and `GRAF_SMTP_PASSWORD`, never from the graph).

```yaml
- {id: read_notes, type: QUERY, config: {file: notes.md}, ports: [trigger, complete, out_text]}
- {id: tell_me, type: EMIT,
   config: {channel: email, recipients: [me@example.com], sender: graf@example.com, smtp_host: smtp.example.com, subject: "Run finished"},
   ports: [trigger, complete, in_content, out_receipt]}
```

Rules that keep them safe:

- **They are risky.** `graf validate` accepts a `QUERY` or an `EMIT` only behind a `GUARD`'s `allow` port, like any node marked `risky`.
- **Paths stay inside the graph's folder** (links are followed before the check). A `..` or an absolute path elsewhere is refused unless its folder is listed in `allow_dirs`.
- **A model cannot change them.** `file`, `channel`, `recipients`, `sender`, `smtp_host`, `smtp_port` and `allow_dirs` (and `url`, `allow_hosts`) are code keys: a `MUTATE` delta can never add or change them, and `graf create` needs `--allow-code` to write them.
- **A dry run changes nothing.** With the `mock` adapter (the editor's dry run) an `EMIT` only reports what it would have done. The runtime's `effects=True` makes it real.
- **A retried `EMIT` or `RUN` may repeat its effect.** `graf validate` warns when one has `phases.exec.retry`; make the effect safe to repeat.

## DECISION: a person as a node

A `DECISION` node stops the run until a person answers. It is a step like any other: ports in and out, `phases`, a span in the trace. Its decider is a person (the name is neutral on purpose).

```yaml
- approve:
    node: DECISION
    question: "Release this announcement to the team?"      # or an in_question port
    answers: [yes, no]            # allowed answers; omit for free text
    default: "no"                 # used when nobody answers (one of answers)
    timeout_s: 600                # how long to wait at the terminal
    safe_default: true            # says the default is the safe answer (silences the validate warning)
    max_asks: 3                   # asks again after an answer that is not allowed
    ports: [answered, timeout]
    in: {context: draft.text}     # shown under the question
    out: [answer, note, by]
```

The answer comes from `--answer approve=yes|a note` (repeatable; `--by NAME` records who), else from the terminal (`yes | a note`), else from `default`; with none of them the run stops and says so. The token leaves by `answered` (with `out_answer`, `out_note`, `out_by`), or by `timeout` when the wait ran out and the node has that port. The answer is data and is never run. A timeout does not approve unless `default` says so, and `graf validate` warns when a defaulted `DECISION` can reach a risky node. A person's yes does not replace a `GUARD`: feed the answer to one (`context_mapping: {human_approval: "@in_answer == 'yes'"}`). A `MUTATE` delta can neither remove nor change a `DECISION`. Only the interactive mode exists; a parked run is designed in `docs/DEV/DESIGN/graflang-hitl.md`. See `cookbook/release_approval`.

## How a node is built: the three steps

A node does three things in this order, and `config.phases` names them: `pre` (check and default the inputs), `exec` (the computation: a model call, a solver, a program) and `post` (check the result, route on it). The same idea runs through PocketFlow (`prep`, `exec`, `post`). The reason to keep them apart: **`exec` should only compute.** It reads its inputs and returns a value; the runtime does the reading and writing of the data around it. That makes `exec` safe to retry (a timeout or a bad answer simply runs it again) and easy to test. If a step has an effect on the world (it writes a file, sends a message, calls an API that changes something), a retry repeats the effect, so make it idempotent, or do not retry it. `graf validate` warns when a retried node is an `EMIT` or a `RUN`.

## Nodes and ports

Each node has `id`, `type`, `ports`, and optional `config`. Port names carry their kind:

- control: `trigger` (input); outputs such as `complete`, `pass`, `fail`, `allow`, `deny`, `applied`, `rejected`, `exit`
- data: `in_<name>` and `out_<name>`

| Node | Role |
|---|---|
| `INPUT` | entry point: an `entry` control port and an `out_<input>` per workflow input |
| `OUTPUT` | exit point: its `in_*` ports become the workflow outputs |
| `GENERATE` | LLM call: `prompt_ref`, `prompt_inline`, or `procedure_ref`. The result goes on the first `out_*` port |
| `EVALUATE` / `ASSERT` | evaluate `config.condition`; route to `pass` or `fail` |
| `SOLVE` | deterministic: `config.expression`, a `procedure_ref`, or a `backend` (`jupyter:<kernel>` or `subprocess`; see "SOLVE backends") |
| `FORK` | emits on all its control output ports |
| `JOIN` | barrier: fires when every incoming trigger has arrived |
| `LOOP` | repeats a `subgraph` (see below) |
| `GUARD` | asks Cedar whether an action is allowed; routes to `allow` or `deny` |
| `MUTATE` | applies an LLM-proposed graph delta if every check passes; routes to `applied` or `rejected` |

The schema also lists `QUERY`, `RECOVER`, `CONTEXT`, `OBSERVE`, `EMIT`; check the runtime before relying on one.

## SOLVE backends

**Writing a long `expression`.** A `SOLVE` with an `expression` (and a `CONTEXT` `set`) uses the language of the Conditions section below: Python syntax, `@variables`, a fixed set of functions, never `eval`. A long one is easier to write as a YAML block scalar than inside quotes, where every `'` has to be doubled:

```yaml
expression: >-                   # folded: the lines join into one; -  drops the final newline
  @in_all_drafts + '## ' + @in_section_title + '\n'
  + @in_section_draft + '\n'

expression: |                    # or an f-string, with no + and no quote doubling
  f"{@in_all_drafts}## {@in_section_title}\n{@in_section_draft}\n"
```

`graf prettier FILE -o NEW.graph.yaml` does this rewrite for a whole file: every `code`, `prompt_inline`, `expression`, `condition` and `result` that has line breaks, needs quote doubling or is long becomes a block (`|` for line breaks, `>-` folded at spaces for a long one-liner), and a quoted string literal such as `'''false'''` becomes `"'false'"`. Each value is read back and compared with the original, an attribute that cannot be a block (a control character, a comment next to it) is kept and listed, comments and key order stay, a second run changes nothing, and text inside a flow-style `{...}` is left alone. Without `-o` the result is printed; `-o FILE` may name the input itself.

In a block scalar YAML processes no escapes, so `\n` reaches the evaluator as backslash-n and the string literal turns it into a newline. In a double-quoted YAML string the same `"\n"` becomes a real newline first and breaks the expression, so use a block scalar or single quotes. An `expression` may run over several lines, and the surrounding blanks are ignored.

A `SOLVE` can run real code. The `backend` says what runs it: `backend: subprocess` runs any program as a black box (an OS command: SymPy, Z3, Lean, a Rust binary, in any language), and `backend: jupyter:<kernel>` runs the node's code in a persistent Jupyter kernel (`pip install 'graflang[kernel]'`). `jupyter:ipython` is the standard Python kernel; `jupyter:sagemath` or the name of any installed kernel (`jupyter kernelspec list`) picks another; plain `jupyter` uses the run's kernel (`graf run --kernel-name`, default `python3`). The older spelling `backend: kernel` means plain `jupyter` and still works.

**The code of a jupyter node is Python.** `code` and `result` are written in Python whatever the kernel: the cell graflang sends is Python source, so the kernel must run Python (the standard one, a virtualenv's own, or a Python-based one such as `sagemath`). `graf validate` checks the code with Python's parser, and refuses a kernel that declares another language (`deno`, `julia`, ...) before anything runs; so does starting one. Other languages are not supported yet: each would need its own cell writer. For a program in another language, use `backend: subprocess`.

Both backends follow one contract: each `in_<name>`
port is a named JSON value, the node's one `out_*` port (besides `out_error`) gets a value of `out_type` (`BOOL`, `INTEGER`,
`REAL`, `TEXT` or `JSON`, default `JSON`), and an exception, a timeout or a bad output fails the node.
Both run in the graph's folder, so a relative path in the code or in an input (`data/resume.txt`) is read next to the graph, wherever
the graph was copied and wherever `graf run` or the editor was started. `cookbook/solver_check/` uses both.

```yaml
- id: "sum_kernel"
  type: "SOLVE"
  config:
    backend: "jupyter:ipython"   # Python, in the standard IPython kernel (jupyter:sagemath, jupyter:<any Python kernel>)
    code: |                      # trusted: it is in the graph file, reviewed like code
      total = sum(values)        # in_values arrives as the variable `values`
    result: "total"              # an expression; its JSON value goes to out_total
    out_type: "INTEGER"
    timeout: 30                  # seconds
    scope: "run"                 # "run": one kernel for the whole run (default); "node": a fresh kernel for every firing
  ports: ["trigger", "complete", "in_values", "out_total"]

- id: "solve_sat"
  type: "SOLVE"
  config:
    backend: "subprocess"
    command: ["python3", "-I", "solvers/sat_check.py"]    # relative paths start in the graph's folder
    parse: {tool: "solvers/parsers.py:sat"}               # how to read stdout, see below
    out_type: "BOOL"
    timeout: 60
    memory_mb: 2048
    on_error: "route"            # a failure goes to the `error` port, with the message on out_error, instead of ending the run
    env_passthrough: ["HOME", "NODE_PATH"]   # host variables the program may see (see below); default: none
  ports: ["trigger", "complete", "error", "in_formula", "out_result", "out_error"]
```

- **Inputs are data, never code.** Values are passed as JSON (stdin for a subprocess, a string literal bound to variables for the kernel), so a value that looks like Python is still just a value.
- **`parse` (subprocess)** reads the solver's stdout; nothing is guessed. Built in: `last_json` (default; the last JSON object or fenced block), `first_line` (optionally `{first_line: [sat, unsat]}`), `{regex: "result: (?P<value>\\d+)"}` (text only), or `{tool: "file.py:function"}`, a function you write next to the graph that returns the value. A value of the wrong type, or no match, fails the node with the raw stdout and stderr in the log.
- **`python3` / `python`** as a command's first word runs the Python that runs the graph (`sys.executable`), not the first `python3` on `PATH`, so a program can import what the run's environment has installed. Inside a `container:` the image's own Python runs.
- **Environment (subprocess).** The program sees only `PATH` and the variables named in `env_passthrough`; the rest of your environment (API keys, `HOME`, proxies) does not reach it. The value is taken from the environment the run started in, so the graph file holds names, never secrets, and the run log records names, never values. A named variable that is not set fails the node (it is a declaration of need); `graf validate` only warns, because the machine that validates may not be the one that runs. It cannot be used with `backend: kernel`, which inherits the runtime's whole environment.
- **The kernel** starts on the first kernel node and is shut down when the run ends, Ctrl-C included. A timeout restarts it (its variables are gone). `seed` seeds `random` (and numpy, if installed) when the kernel starts. It talks over a Unix socket, not TCP.
- **Not a sandbox.** Code runs with your privileges. It may come only from the graph file: a MUTATE delta that adds or changes `backend`, `code`, `result`, `command`, `parse` or `env_passthrough` (a variable such as `NODE_OPTIONS` changes what runs), at any depth, is refused before any policy is consulted.
- **`graf validate`** reports as errors what graflang cannot run (a syntax error, a missing `result`, an unknown backend, parser or type, two result ports, `on_error: route` without an `error` port, a SOLVE that computes nothing) and as warnings what the machine running the graph may supply (a command or `requirements` item not found, a parser file that is missing or does not define the function, an input the code never uses). It never runs your code or your parser.
- **Logging:** each firing logs `solve.jupyter.exec` or `solve.subprocess.exec` with the node, a hash of the code or of the input and output, the duration and the outcome.

## Edges and data

```yaml
- {source: "draft.complete",  target: "critique.trigger",  type: "triggers"}   # control
- {source: "draft.out_essay", target: "critique.in_essay", type: "binds"}      # data
```

- `triggers` passes a control token. A node fires when a token reaches `trigger` and may fire again if another arrives, so a retry is a wire back to an earlier node. Execution is token-passing dataflow, not interaction-net rewriting.
- `binds` copies an `out_*` value to an `in_*` port. If several `binds` edges feed one port, the most recently written source wins.
- Edges to nodes or ports that do not exist are rejected.
- In a prompt file, `{{in_topic}}` is replaced by the value on the node's `in_topic` port. Text goes in as it is; a list of texts (a loop's `collect`) goes in one after another with a blank line between; any other list or mapping goes in as JSON. All placeholders are filled in one pass, so a value that itself contains `{{in_x}}` (a document about prompts, code with a template) goes in unchanged and is not expanded again; a placeholder with no such port stays as it is.
- A GENERATE may set its output budget with `max_tokens: 16000` (passed to the adapter as `max_tokens`); without it the adapter's default applies, or a run-wide default given by the caller (`graphlang.recipes`, `max_tokens=`).

## Conditions

`EVALUATE`, `ASSERT` and `LOOP` conditions are expressions over `@variables`:

```
NOT @test_passed AND @cycle < @in_max_cycles
contains(@in_analysis, '[READY]')
```

Literals, `AND`/`OR`/`NOT`, comparisons, arithmetic, and these functions: `contains`, `startswith`, `endswith`, `latest`, `len`, `lower`, `upper`, `strip`, `abs`, `min`, `max`, `int`, `float`, `str`, `bool`, `is_empty`, and `json_get(value, "a.b.0", default)`, which reads a typed field out of JSON text (for example a procedure's verdict; a JSON `true` stays a boolean). Text can be built with an f-string, `f'{@step}. {@line}\n'`: each `{...}` holds an expression that follows these same rules (`!r`, `!s` and a plain format spec such as `{@x:.2f}` work; a field inside a format spec, `=`, and an f-string inside an f-string do not). There is no `eval`, attribute access, subscripts, lambdas or `**`; expression length and repetition are capped. `EVALUATE`/`ASSERT` see their own `in_*` ports, so bind what they need. LLM-judged (semantic) conditions are not implemented.

## LOOP

```yaml
- id: "loop"
  type: "LOOP"
  ports: ["trigger", "exit", "in_max_cycles", "out_final_code", "out_test_passed"]
  config:
    condition: "NOT @test_passed AND @cycle < @in_max_cycles"   # checked BEFORE each iteration
    max_iterations: "@in_max_cycles"     # number or expression; default 100
    index_var: cycle                     # 0-based counter name; default `cycle`
    outputs:                             # become the LOOP's out_* ports
      final_code:  {from: "imp.out_code"}       # the value the latest iteration wrote (a list of ports: whichever wrote last)
      chapters:    {collect: "write.out_text"}  # list, one entry per iteration
      test_passed: {fired: "eval.pass"}         # did a token leave that port last iteration?
    subgraph: {nodes: [...], edges: [...]}
```

- One iteration runs the body from its start nodes (nodes nothing triggers) until no tokens remain. The body is a DAG; repetition is the loop's job, so no back-edge inside it.
- The condition sees the loop's `in_*` values, the previous iteration's outputs by name, and the counter.
- A body `in_X` port with no `binds` edge reads the loop-state variable `X` once an iteration has set it, else the loop's `in_X`. A `from` output starts as the loop's `in_X` of the same name, and an iteration that writes it on no branch leaves it as it was. In a condition, `latest(@in_X, @X)` is that same choice: the value before the loop until an iteration sets it.
- When the loop ends it routes to `exit`. Body nodes share the run's step budget.

## Resources and composition

1. **Inline**: `prompt_inline`, short `condition`/`expression` strings.
2. **Reference**: `prompt_ref: "prompts.draft"` (a `.md` file), `procedure_ref: "procedures.generate_code"` (an SPL.py `.spl` file), `policy_ref: "policies.mutation_safety"` (a `.cedar` file), each declared under `resources`.
3. **Sub-graph**: a composite node; currently `LOOP`.

A `procedure_ref` on `GENERATE` or `SOLVE` runs the SPL.py workflow in that file with SPL's own executor; sibling `.spl` files load into a registry so `IMPORT`/`CALL` work. Parameters come from the node's `in_*` ports (`in_spec` becomes `spec`) or from `config.params` `{spl_parameter: in_port}`; `*model*` parameters receive `--model`.

## Safety: GUARD and MUTATE

Safety is Cedar policy. Policies live in `graphlang/policies/` (`graph_safety.cedar`, `mutation_safety.cedar`) and are referenced via `resources.policies`.

### GUARD

```yaml
- id: "guard"
  type: "GUARD"
  ports: ["trigger", "allow", "deny", "in_test_passed"]
  config:
    policy_ref: "policies.mutation_safety"       # required
    action: 'Action::"allow_retry"'              # defaults: Service::"llm-agent", Action::"mutate_graph", Graph::"execution_topology"
    context_mapping: {test_passed: "@in_test_passed"}
```

`context_mapping` builds the Cedar context from the node's `in_*` values. Cedar must say Allow *and* raise no evaluation error, otherwise the token goes to `deny` (fail closed). Supply every attribute your policies read.

### MUTATE

`in_delta` takes one JSON object (a dict, or text with or without a code fence):

```json
{"action": "add_edge", "payload": {"source": "mut.applied", "target": "rec.trigger", "type": "triggers"}}
```

Actions: `add_node`, `remove_node`, `add_edge`, `remove_edge`, `update_config` (schema: `graphlang/schema/graph_delta.schema.json`). A delta is applied only if it parses, matches the schema, keeps the graph well formed (known nodes and ports, no duplicates, `INPUT`/`OUTPUT` not removable, `id`/`type`/`ports` not editable), Cedar allows it under `config.policy_ref`, and the count is under `config.max_mutations` (default 3). No `policy_ref` means no mutation. The reason goes on `out_reason`. A `MUTATE` inside a `LOOP` body changes only that iteration's copy of the body, unless the LOOP sets `persist_mutations: true`: then the changed body is the start of the next iteration (the `max_mutations` count is shared across iterations). A `MUTATE` cannot add another `MUTATE` node.

## The cookbook

The repository holds 120+ recipe graphs in three folders, all listed in one file, `cookbook/cookbook_catalog.yaml`, the single source of truth for what each recipe needs, which parameters it takes and how far it has been tried:

| Suite | Folder | Recipes | What it is |
|---|---|---|---|
| `cookbook` | `cookbook/` | about 30 | written for GraphLang: language features one at a time, agents, guards, parts, human approval |
| `pocketflow` | `cookbook_pocketflow/` | 42 | SPL.py's PocketFlow patterns (chat, RAG, agents, supervisor, debate, batch, MCP, text-to-SQL, tools) lifted with `spl3 util spl2graph` |
| `solvers` | `cookbook_solvers/` | 55 | SPL.py's solver recipes (SymPy, Sage, Lean, Z3, MILP, constraint and game solvers, verifiers) lifted the same way |

A catalog entry has an `id` (`suite.folder`), the `graph` path, a `category`, `needs` (`llm`, `kernel`, `sagemath`, `spl`, `stdin`), optional `params`, `bind` and `args`, and a `status`:

- **validated**: the owner ran it and checked the output.
- **ran**: it completed under the batch runner; nobody has read the output. A run that completes does not show the answer is right.
- **lifted**: lifted from SPL.py and passes `graf validate`, not run successfully yet.
- **new**: passes `graf validate`, not run yet. **broken**: known not to run (the `note` says why).

`cookbook/run_all.py` reads the catalog:

```bash
python cookbook/run_all.py --list --suite pocketflow                  # what is there, with filters
python cookbook/run_all.py --check --suite solvers                    # does this machine have what they need?
python cookbook/run_all.py --validate                                 # graf validate every selected graph: offline, free
python cookbook/run_all.py --run --ids 'pocketflow.rag' --llm claude_cli:claude-sonnet-5-5   # graf run: calls a model
python cookbook/run_all.py --write-readme                             # regenerate the tables in cookbook/README.md
```

To review a suite in the app, copy its folder into the work area (`cp -r cookbook_pocketflow/* ~/.graflang/pocketflow/`, likewise `cookbook_solvers` to `solvers/`), leaving out `output/`; Browse and Edit then list it under that root. A graph can use one as a part with `pocketflow:<recipe>`.

Filters are `--suite`, `--category`, `--status`, `--needs` and `--ids` (shell-style globs on the id); `--all` adds the entries marked `active: false` (those that wait for keyboard input or are known broken). A run writes one log per recipe and a `results.yaml` to `cookbook/logs/<timestamp>/`. Use `--workers 1` for recipes that start Python kernels: several kernels starting at once can pass the 60 s start limit.

## Bundled workflows (a few of the core recipes)

| Graph | What it does |
|---|---|
| `cookbook/self_refine/` | draft, critique, refine an essay |
| `cookbook/your_book/` | writes a book on any subject for a chosen audience and style, chapter by chapter in a `LOOP` that reviews and revises each chapter |
| `cookbook/code_pipeline/` | the flagship: analyse a spec, generate/review/test code in a `LOOP`, Cedar-guarded retries, optional closure check; SPL procedures `00`-`07` sit next to the graph |
| `cookbook/solver_check/` | both SOLVE backends, no LLM: a Python kernel and a subprocess compute the same sum, an `ASSERT` compares them with the expected value, and a failing solver routes to an error report |
| `cookbook/ts_verify/` | a polyglot loop: an LLM writes a TypeScript function, the TypeScript compiler and Node (run as subprocess tools) judge it, their errors drive the retry, and a Python tool builds the report. Needs Node 22.18+ (`npm install` there adds type checking) |

## Reserved words

Names with a meaning in a workflow file. Choosing one of these as a node id, step id, input name or port name will not do what you want. File and folder names are not on the list: the parser never reads them, so a folder called `subgraph/` or `sub_graph/` is fine. (The cookbook's part folders are `sub_graph/` only because `parts/` is in this repo's `.gitignore`.)

| Where | Reserved |
|---|---|
| Node types (`type:`) | `INPUT` `OUTPUT` `GENERATE` `SOLVE` `EVALUATE` `ASSERT` `FORK` `JOIN` `LOOP` `BATCH` `SUBGRAPH` `RUN` `GUARD` `MUTATE` `RECOVER` `CONTEXT` `QUERY` `OBSERVE` `EMIT` (upper case) |
| Edge types | `triggers` (control) and `binds` (data) |
| Control ports | `entry` `trigger` `complete` `pass` `fail` `allow` `deny` `applied` `rejected` `exit` `halt` `retry` `error`; a FORK's `branch_<n>` |
| Data ports | the prefixes `in_` and `out_` (`in_topic`, `out_essay`); a condition reads an input as `@in_topic` |
| Top-level keys | `version` `workflow` `resources` `nodes` `edges` `steps` `expand` |
| `workflow:` keys | `name` `inputs` `outputs` `policy` |
| `resources:` kinds | `prompts` `procedures` `policies` `parts` |
| Node `config` keys | `prompt_ref` `prompt_inline` `procedure_ref` `llm` `temperature` `max_tokens` `condition` `expression` `backend` `code` `command` `parse` `subgraph` `max_iterations` `persist_mutations` `part` `policy_ref` `principal` `phases` `container` `timeout` (the full list is in the sections on each node) |
| Compact step kinds | `generate` `solve` `assert` `evaluate` `guard` `fork` `join` `output` `node` `use` `loop` |
| Compact step keys | `in` `out` `on` `ports` `config`, and for a `loop` step `steps` `while` `index`; every other key goes into the node's `config` |
| Compact references | `$in.<input>` (a workflow input), `$loop.<name>` (inside a loop body), `<step>` and `<step>.<out name>` |
| Ids | letters, digits and `_` only; `graf validate` refuses an id with `.`, `/` or a space, and `__` (anything but a part's own expansion). `wf_entry` is the INPUT node the compact form adds, so no step may use it |
| Part expansion | `__` joins a use's id to the part's node id (`first__rewrite`), so `__` in your own ids is an error; `_`-prefixed keys such as `_source_dir`, `_part_of` and `_route` belong to the loader and runtime |
| Condition functions | `json_get` `contains` `startswith` `endswith` `len` `lower` `upper` `strip` `abs` `min` `max` `int` `float` `str` `bool` `has_pii` `latest` `is_empty`; a condition may call nothing else |
| Condition words | `and` `or` `not` `in` `True` `False` `None`, also in upper case (`AND` `OR` `NOT` `IN` `TRUE` `FALSE` `NULL`) |
| `llm:` spec | `ADAPTER[:MODEL]`; `mock` is the adapter that answers every node without a model |

`SUBGRAPH` is the node a part's `use` becomes; `subgraph` (lower case) is the body of a `LOOP`. They are different things, and neither conflicts with a file or folder name.

## Known limits

- A `SOLVE` with no `expression`, `procedure_ref` or `backend` computes nothing: `graf validate` and the runtime both report it.
- `has_pii(value)` finds only what has a recognisable shape (emails, phone numbers, US social security numbers, Luhn-valid card numbers, IBANs), not names or addresses; a clean result does not mean there is no personal data. Use it in a `GUARD`'s `context_mapping` (`contains_pii: "has_pii(@in_text)"`); a `MUTATE` sets `contains_pii` from the proposed delta.
- `graf compile` does not produce a working Rust project yet.

The full list is the gap table in the maintainer's design notes (see [`../DEV/readme.md`](../DEV/readme.md)).
