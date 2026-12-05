# LogiForge

LogiForge generates paired warehouse maps and checks whether a vision model can find the fastest legal route before a pallet's deadline.

## Judge quick start

Open [the warehouse explorer](frontend/index.html) from a local checkout. It works offline by opening the HTML file directly. Choose an experiment and a twin to see the public PNG, verified route, timing breakdown and saved responses. Results includes the always-YES, always-NO and majority baselines. Resources opens the [implemented project concept](submission/project-concept.pdf), note, slides and walkthrough. A link such as `frontend/index.html?set=visual-study-v3&pair=p003&map=b#explorer` opens one map directly.

### Setup

Python 3.13 with the pinned packages is enough for generation, validation, tests and offline replay. No API key is needed for any of these.

```sh
python -m pip install -r requirements.txt
python check_all.py                                  # every check below, about 45 s, writes outputs/validation/
python -m unittest                                   # every test, no network
python visual_study_v3.py freeze                     # rebuild and validate the 200 maps
python visual_study_v3.py replay --provider groq     # rescore the saved Groq replies
python frontend/export_data.py                       # refresh the explorer snapshot
```

In Docker, the default command runs the same full check with networking disabled:

```sh
docker build -t logiforge-judge .
docker run --rm --network none logiforge-judge
```

### How this answers the challenge

| The challenge asks for | Where LogiForge does it |
| --- | --- |
| Synthetic images | `generate.py` seeds weighted floor plans; `visual_study_v3.py` draws 200 PNGs in 100 matched twins, plus scan-style copies |
| Visual questions | Seven conditions per map: direct verdict, route and calculation, aisle transcription, graph as text, guess without the image, hidden limit, scan-style copy |
| Verified answers | NetworkX Dijkstra (`routing.py`) checked by exhaustive route enumeration (`verify.py`); closure mark, printed digits, decoded graph and twin difference checked from pixels (`validate.py`) |
| Model evaluation | `providers.py` sends the same frozen requests to Groq, OpenAI, Anthropic or Gemini; replies are saved with a request digest and rescored offline |
| Strengths and weaknesses | Per-condition scores with Wilson intervals, per-tier counts, error labels (closed aisle used, longer route, arithmetic mismatch) and constant-guess baselines |

### Validation evidence

`check_all.py` runs nine steps and writes the full [check log](outputs/validation/check-log.txt) and [timings](outputs/validation/metrics.json): the 46 tests, a rebuild of the 200-map study in a scratch folder (about 8 s, compared with the committed manifest), the mutation check, offline replays of the pilot, the routing comparison, study v2 and every saved v3 run, and a [list of failure cases](outputs/visual-study-v3/runs/groq--qwen--qwen3.8-27b/failure-cases.md) for each run.

The [mutation check](mutation_check.py) breaks one thing at a time on every v3 map and expects the independent checks to notice. A mutant that cannot change the answer on a map (for example ignoring a closure that is not on the shortest route) is counted as equivalent, not as caught. [Current result](outputs/validation/mutation-report.json):

| Mutant | Caught |
| --- | ---: |
| Closure X erased / moved to the twin's aisle | 200/200, 200/200 |
| One printed aisle time, the printed limit or the unloading time changed | 200/200 each |
| Stray ink in a twin outside the closure windows | 100/100 pairs |
| Solver ignores the closure | 79/79 (121 equivalent) |
| Deadline uses `<` instead of `<=` | 12/12 (188 equivalent) |
| Total off by one minute / handling time left out | 200/200 each |
| Scorer given a flipped verdict, a total off by one or other verdict words | 200/200 each |

The scorer accepts the verified answer on 200/200 maps.

**Manual fixes.** No scored reply, reference answer or image was edited by hand. Fixes went into code and every output was regenerated: version 3 replaced the three design faults of version 2 described below; a seed whose removed aisles disconnect the map now raises a clear error and the generator tries the next seed; bin labels were enlarged so they compete with aisle numbers; replays hash decoded pixels instead of PNG bytes so they agree across platforms.

**Reused components and model choices.** NetworkX (shortest paths), Pillow (drawing and pixel checks) and the Python standard library; provider HTTP APIs for Groq, OpenAI and Gemini, and the official Anthropic SDK for Claude. The default Groq model, `qwen/qwen3.8-27b`, is the image-input model the team's Groq account offered; it runs at temperature 0 in JSON mode. Claude Opus 5.5 is the default for the Anthropic adapter.

### Visual study v3

