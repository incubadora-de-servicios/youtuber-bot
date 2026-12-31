## Implementation Plan — Procedural v1

### Decisions

- **Two niches at the same time.** Each niche has its own config file and its own channel. The ambient niche is epic medieval fantasy music: one-hour videos with an illustration and animated effects, for example a fire. The explanatory niche is home electricity use and savings in Spain, in Spanish, with real data and original analysis in each video.
- **The target is a Celaut service.** The core is a plain Python package with a CLI for now. Packaging is a later phase. An instance can lose its local disk, so the database and runs paths are always explicit and must point to durable storage.
- **A person approves each live video.** An approval belongs to one manifest hash. A changed render has a new hash and needs a new approval. Live publishing must pass the approval gate, which also verifies the files again.
- **All audio and images are synthetic,** including the narration.
- **One concept can have many renders.** The concept is the experiment. Each render is immutable, and its id is its manifest hash.
- **The explanatory niche uses only public data that a viewer can verify.** It does not use data from a private home. Each figure in a video must have its source, its date, and a link. The run keeps the raw response and its hash.
- **Prices come from OMIE,** the operator of the Iberian electricity market. The source is the public daily file of the day-ahead market (`marginalpdbc`), in EUR/MWh. A normal day has 96 periods of 15 minutes. A day with a clock change has 92 or 100.
- **These are wholesale prices, not the price that a home pays.** Each video must say this. It must not show an OMIE price as a PVPC price or as the amount on a bill.
- **The [OMIE legal notice](https://www.omie.es/es/aviso-legal) permits free use** of its public information if the original content is respected in full. Each video must name OMIE as the source and give the date of the data. Do not change the source values. Label each value that we calculate, for example an hourly average, as our own calculation. If a file is missing or incomplete, the video must not show a figure.

### Libraries and Runtime Stack

Schemas and CLI orchestration rely on `pydantic` and `typer` to enforce strict contracts and reproducible runs. Procedural audio synthesis uses `numpy`, `scipy`, and `soundfile`, while procedural visuals rely on `Pillow`, `pycairo`, and `matplotlib` for loops, diagrams, and slides. Final muxing, aspect-ratio adaptation, and loudness normalization are delegated to `ffmpeg`. State and experiment history live in `SQLite` (via `sqlite3` or `SQLAlchemy`), optimization uses `numpy` and `scikit-learn` for decayed bandit updates, and publishing/analytics adapters use `httpx`.

### Directory Layout

The repository separates configuration (one file for each niche in `config/`), core contracts (`schemas.py`), persistence (`store.py`, `runs.py`), the approval gate (`approval.py`), and decision logic (`optimizer.py`, `concept.py`) from media synthesis (`procedural/audio.py`, `procedural/visual.py`), assembly (`compositor.py`), distribution (`publisher.py`), and telemetry (`analytics.py`). Generated artifacts are isolated under `runs/<concept_id>/<manifest_hash>/` so every output retains its seed, manifest, and media files for inspection or replay.

### Implementation Phases

#### Phase 0 — Contracts, Reproducibility, and Storage

The system must treat every render as an immutable experiment before optimizing anything. Locking schemas, random seeds, and storage contracts early prevents silent drift between what was generated, what was published, and what was measured. A `dry-run` publishing mode also protects API quotas and isolates pipeline bugs from platform-side failures.

#### Phase 1 — Procedural Engines and Compositor

Both audio and video must be generated from explicit parameters and deterministic seeds so ablation tests remain valid (for example, changing only the visual profile while holding topic and audio constant). Centralizing muxing, scaling, aspect-ratio adaptation, and loudness normalization in the compositor keeps platform formatting rules out of the generators and guarantees consistent baseline quality across formats.

Procedural synthesis alone is not sufficient for the two niches. Phase 1 adds three engines, each behind its own interface:

- **Speech:** narration in Spanish.
- **Music:** music in the style of the ambient niche, from a generative model or virtual instruments.
- **Illustration:** the images that the compositor animates.

The license of each engine must permit commercial use. This applies to the code and to the model weights. A separate evaluation selects the engines.

For each engine, the manifest records the name, version, model hash, parameters, and seed. This is sufficient to repeat a render, but it does not promise equal bytes: a GPU model can give different output on different hardware. For this reason, the file hashes in the manifest are the record of what was made. A repeated render with different bytes is a new render and needs a new approval.

#### Phase 2 — Closed-Loop Simulation and Parameter Discretization

Continuous parameter spaces fail quickly under sparse feedback, so v1 should discretize variables into coarse buckets before attempting live optimization. Exponential time decay ensures recent audience shifts outrank stale history, while a lightweight bandit policy balances exploitation with a minimum exploration floor. Validating on synthetic rewards confirms the loop converges toward local optima without collapsing onto a single configuration.

#### Phase 3 — Live Publishing, Windowed Ingestion, and Reward Normalization

Real-world metrics stabilize at different speeds and carry strong format bias, so updates should be gated on minimum impression thresholds and sampled at fixed post-publish windows. Normalizing rewards per format before updating priors prevents naturally long sessions from crowding out short explanatory videos, turning noisy platform telemetry into a reliable signal for the next iteration.
