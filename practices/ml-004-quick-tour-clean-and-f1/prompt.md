A small synthetic customer table (n = 300, generated in-script with a fixed
seed) arrives with two messy columns. `is_returning` should be Boolean but is
stored as inconsistent strings — "True", "true", "FALSE", "False", plus a few
stray "yes" entries that cannot be mapped with confidence and must become
missing. `spend` should be numeric but is stored as text, including exactly
one value with a leading "$" and exactly one literal "N/A". Clean both columns
(recognized Boolean strings to true/false, "yes" to missing; strip the "$",
turn "N/A" into missing), drop the rows left with any missing value and report
how many were lost. Then make a seeded stratified 70/30 train/validation split
on the binary `churned` label, fit a logistic regression of `churned` on
`spend` and `is_returning`, predict on the validation set at the 0.5
probability threshold, and compute precision, recall, and F1 by hand from the
four confusion counts (TP, FP, FN, TN) — no metric library calls. Python uses
numpy/pandas with scikit-learn's `LogisticRegression`; R uses base R with
dplyr and `glm(family = binomial)`.