[Version 3](outputs/visual-study-v3/manifest.json) replaces version 2 as the main study. Version 2 stays frozen below as history, because three faults in its design limit what its scores can show:

- **Deadlines sat on a total.** In version 2, 88 of the 100 on-time maps arrive exactly at the limit, so answering YES with the printed limit as the total scores 88/200 exact. In version 3 limits are drawn around the two totals; the same shortcut scores 12/200.
- **Route prompts left the verdict open.** Version 2 marked "on time" wrong without asking for YES or NO. Every version 3 prompt that asks for a verdict says `verdict (YES or NO)`, and route answers also report a separate route-and-time score.
- **Few layouts.** Version 2 tripled eight-junction costs, so every cost was a multiple of 3, and its 100 pairs used three graphs. Version 3 draws costs directly (1–9, 2–14 and 4–29 minutes by tier), removes up to two aisles per seed (26 layouts) and prints bin numbers in the racks of 6- and 8-junction maps as digits that are not travel times.

The study holds 200 maps in 100 seeded pairs with 100 YES and 100 NO answers. Every map gets the direct question. The first 15 pairs (30 maps) also get six diagnostic conditions: route plus calculation, aisle transcription, the graph as text, a forced guess without the image, the image with its limit hidden, and a recoloured, rotated scan-style copy with the direct question. That is 380 requests per model. Each map passes the route enumeration, closure-mark, printed-digit and twin checks before it is saved.

```sh
python visual_study_v3.py freeze                     # regenerate and verify the frozen inputs
python visual_study_v3.py run --provider groq        # collect missing replies, resumable
python visual_study_v3.py run --provider anthropic   # Claude Opus 5.5 by default
python visual_study_v3.py run --provider openai --model <model-id>
python visual_study_v3.py run --provider gemini --model <model-id>
python visual_study_v3.py replay --provider groq     # rescore saved replies offline
```

Each provider reads its key from the environment or the ignored `.env` file: `GROQ_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` or `GEMINI_API_KEY`. Use `--key-name` to choose another variable with the same prefix. Claude runs need the Anthropic SDK (`python -m pip install -r requirements-models.txt`). Replies are saved under `outputs/visual-study-v3/runs/<provider>--<model>/` with the raw response, the extracted text and a digest of the exact request, so `replay` rescoring needs no key. A throttled run stops new requests, saves its partial report and continues from the first missing job when rerun. Claude requests do not use a refusal fallback, so every score belongs to the model named in the run.

#### First Groq results (77 of 380 replies)

The [Groq run](outputs/visual-study-v3/runs/groq--qwen--qwen3.8-27b/report.json) of `qwen/qwen3.8-27b` stopped at 77 of 380 replies when the account reached Groq's limit of 200,000 tokens per day (the saved replies average about 1,350 tokens each). The schedule asks the diagnostic panel first, so most replies come from the 30 panel maps; the direct arm has 8 of its 200 maps so far. Rerunning `run --provider groq` continues from the first missing job. These counts are small and the intervals wide:

| Condition | Correct | Wilson 95% |
| --- | ---: | ---: |
| Direct question: verdict and total | 0/8 | 0–32% |
| Direct question: verdict only | 2/8 | 7–59% |
| False YES on late trips (direct) | 4/4 | 51–100% |
| Aisle transcription with the closed aisle | 7/7 | 65–100% |
| Route and time from the image | 5/15 | 15–58% |
| Route and time from the graph as text | 7/12 | 32–81% |
| Forced verdict without the image | 8/16 | 28–72% |
| Hidden limit reported as missing | 11/11 | 74–100% |
| Scan-style copy: verdict and total | 0/8 | 0–32% |

The pattern so far: the model reads the map, including every aisle time beside BIN distractors, but does not route reliably. Of 15 route answers from the image, 3 used the closed aisle, 6 reported totals that disagree with their own steps and 1 chose a longer legal route. With the graph given as text, 4 of 12 still chose a longer route. This agrees with the routing comparison below, where letting code do the routing on the model's readings was exact on 8/8 maps.

### Balanced visual study (v2, historical)

The [frozen study](outputs/visual-study-v2/manifest.json) contains 200 maps from 100 distinct seeds and lots. Each matched pair differs only in its closure. Exactly 100 maps meet their deadline. A seed changes weights and geometry within a tier; the 100 pairs share three underlying graph templates. Eight-junction cases add two-digit costs and rack IDs. Version 2 places a handling-time label below the plan and marks the junction IDs. The historical PNGs retain their original appearance.

