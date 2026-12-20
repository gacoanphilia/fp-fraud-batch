-- =============================================================================
-- UPSERT: STAGING -> TABEL WAREHOUSE
-- Dijalankan oleh task 'upsert_warehouse' setelah load_to_staging selesai.
-- Pola tiap tabel:
--   1) DELETE baris yang tidak ada lagi di staging (warehouse = hasil run terakhir)
--   2) INSERT ... ON CONFLICT DO UPDATE (UPSERT, tidak membuat baris ganda)
-- DISTINCT ON = pengaman: 1 baris per kunci, supaya ON CONFLICT tidak error
-- "cannot affect row a second time" kalau staging kebetulan berisi kunci ganda.
-- =============================================================================

-- 1. trx_scored
DELETE FROM trx_scored t
WHERE NOT EXISTS (SELECT 1 FROM staging_trx_scored s WHERE s."tx_id" = t."tx_id");

INSERT INTO trx_scored ("tx_id", "step", "hour_of_day", "type", "amount", "name_orig", "name_dest", "dest_prior_count", "dest_is_new", "is_flagged_fraud", "is_fraud", "fraud_prob", "pred_fraud", "risk_label", "model", "prob_lr", "prob_rf", "prob_gbt")
SELECT DISTINCT ON ("tx_id") "tx_id", "step", "hour_of_day", "type", "amount", "name_orig", "name_dest", "dest_prior_count", "dest_is_new", "is_flagged_fraud", "is_fraud", "fraud_prob", "pred_fraud", "risk_label", "model", "prob_lr", "prob_rf", "prob_gbt"
FROM staging_trx_scored
ORDER BY "tx_id"
ON CONFLICT ("tx_id")
DO UPDATE SET
    "step" = EXCLUDED."step",
    "hour_of_day" = EXCLUDED."hour_of_day",
    "type" = EXCLUDED."type",
    "amount" = EXCLUDED."amount",
    "name_orig" = EXCLUDED."name_orig",
    "name_dest" = EXCLUDED."name_dest",
    "dest_prior_count" = EXCLUDED."dest_prior_count",
    "dest_is_new" = EXCLUDED."dest_is_new",
    "is_flagged_fraud" = EXCLUDED."is_flagged_fraud",
    "is_fraud" = EXCLUDED."is_fraud",
    "fraud_prob" = EXCLUDED."fraud_prob",
    "pred_fraud" = EXCLUDED."pred_fraud",
    "risk_label" = EXCLUDED."risk_label",
    "model" = EXCLUDED."model",
    "prob_lr" = EXCLUDED."prob_lr",
    "prob_rf" = EXCLUDED."prob_rf",
    "prob_gbt" = EXCLUDED."prob_gbt";

-- 2. hourly_summary
DELETE FROM hourly_summary t
WHERE NOT EXISTS (SELECT 1 FROM staging_hourly_summary s WHERE s."step" = t."step");

INSERT INTO hourly_summary ("step", "n_tx", "n_fraud", "total_amount", "n_transfer_cashout", "hour_of_day", "day")
SELECT DISTINCT ON ("step") "step", "n_tx", "n_fraud", "total_amount", "n_transfer_cashout", "hour_of_day", "day"
FROM staging_hourly_summary
ORDER BY "step"
ON CONFLICT ("step")
DO UPDATE SET
    "n_tx" = EXCLUDED."n_tx",
    "n_fraud" = EXCLUDED."n_fraud",
    "total_amount" = EXCLUDED."total_amount",
    "n_transfer_cashout" = EXCLUDED."n_transfer_cashout",
    "hour_of_day" = EXCLUDED."hour_of_day",
    "day" = EXCLUDED."day";

-- 3. model_metrics
DELETE FROM model_metrics t
WHERE NOT EXISTS (SELECT 1 FROM staging_model_metrics s WHERE s."task" = t."task" AND s."model" = t."model");

