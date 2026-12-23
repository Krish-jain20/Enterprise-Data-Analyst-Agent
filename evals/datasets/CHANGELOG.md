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

## golden_v1, 2026-12-23, two checks corrected
The owner approved both. The saved answers of the baseline and of every later version were graded again, and the old results files are kept.
- `conflict-04`: also accepts "a photo", because "send a photo of the item and the box together" is correct.
- All questions about rates: 0.0673 is accepted as 6.7%. This is a change in `grade.py`, not in the questions.

## conversation_v1, 2026-12-23
- 10 new dev questions in a file of their own: 5 multi-part and 5 follow-ups. Waiting for the owner's review.
- They were written before any system answered them. Expected numbers come from running each `reference_sql`.

## calculation_v1, 2026-12-23
- 3 new dev questions that need more than a sum or a percentage, to test whether the Python step helps. Waiting for the owner's review.
- They were written before any system answered them. Expected numbers were calculated twice, in SQL and in Python, with the same result.

## refusal_v1, 2026-12-23
- 10 new dev questions: 5 where the system should ask, and 5 where it should say "not enough evidence". Waiting for the owner's review.
- Written before the answer rules of milestone 7. They are not run until those rules are final, so the rules cannot be tuned towards them.