The schedule fixes 200 direct calls and five additional conditions on the same six diagnostic images, for 230 requests per model. The panel contains one pair per tier. The map-plus-route and graph-only prompts allow a short calculation. Tile-level transcription, overrun minutes, a forced verdict without an image and a hidden-deadline control test different skills. Scores and denominators are specific to each condition. Strict route scoring expects the exact YES/NO vocabulary; alternate verbal verdicts can lose strict credit even when the route and time are correct. The study report provides per-tier scores and percentile intervals resampled by pair. A six-image panel is descriptive.

The first published snapshot contains 49 replies. Qwen read the full graph and closure on 6/6 images, recognized a hidden deadline on 6/6, and guessed 4/6 verdicts without an image. On four of six text-graph tasks it returned the correct route and all three time fields but used a verbal verdict outside the strict scorer's vocabulary. With the image and a requested route, one reply traversed a closed aisle. Direct verdicts were correct on 8/19 received maps, exact answers on 0/19, and false assurances occurred on 1/9 received late maps. Groq throttled the remaining 181 jobs. The report also gives Wilson intervals for exact-pair accuracy on completed pairs. The score for 19 received responses is provisional.

The configured Groq account exposed one documented image-input model, `qwen/qwen3.8-27b`. Separate project credentials can be selected by name, e.g. `python visual_study.py run --key-name GROQ_API_KEY_PROJECT`. Store the value only in the ignored `.env` or your environment. A different credential does not establish that a different model was tested.

```sh
python visual_study.py freeze
python visual_study.py replay
python frontend/export_data.py
```

Run `python visual_study.py run` with your configured Groq key to collect missing scheduled responses. The runner retains the first received answer for each job, uses bounded retries on throttling, and saves partial results. The [run directory](outputs/visual-study-v2/runs) gives actual received counts and model IDs. A generated map counts as evaluated only after its response is recorded. To export the static site with its public PNGs and submission files, use `python frontend/export_data.py --site <output-folder>`.

View Team OutLiers’ [submission deck (PDF)](submission/LogiForge-Team-OutLiers.pdf) or download the [editable PowerPoint](submission/LogiForge-Team-OutLiers.pptx).

### Matched routing comparison

On eight fresh maps, the assisted reader returned the correct deadline verdict **and** exact time on **8/8**. Direct answers from the same Groq model got **0/8** exact. Both methods received one call per map at temperature zero. The assisted method locates junctions and the closed aisle in the public PNG, gives Groq enlarged crops of the open-aisle numbers and the handling-time footer, then runs shortest-path routing on those readings. The inference command accepts only a PNG.

| Metric | Direct Groq | Assisted Groq + routing |
| --- | ---: | ---: |
| Correct verdict | 4/8 | 8/8 |
| Correct verdict and minutes | 0/8 | 8/8 |
| Both maps in a pair exact | 0/4 | 4/4 |
| False YES on late trips | 4/6 | 0/6 |
| Total provider-reported tokens | 15,496 | 9,324 |

The [frozen schedule and maps](outputs/routing-comparison/manifest.json) cover four eight-junction layouts checked for structural overlap with development, the original pilot and one another. Both arms answered all eight maps. Six trips were late, so an always-NO guess would get 6/8 verdicts. The [report and individual responses](outputs/routing-comparison) include every scored item. The image reader assumes the native LogiForge resolution, palette, straight aisles and two fixed end bays. Its performance on scans, other renderers or a different model is unknown.

Replay the comparison after building the judge image, or inspect what the model sees locally:

```sh
docker run --rm --network none logiforge-judge python compare_routing.py replay
python assisted.py outputs/routing-comparison/p01/map-a/public/map.png --reading-sheet reading.png
```

Omit `--reading-sheet reading.png` to get a live assisted decision with the configured Groq key. `python compare_routing.py run --out <new-folder>` repeats both arms on the published maps and resumes missing responses if interrupted. Use fresh layouts for a future held-out claim.

### Walkthrough, note and original pilot

Watch the [narrated, captioned walkthrough](submission/walkthrough.mp4) (about seven minutes, in six chapters) or read the [two-page technical note](submission/technical-note.pdf). The walkthrough explains the idea, solves one map pair step by step, shows how tasks are built and checked, runs `check_all.py` and the mutation check, shows what the model received and replied on that map, and goes through the first version 3 results condition by condition. The note and the [project concept](submission/project-concept.pdf) are printed from the HTML files beside them.