INSERT INTO model_metrics ("task", "model", "pr_auc", "roc_auc", "threshold", "valid_pr_auc", "tp", "fp", "fn", "tn", "precision", "recall", "f1", "n_test", "fraud_test", "train_seconds", "feature_set", "is_best")
SELECT DISTINCT ON ("task", "model") "task", "model", "pr_auc", "roc_auc", "threshold", "valid_pr_auc", "tp", "fp", "fn", "tn", "precision", "recall", "f1", "n_test", "fraud_test", "train_seconds", "feature_set", "is_best"
FROM staging_model_metrics
ORDER BY "task", "model"
ON CONFLICT ("task", "model")
DO UPDATE SET
    "pr_auc" = EXCLUDED."pr_auc",
    "roc_auc" = EXCLUDED."roc_auc",
    "threshold" = EXCLUDED."threshold",
    "valid_pr_auc" = EXCLUDED."valid_pr_auc",
    "tp" = EXCLUDED."tp",
    "fp" = EXCLUDED."fp",
    "fn" = EXCLUDED."fn",
    "tn" = EXCLUDED."tn",
    "precision" = EXCLUDED."precision",
    "recall" = EXCLUDED."recall",
    "f1" = EXCLUDED."f1",
    "n_test" = EXCLUDED."n_test",
    "fraud_test" = EXCLUDED."fraud_test",
    "train_seconds" = EXCLUDED."train_seconds",
    "feature_set" = EXCLUDED."feature_set",
    "is_best" = EXCLUDED."is_best";

-- 4. confusion_matrix
DELETE FROM confusion_matrix t
WHERE NOT EXISTS (SELECT 1 FROM staging_confusion_matrix s WHERE s."model" = t."model" AND s."actual" = t."actual" AND s."predicted" = t."predicted");

INSERT INTO confusion_matrix ("model", "actual", "predicted", "n")
SELECT DISTINCT ON ("model", "actual", "predicted") "model", "actual", "predicted", "n"
FROM staging_confusion_matrix
ORDER BY "model", "actual", "predicted"
ON CONFLICT ("model", "actual", "predicted")
DO UPDATE SET
    "n" = EXCLUDED."n";

-- 5. threshold_table
DELETE FROM threshold_table t
WHERE NOT EXISTS (SELECT 1 FROM staging_threshold_table s WHERE s."model" = t."model" AND s."threshold" = t."threshold");

INSERT INTO threshold_table ("model", "threshold", "tp", "fp", "fn", "tn", "precision", "recall", "f1")
SELECT DISTINCT ON ("model", "threshold") "model", "threshold", "tp", "fp", "fn", "tn", "precision", "recall", "f1"
FROM staging_threshold_table
ORDER BY "model", "threshold"
ON CONFLICT ("model", "threshold")
DO UPDATE SET
    "tp" = EXCLUDED."tp",
    "fp" = EXCLUDED."fp",
    "fn" = EXCLUDED."fn",
    "tn" = EXCLUDED."tn",
    "precision" = EXCLUDED."precision",
    "recall" = EXCLUDED."recall",
    "f1" = EXCLUDED."f1";

-- 6. pr_curve
DELETE FROM pr_curve t
WHERE NOT EXISTS (SELECT 1 FROM staging_pr_curve s WHERE s."model" = t."model" AND s."point_id" = t."point_id");

INSERT INTO pr_curve ("model", "point_id", "precision", "recall")
SELECT DISTINCT ON ("model", "point_id") "model", "point_id", "precision", "recall"
FROM staging_pr_curve
ORDER BY "model", "point_id"
ON CONFLICT ("model", "point_id")
DO UPDATE SET
    "precision" = EXCLUDED."precision",
    "recall" = EXCLUDED."recall";

-- 7. feature_importance
DELETE FROM feature_importance t
WHERE NOT EXISTS (SELECT 1 FROM staging_feature_importance s WHERE s."model" = t."model" AND s."feature" = t."feature");

INSERT INTO feature_importance ("model", "feature", "importance")
SELECT DISTINCT ON ("model", "feature") "model", "feature", "importance"
FROM staging_feature_importance
ORDER BY "model", "feature"
ON CONFLICT ("model", "feature")
DO UPDATE SET
    "importance" = EXCLUDED."importance";

-- 8. data_quality
DELETE FROM data_quality t
WHERE NOT EXISTS (SELECT 1 FROM staging_data_quality s WHERE s."pemeriksaan" = t."pemeriksaan");

INSERT INTO data_quality ("pemeriksaan", "hasil", "status")
SELECT DISTINCT ON ("pemeriksaan") "pemeriksaan", "hasil", "status"
FROM staging_data_quality
ORDER BY "pemeriksaan"
ON CONFLICT ("pemeriksaan")
DO UPDATE SET
    "hasil" = EXCLUDED."hasil",
    "status" = EXCLUDED."status";

-- 9. eda_by_type
DELETE FROM eda_by_type t
WHERE NOT EXISTS (SELECT 1 FROM staging_eda_by_type s WHERE s."type" = t."type");

