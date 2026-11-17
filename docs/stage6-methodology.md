# Stage 6 methodology

Stage 6 explains the fixed Stage 4 Logistic Regression. It does not fit any research model, change a decision threshold, download market observations or repeat final evaluation.

The complete saved preprocessing pipeline transforms both reference observations and the exact numerical/ticker row retained by the daily prediction. No scaler, imputer or encoder is refitted. `model_revision` is returned with the prediction; explanation code checks it against the currently trusted model. Original feature values are displayed; calculations use transformed values.

The background is up to 256 rows from the original Stage 3 `partitions/train.parquet` only. The final classifier was refitted on training plus validation, but the explanation reference remains the original training partition. SHA-256 of `42:RowId` ranks rows, with RowId as a tie breaker. This is deterministic, label-independent sampling. No validation, test or monitoring values construct the reference distribution. The source checksum must match the immutable Stage 4 `input_checksums.json` record. All selected row IDs, source hashes, raw reference values, feature names, transformed means, software versions and method version are recorded by `python -m src.verify_stage6` in a new timestamped report folder.

`shap.LinearExplainer` uses `shap.maskers.Independent` with max_samples equal to the selected sample size, avoiding a second implicit subsample. This is interventional SHAP under independent feature masking. Correlated indicators and one-hot ticker columns are treated independently; this is a stated explanation assumption, not a causal claim. Ticker contributions are summed for display. The six largest absolute grouped contributions are shown; remaining contributions sum to Other features. The complete grouped table is also available.

The output is Bullish log-odds. The binary classifier class order determines the sign of the score and contributions. Baseline plus all contributions must match the signed decision function; applying the logistic sigmoid must match P(Bullish). Both checks use absolute tolerance 1e-9 and relative tolerance 1e-7. Log-odds contributions are never called probability percentage-point changes. The sigmoid of the expected log-odds is not necessarily the mean background probability.

An explanation consumes the exact input row returned by `_cached_prediction`. It does not recalculate indicators or select another observation. Stock, model revision, probability and schema mismatches fail closed. Input/target dates come from the same prediction result. Historical/outdated status is displayed on each render rather than inferred from the numerical explanation cache.

The explainer resource cache includes the model revision, training hash, method settings and package versions. Explanation cache keys also include the full original input row, monitoring revision and forecast dates. New source hashes are checked outside caches. The Intraday fragment is unmodified; the explanation render call lives only in the existing daily prediction panel. Tests include a static import-isolation check; this does not prove runtime isolation, which remains an application check.

Model estimates remain uncalibrated; the saved near-chance test performance remains visible under Model information. Explanations do not improve accuracy or establish why a market price moved.

References:
- https://shap.readthedocs.io/en/stable/generated/shap.LinearExplainer.html
- https://shap.readthedocs.io/en/stable/generated/shap.maskers.Independent.html

Local commands and manual checks are in START_HERE.md in the delivered package. Follow README-stage6.md in the project after installation.