From the repository root, build once, then run every offline check (the default command) or only the tests:

```sh
docker build -t logiforge-judge .
docker run --rm --network none logiforge-judge
docker run --rm --network none logiforge-judge python -m unittest -q
```

The build downloads Python and pinned dependencies. Replay and tests use the packaged examples with networking disabled. For the recorded development example, run `docker run --rm --network none logiforge-judge python groq_pair.py --generated outputs/generated-73-6-flip --offline`. The two verified totals are 16 and 29 minutes. The saved model replies gave 21 and 23 minutes. All original replies, reference routes and maps are in the [seed 73 evidence folder](outputs/generated-73-6-flip).

## Held-out pilot

The original pilot varied graph topology. Pairs p02 and p04 reuse seed 300 at tier 8 and share placement, lot and handling times. Keep their archived predictions as historical evidence. The new balanced study separates seeds across pairs. The original no-image control allowed UNREACHABLE; the new guess control explicitly requires YES or NO.

| Groq condition | Valid responses | Correct verdict | Correct verdict and minutes | Fully correct pairs | False YES on late trips |
| --- | ---: | ---: | ---: | ---: | ---: |
| With map | 8/8 | 5/8 | 2/8 | 0/4 | 2/4 |
| Without map | 7/8 | 0/8 | 0/8 | 0/4 | 0/4 |

Both conditions returned eight replies. With no map, seven replies said UNREACHABLE and one was invalid. All eight routes were reachable. On [lot L685, map B](outputs/heldout-v1/p01/map-b/public/map.png), the fastest trip took 27 minutes under a 25-minute allowance. Groq answered YES and 24 minutes. The raw replies and reference route are stored beside the image. These are descriptive results from four synthetic pairs on one model.

Run `python evaluate.py replay` to reproduce the matched Groq evaluation offline. The [pilot results](outputs/heldout-v1/report.json) include per-map responses, denominators, exact-pair scores and false assurances. `python evaluate.py freeze` regenerates and verifies the inputs against the frozen manifest. `python evaluate.py run` collects missing responses with the configured key and reuses received answers. Run one live evaluator at a time.

The pilot contains four pairs on four base graphs that differ from every development template and from one another, checked by graph isomorphism before calls. The two verdict-changing pairs, one YES/YES detour and one NO/NO harmless closure yield four YES and four NO images. The manifest fixes the item hashes, prompt, model settings and shuffled order of all 16 requests. Each item appears once with its PNG and once with the same question alone in a fresh context. A no-image request contains no map, scene, filenames or answer metadata.

All scheduled items count in accuracy; a missing or invalid reply earns zero. Pair credit requires both verdicts and both times. An always-YES guess gets 4/8 verdicts. The text-only inputs contain no case-specific evidence. Their scores measure what the prompt alone elicits on these items. The published pilot is available for replay; use new reserved topologies for future unseen evaluation after tuning.

Generate and evaluate a new warehouse development pair from the project folder:

```powershell
python generate.py --seed 42 --tier 6 --case harmless
python groq_pair.py --generated outputs/generated-42-6-harmless --offline
```

The second command replays the two real Groq replies included for seed 42. Omit `--offline` for a new pair to collect any missing responses. The credentials stay in the project's ignored `.env` file. Run `python -m pip install -r requirements.txt` first in a fresh Python environment.

### What the generator varies

Choose a five-junction perimeter or a six- or eight-junction layout with cross aisles. The seed controls junction spacing, bay assignment, travel weights, handling times and closure selection. In each twin, only the X moves. A `flip` changes the deadline verdict; a `same-verdict` detour changes the fastest time while holding the verdict fixed; a `harmless` closure preserves an optimal route, its time and its verdict. All three go through the independent route checker and PNG checks before export.

Each output directory contains the scene and seed, validation log, and one public image and prompt per map. A Groq run adds raw replies and a pair score. Regenerating the same inputs verifies the saved files and preserves model evidence. These are development cases; different seeds within a tier share a topology.

## Step 1: verify the L7 warehouse decision

A pallet spends 5 minutes unloading and 4 minutes in inspection. It must reach cold storage within 20 minutes of the start of unloading. Each twin uses the same five junctions and five undirected aisles. Only the closed aisle changes.

| Closed aisle | Fastest legal travel | Total time | Meets limit |
| --- | --- | --- | --- |
| Upper crossing | Lower route, 3 + 3 | 15 minutes | YES |
| Lower-left leg | Upper route, 4 + 6 + 4 | 23 minutes | NO |