INSERT INTO eda_by_type ("type", "n_tx", "n_fraud", "total_amount", "fraud_amount", "median_amount", "fraud_rate")
SELECT DISTINCT ON ("type") "type", "n_tx", "n_fraud", "total_amount", "fraud_amount", "median_amount", "fraud_rate"
FROM staging_eda_by_type
ORDER BY "type"
ON CONFLICT ("type")
DO UPDATE SET
    "n_tx" = EXCLUDED."n_tx",
    "n_fraud" = EXCLUDED."n_fraud",
    "total_amount" = EXCLUDED."total_amount",
    "fraud_amount" = EXCLUDED."fraud_amount",
    "median_amount" = EXCLUDED."median_amount",
    "fraud_rate" = EXCLUDED."fraud_rate";

-- 10. eda_amount_bins
DELETE FROM eda_amount_bins t
WHERE NOT EXISTS (SELECT 1 FROM staging_eda_amount_bins s WHERE s."bin" = t."bin" AND s."is_fraud" = t."is_fraud");

INSERT INTO eda_amount_bins ("bin", "is_fraud", "n_tx")
SELECT DISTINCT ON ("bin", "is_fraud") "bin", "is_fraud", "n_tx"
FROM staging_eda_amount_bins
ORDER BY "bin", "is_fraud"
ON CONFLICT ("bin", "is_fraud")
DO UPDATE SET
    "n_tx" = EXCLUDED."n_tx";

-- 11. eda_amount_stats
DELETE FROM eda_amount_stats t
WHERE NOT EXISTS (SELECT 1 FROM staging_eda_amount_stats s WHERE s."is_fraud" = t."is_fraud");

INSERT INTO eda_amount_stats ("is_fraud", "n", "mean_amount", "median_amount", "p90_amount", "max_amount")
SELECT DISTINCT ON ("is_fraud") "is_fraud", "n", "mean_amount", "median_amount", "p90_amount", "max_amount"
FROM staging_eda_amount_stats
ORDER BY "is_fraud"
ON CONFLICT ("is_fraud")
DO UPDATE SET
    "n" = EXCLUDED."n",
    "mean_amount" = EXCLUDED."mean_amount",
    "median_amount" = EXCLUDED."median_amount",
    "p90_amount" = EXCLUDED."p90_amount",
    "max_amount" = EXCLUDED."max_amount";

-- 12. eda_by_hour
DELETE FROM eda_by_hour t
WHERE NOT EXISTS (SELECT 1 FROM staging_eda_by_hour s WHERE s."hour_of_day" = t."hour_of_day");

INSERT INTO eda_by_hour ("hour_of_day", "n_tx", "n_fraud", "fraud_rate")
SELECT DISTINCT ON ("hour_of_day") "hour_of_day", "n_tx", "n_fraud", "fraud_rate"
FROM staging_eda_by_hour
ORDER BY "hour_of_day"
ON CONFLICT ("hour_of_day")
DO UPDATE SET
    "n_tx" = EXCLUDED."n_tx",
    "n_fraud" = EXCLUDED."n_fraud",
    "fraud_rate" = EXCLUDED."fraud_rate";

-- 13. eda_flagged
DELETE FROM eda_flagged t
WHERE NOT EXISTS (SELECT 1 FROM staging_eda_flagged s WHERE s."is_fraud" = t."is_fraud" AND s."is_flagged_fraud" = t."is_flagged_fraud");

INSERT INTO eda_flagged ("is_fraud", "is_flagged_fraud", "n_tx")
SELECT DISTINCT ON ("is_fraud", "is_flagged_fraud") "is_fraud", "is_flagged_fraud", "n_tx"
FROM staging_eda_flagged
ORDER BY "is_fraud", "is_flagged_fraud"
ON CONFLICT ("is_fraud", "is_flagged_fraud")
DO UPDATE SET
    "n_tx" = EXCLUDED."n_tx";

-- 14. eda_dest_new
DELETE FROM eda_dest_new t
WHERE NOT EXISTS (SELECT 1 FROM staging_eda_dest_new s WHERE s."dest_is_new" = t."dest_is_new" AND s."is_fraud" = t."is_fraud");

INSERT INTO eda_dest_new ("dest_is_new", "is_fraud", "n_tx")
SELECT DISTINCT ON ("dest_is_new", "is_fraud") "dest_is_new", "is_fraud", "n_tx"
FROM staging_eda_dest_new
ORDER BY "dest_is_new", "is_fraud"
ON CONFLICT ("dest_is_new", "is_fraud")
DO UPDATE SET
    "n_tx" = EXCLUDED."n_tx";