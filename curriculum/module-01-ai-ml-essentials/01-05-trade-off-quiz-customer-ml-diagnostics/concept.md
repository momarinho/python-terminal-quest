# Trade-Off Quiz: Talking to Customer Data Teams

Forward-Deployed Engineers spend as much time reviewing client notebooks and aligning with operations stakeholders as writing Python. Knowing how to translate business costs into metrics—and how to spot silent pipeline bugs—builds immediate credibility.

## 1. Translating Error Costs into Thresholds

False positives (FP) and false negatives (FN) rarely have equal business cost:
- **High FN cost** (medical triage, fraud loss, safety alerts): missing a true positive is expensive or dangerous, whereas a false positive only triggers a cheap human check.
- **High FP cost** (automated account suspension, aggressive spam blocking): wrongly flagging a good customer hurts revenue or trust.
- Decision thresholds should be tuned against explicit **precision or recall floors** rather than defaulting to `0.50` or raw accuracy.

## 2. Two Forms of Data Leakage

- **Preprocessing leakage**: Fitting scalers, imputers, or category vocabularies on the combined dataset before splitting.
- **Temporal / target leakage**: Including columns that are only populated *after* or *because of* the outcome being predicted (e.g., cancellation codes, refund timestamps, post-incident tickets).

## 3. Reading Train vs. Validation Gaps

- **High Bias (Underfitting)**: Both training and validation scores are poor and close together—the model lacks signal or capacity.
- **High Variance (Overfitting)**: Training score is high while validation score lags far behind—the model memorized sample noise or leaked features.