### Run from this folder

Use Python 3.12 or 3.13. In PowerShell, run:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python run_l7.py
.\.venv\Scripts\python -m unittest -v
```

If your Python environment already has the pinned NetworkX version, run `python run_l7.py` and `python -m unittest -v` directly.

### How the result is checked

1. `fixtures/l7.json` stores the shared layout, clock, allowance and the two possible closures.
2. `routing.py` validates the fixture, removes the selected aisle and runs weighted Dijkstra. It returns the total minutes, verdict and a route that achieves that time.
3. `verify.py` starts from the raw aisle list and walks every simple legal route. It independently checks the verdict, minimum total and the reported route. Both twins must pass before the runner prints results.
4. `test_routing.py` covers the worked pair, exact-deadline decisions, the fewest-edges mistake, an illegal route with correct numbers, an unreachable cold room and an unknown closure.

## Step 2: render the L7 floor plans

Install the pinned requirements, then run from this folder:

```powershell
python render_l7.py
python -m unittest -v
```

The default output folder is `outputs/l7/`. Use `python render_l7.py --out another-folder` for a fresh export. The input to the visual task is one PNG and the question: “What is the minimum total time from the start of unloading until the lot reaches the cold room, and does it meet the displayed limit? Equality qualifies.” Give the reader a single map. Keep the companion image and the private `validation.json` with the evaluator.

The fixture contains pixel coordinates for its five junctions and three rack blocks. The renderer draws the same orthogonal aisles, times and labels in both PNGs, then opens a gap at the midpoint of the closed aisle and draws its X. The pinned Pillow package supplies the font. This template covers the five-node L7 fixture.

`validate.py` checks the measured text boxes against the geometry. It examines each saved PNG for a single connected red X with two diagonals, a centroid within two pixels of the expected midpoint and sufficient clearance from every open aisle. The pair must match pixel for pixel outside the two closure windows. The validation report records those measurements, route, answer and PNG hash. Tests exercise erased, duplicate, incomplete and misplaced marks, label collisions, unexpected twin differences and byte-identical regeneration.

## Step 3: prepare one blind model trial

```powershell
python trial_l7.py prepare
python trial_l7.py replay --reply fixtures/sample-reply-wrong-minutes.json
```

Preparation regenerates and verifies the L7 pair. It selects the second map for this development trial and writes only the image and fixed question to `outputs/l7-development-trial/public/`. Keep the adjacent `reference.json` on the evaluator side. The prompt requests a JSON verdict and an integer total time. The scorer checks the image and prompt hashes before replay and reports verdict correctness, exact correctness, false assurance and invalid or missing text.

The included hand-written sample gets the verdict right and the minutes wrong. This offline exercise does not send an API request. The live trial is pending organizer access. Once the assigned interface is available, send the prepared public inputs in a fresh context, retain the original provider response and model ID, and replay the exact assistant text. Keep the sample out of model-performance results.

### Try the prototype with one Groq key

Open the project’s `.env` file, paste your key after `GROQ_API_KEY=`, and save it. Both Groq commands use the process environment first, then this file, then a hidden terminal prompt. Git ignores `.env`.

Run `python groq_trial.py` to send one verified map and its question to Groq. Look in `outputs/l7-development-trial/groq-runs/` for the raw response, assistant text and scored result. Each attempt has its own directory. Label these as Groq development results. Use the organizer's assigned model for the official trial when its instructions arrive.

### Complete the matched pair

After the first saved Groq reply, run `python groq_pair.py`. The command checks that reply and sends the other PNG in a fresh request using the same prompt and settings. It uses the first received response for each map, including wrong answers. Once both are available, find the two predictions, exact-pair score, per-image scores and false-assurance count in `outputs/l7-groq-pair.json`. Use `python groq_pair.py --offline` to replay saved evidence without credentials or API usage.

### Same-verdict control

Run `python groq_pair.py --same-verdict` to test the same two routes with a 25-minute limit. Within this pair only the closure moves. The lower route takes 15 minutes including unloading and inspection, and the upper route takes 23 minutes. Both qualify. A constant YES earns both verdicts; exact-pair credit requires both times. The false-assurance rate is undefined on this pair because neither reference verdict is NO.

The command sends each image independently. If interrupted, rerun to collect any missing reply. Add `--offline` to prepare or replay without API calls. The public maps, private references, provider responses and final pair score live under `outputs/l7-same-verdict/`. This control shares its topology with the original development pair and belongs in the same dataset split.
