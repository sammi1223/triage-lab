# Triage Lab

**[Launch the live demo ↗](https://sammi1223.github.io/triage-lab/)**

Try the examples immediately in your browser. The [browser version](docs/router.mjs) runs the classifier locally and keeps the latest 30 reviews in browser storage. The Python version below uses an HTTP API and a SQLite database. Both versions use the same synthetic cases.

[![Triage Lab checks](https://github.com/sammi1223/triage-lab/actions/workflows/checks.yml/badge.svg)](https://github.com/sammi1223/triage-lab/actions/workflows/checks.yml)

A local web app that routes support tickets to **Access**, **Billing** or **Sync**. When the evidence is weak or two queues are too close to call, the app asks a person to decide.

[Classifier](model.py) · [HTTP API and SQLite](server.py) · [Browser UI](app.js) · [Tests](test_triage.py) · [Synthetic data](examples.json)

## Run locally

Use Python 3.10 or newer. The app uses only the Python standard library and browser APIs.

```sh
git clone https://github.com/sammi1223/triage-lab.git
cd triage-lab
python3 server.py
```

Open [the local app](http://127.0.0.1:8765/). Select a row to inspect its prediction, compare the evidence, and save a decision. Use synthetic text only. The demo stores ticket text in a local SQLite file and sends it in query strings to the local server.

## Three experiments

1. **Find an error.** Select “Can I get a PDF for last month?” The expected queue is Billing, but none of the words match the training vocabulary. Try “Can I get last month's invoice?” and watch the nearest example change.
2. **Trade automation for caution.** Move the cutoff from 0.36 to 0.60. The app sends four additional tickets to a person. The score is cosine similarity, not a probability.
3. **Reproduce a stale write.** Open the same ticket in two tabs. Save one decision, then try to save the other. The server rejects the stale version with HTTP 409 and the browser reloads the saved decision.

## How routing works

The model builds a TF-IDF vocabulary from 18 labeled tickets. It normalizes each vector, finds the closest example per queue, and compares the two highest scores. No known terms, a score below the cutoff, or a gap under 0.10 triggers manual review. Each suggestion exposes the match that led to it.

| Minimum similarity | Automatically routed | Correct among routed | Exact labels including Review |
| --- | ---: | ---: | ---: |
| 0.36 | 11/16 | 11/11 | 15/16 |
| 0.60 | 7/16 | 7/7 | 11/16 |

The 16 held-out tickets are hand-written examples. They expose behavior on a small fixture and cannot establish real-world accuracy. A useful follow-up would compare this baseline with embeddings on independently labeled tickets and measure mistakes at the same routing coverage.

## Design decisions

- **A prediction and a review are separate.** Saving a correction leaves the model and evaluation set unchanged. It takes a deliberate dataset update to change the classifier.
- **The database arbitrates races.** A unique key guards the first insert. Later updates require the last observed version in the SQL predicate. The server checks the affected row count.
- **The browser ignores stale responses.** A request counter keeps a slower prediction from replacing the result for a newer edit.

The demo uses exact trimmed ticket text as the key. Two identical messages share a review. A multi-user service would need stable ticket IDs, authentication, a retention policy and an audit trail. Keep this demo on loopback.

## Verify

```sh
python3 -m unittest -v
python3 model.py
python3 smoke.py
```

The unit suite covers model behavior, invalid requests, concurrency and stale edits. The smoke test starts a temporary loopback server and checks the UI assets, a prediction and a database round trip.

Created with AI assistance as a standalone engineering sample. All tickets are fictional.
