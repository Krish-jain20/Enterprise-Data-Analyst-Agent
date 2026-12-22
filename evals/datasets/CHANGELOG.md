# Test set changelog

Any change to a question or expected answer is recorded here, with the reason.
Scores from different versions of the file are not comparable. Each results file stores a hash of the test set it used.

## golden_v1, 2026-12-22
- First 50 questions, all in the dev split. Waiting for the owner's review.
- Expected numbers come from running each `reference_sql` on the seeded database.

## golden_v1, 2026-12-22, two checks corrected
The owner approved both. The baseline's saved answers were graded again, and the first results file is kept.
- `document-01`: also accepts "not", because "they do not get the freight back" is correct.
- `sql-document-09`: also accepts the incident note as proof, because page 1 gives the same ban date.
