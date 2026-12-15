# External retrieval and Render retention check (2026-12-15)

## Independent labels: what was tested

Two third-party datasets were sampled by a fixed rule **before scoring**. The
scripts fetch upstream rows, compare every row with a committed SHA-256
fingerprint, and stop if a row changes. Only manifests and rank results are
committed; source passages are not copied into this repository.

| Dataset | Label origin | Fixed sample | Source passage retrieval |
|---|---|---:|---:|
| [KLUE-MRC validation](https://huggingface.co/datasets/klue/klue) | Human-authored passage questions and answers; pre-existing labels, not a new blind review for this repo | 20 answerable, unique passages from offsets 100–149 | hit@1 20/20, hit@3 20/20, hit@5 20/20 |
| [FinDartBench](https://huggingface.co/datasets/davidkim205/FinDartBench) | Third-party DART disclosure QA built with LLM generation and multi-stage validation; **not human-blind** | Offsets 0, 1000, …, 13000; 14 unique source chunks | hit@1 11/14, hit@3 13/14, hit@5 14/14 |

The FinDartBench top-1 misses are at offsets 7000 (rank 2), 11000 (rank 3),
and 13000 (rank 5). The evaluation corpus contains only the sampled passages;
this is a small relative-ranking check, not a production-sized document search.
The questions were not checked for completeness of an Agent response. Neither
dataset tests approval, conflicting policy, cited-claim truth, or operational
business performance. KLUE-MRC is general reading comprehension rather than
procurement policy; FinDartBench is financial disclosure QA. Their results
must not be reported as procurement recall or gate accuracy.

Run locally with network access:

```powershell
python scripts/evaluate_klue_mrc_retrieval.py
python scripts/evaluate_findart_retrieval.py
```

The checked-in manifests record the dataset revision, row offsets and
fingerprints. If the hosting service changes or disappears, historical results
remain reviewable but a fresh run is unavailable until the exact data is
obtained from its license-compliant source. KLUE-MRC is CC BY-SA 4.0;
FinDartBench's dataset card lists CC BY-NC 4.0.

## Render Free: what can be preserved

The public demo uses SQLite at `/tmp/evidence_gated.db`. Render Free local files
can disappear on redeploy, restart or idle spin-down. Disabling auto-deploy
does **not** make this database persistent. Free web services have no shell or
SSH access and cannot attach a persistent disk. The API has no run-list
endpoint; a known 128-bit run ID is needed to read a record. Therefore the
current remote database cannot be exported in full through this application,
and unknown historical run IDs cannot be recovered by this procedure.

For a **known** run ID, an operator can save a private JSON snapshot:

```powershell
python scripts/export_known_remote_run.py `
  https://evidence-gated-work-agent.onrender.com `
  run_<32 lowercase hex digits> `
  C:/private/agent-run.json
```

The script refuses to overwrite, checks the returned ID and required audit
and evidence fields, and reports the file SHA-256. A snapshot preserves one
API view; it cannot be imported as a SQLite DB or restore server state. The
request, approval reason, and audit payload may be sensitive, so keep it out
of Git and public Releases.

On 2026-12-15 a new synthetic public run was fetched through the live API and
exported to a **private local path** with 5 audit events; the API reported a
valid audit chain. The file hash was
`b2d46781935c1e59e711cdb356bbb59f9306a54894a20822c3ccb2afaf316d58`.
This demonstrates known-run export, not a complete historical remote backup.

For durable future history, migrate the server to a persistent database or a
Render paid persistent disk, then test backup **and restore** before relying on
it. Until then the public demo is explicitly ephemeral. Auto-deploy is left
off pending a deployment decision; this is change control, not record
preservation.
