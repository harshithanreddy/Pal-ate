# Palworld Voice-of-Player Snapshot

A small analytics project on public Steam reviews of Palworld (English, Japanese, Chinese), collected December 4, 2026. It asks what players complain about, whether languages differ, which problems appear even in reviews that recommend the game, and how far AI-assigned labels can be trusted.

*Independent portfolio project. Not affiliated with or endorsed by Valve, Steam or Pocketpair. Review text is not published here, only labels, metadata and aggregates.*

## Start here

| Read | File |
|---|---|
| The whole project on one page | `docs/one page summary.pdf` |
| Full write-up: data, methods, results, recommendations, limits | `docs/full writeup.pdf` |
| Every table and figure, with 95% intervals | `docs/results.pdf` |
| Chart images (fig1 to fig6) | `docs/figures/` |

Figure numbers are the same in every document: Fig 1 complaints by language, Fig 2 negative and mixed reviews, Fig 3 friction in thumbs-up reviews, Fig 4 playtime, Fig 5 sentiment and time windows, Fig 6 AI tags against the hand-checked estimate.

## Key results

- **Players are overwhelmingly positive.** 96% of 578 reviews (English 195, Japanese 197, Chinese 186) are thumbs-up.
- **By the AI's labels,** the friction left in thumbs-up reviews centres on late-game grind (9.4%) and thin endgame content (8.1%).
- **The AI over-tags.** In an English hand-check, only 38% (27 to 51%) of the AI's complaint tags matched a hand reading (31% before five labels were corrected). By hand, grind, endgame content, base automation, controls/UI and Pal behaviour each come to about 4 to 7 of 195 English reviews, so they cannot be ranked.
- **The mood scores look better than they are.** On 60 random English reviews the AI's sentiment matched the hand reading 96.7% of the time, but always answering "positive" would score 93.3%. On the 39 reviews with an AI complaint tag they agree 27 times (69%).
- **Languages differ little.** Two gaps clear the intervals, neither holds among negative and mixed reviews, and the Japanese sample covers 3.7 months against about a week for the others.
- **Japanese and Chinese labels are not validated.** The author does not read either language.

## Re-run the analysis from the committed labels

No Steam access and no model calls are needed.

```
pip install -r requirements.txt
python -m pwvop.report        # every table; also saved to data/public/results/
python -m pwvop.charts        # figures fig1 to fig6, saved to docs/figures/
python -m pytest              # tests
```

A dashboard is included (`streamlit run app.py`), also live at https://pal-ate.streamlit.app/. Nothing else depends on it.

## Build a new snapshot from scratch

```
python -m pwvop.collect                    # newest usable reviews per language group
# edit data/public/collection_context.json, field manual_notes (sale, patch, events in the window)
python -m pwvop.export_batches             # data/private/batches/batch_NN.csv + LABELING_PROMPT.txt
# label each batch in a chat with the prompt in LABELING_PROMPT.txt; save the reply lines to a text file
python -m pwvop.import_labels labels_batch1.txt --model "<model name>"
# add non-reviews and wrong-language rows to data/public/exclusions.csv, each with a reason
```

**Validation (English).**

```
python -m pwvop.validate sample --n 60 --groups en   # random blind sheet, no model labels shown
# hand-label the sheet in a spreadsheet, delete the text column, and save it as hand.txt (CSV UTF-8):
# id,sentiment,topics with topics separated by |, for example en_0001,mixed,grind|balance
python -m pwvop.import_labels hand.txt --model human --hand
python -m pwvop.validate score                       # blind scores
python -m pwvop.validate topup                       # complaint-tag audit sheet
# label data/private/validation_topup_blank.csv blind, save and import it the same way, then:
python -m pwvop.validate score                       # adds the complaint-tag audit
python -m pwvop.report
python -m pwvop.charts
```

Optional: put re-reviewed reference labels in `data/public/hand_adjudication.csv` (id, sentiment, topics, reason) and `score` also reports adjudicated results. `scripts/adjudication_summary.py` summarises how many labels changed. `scripts/normalize_labels.py` repairs a hand-assembled labels file.

## Method in brief

- **Sample.** The newest reviews per language, at least 20 characters. Chinese pools Simplified and Traditional. About 200 per language before exclusions. Author IDs are not kept.
- **Labels.** Each review gets a sentiment (positive, negative, mixed) and up to three topics from a fixed 13-topic taxonomy. All labels were assigned by an AI model (Claude) in conversation, in batches of about 100. The model name and date are recorded in `labels.csv`. Re-labelling may not give identical results, which is why the labels are committed.
- **Complaint topics and context topics.** Nine topics are complaint topics. Price and controversy are reported as mentions only, because many positive reviews mention them.
- **Validation.** 60 randomly chosen English reviews were hand-labelled blind by one annotator. After seeing the AI labels, the author re-reviewed every disagreement (`hand_adjudication.csv`). The blind scores are the independent result; the adjudicated scores are optimistic.
- **Complaint-tag audit (English).** A top-up hand-labelled, blind, every English review with an AI complaint tag (39 reviews, 55 tags) plus a random 87 of the 156 untagged reviews. Precision of the AI's complaint tags is a full count; recall is estimated from the random sample with a bootstrap interval. How each review was drawn is recorded in `validation_design.csv`.
- **Five corrected labels.** The blind reading called five thumbs-down reviews positive. The author reread them, knowing they were in doubt, and marked all five mixed. The first labels stay in `hand_labels.csv`, the corrections are in `hand_reread.csv`, and `score` reports both.
- **Uncertainty.** Shares carry 95% Wilson intervals. A language difference is reported only when the intervals do not overlap.
- **Cross-check.** Review topics are mapped to the Pal Balance Audit's findings in `data/public/audit_findings.csv`. This is descriptive only.

## Limits

A snapshot, not a trend. Windows differ by language (Japanese spans about 3.7 months, English and Chinese about a week). The sample coincides with a 30% discount, the 2026 Steam Awards period and the days before the 1.1 update. The AI's complaint labels are lenient, miss some complaints, and were hand-checked in English only. Steam reviewers are self-selected and console players are invisible. About 200 reviews per language limits what can be claimed.

## Data source and terms

Reviews were fetched on December 4, 2026 from Steam's public `IUserReviewsService/GetAppReviews` endpoint on `api.steampowered.com`, using a few dozen read-only requests. Valve's Steam Web API Terms of Use and Steam Subscriber Agreement do not explicitly address aggregate statistics derived from public reviews. Only labels, per-review metadata and aggregates are published; raw review text stays private (`data/private/`, git-ignored). If Valve or a reviewer objects, the data will be removed.

## Layout

```
pwvop/              collect, export_batches, import_labels, validate, analyze, report, charts, dashboard
scripts/            normalize_labels.py, adjudication_summary.py
data/public/        committed: labels, review metadata, exclusions, hand labels, rereads, adjudication,
                    validation scores and design, complaint-tag audit, audit mapping, results/
data/private/       NOT committed: raw review text, label batches, blind sheets, disagreement lists
docs/               summary, write-up and results PDFs; figures/ holds the PNG charts
app.py              dashboard
tests/              pytest
```