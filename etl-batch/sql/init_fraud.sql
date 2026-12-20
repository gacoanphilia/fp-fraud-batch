-- =============================================================================
-- SKEMA DATA WAREHOUSE: PAYSIM FRAUD DETECTION (BATCH)
-- Database : fraud_warehouse
-- Dieksekusi otomatis saat container target-postgres PERTAMA KALI hidup,
-- dan dijalankan ulang oleh task 'create_warehouse_tables' di DAG (aman karena IF NOT EXISTS).
--
-- Alur pengisian (sama seperti ETS):
--   script Python/PySpark -> tabel staging_* (ditimpa tiap run)
--   -> sql/upsert_warehouse.sql -> tabel final di bawah ini (UPSERT berdasarkan PRIMARY KEY)
-- =============================================================================

-- Bersih-bersih sisa versi lama (forecast sudah tidak dipakai). Aman bila tabel/kolom tidak ada.
DROP TABLE IF EXISTS hourly_forecast;
DROP TABLE IF EXISTS staging_hourly_forecast;
DO $$ BEGIN
    IF to_regclass('model_metrics') IS NOT NULL THEN
        ALTER TABLE model_metrics DROP COLUMN IF EXISTS "mae",
                                  DROP COLUMN IF EXISTS "rmse",
                                  DROP COLUMN IF EXISTS "better_than_naive";
    END IF;
END $$;

-- 1. TABEL FAKTA: transaksi data uji (step 301-400) + skor fraud dari model terbaik
CREATE TABLE IF NOT EXISTS trx_scored (
    "tx_id"                  BIGINT NOT NULL,
    "step"                   INT,
    "hour_of_day"            INT,
    "type"                   VARCHAR(20),
    "amount"                 DOUBLE PRECISION,
    "name_orig"              VARCHAR(20),
    "name_dest"              VARCHAR(20),
    "dest_prior_count"       BIGINT,
    "dest_is_new"            INT,
    "is_flagged_fraud"       INT,
    "is_fraud"               INT,
    "fraud_prob"             DOUBLE PRECISION,
    "pred_fraud"             BIGINT,
    "risk_label"             VARCHAR(10),
    "model"                  VARCHAR(40),
    "prob_lr"                DOUBLE PRECISION,
    "prob_rf"                DOUBLE PRECISION,
    "prob_gbt"               DOUBLE PRECISION,
    PRIMARY KEY ("tx_id")
);

-- Kolom skor per model ditambahkan setelah versi awal: ALTER ini memastikan tabel lama ikut terisi kolomnya
ALTER TABLE trx_scored ADD COLUMN IF NOT EXISTS "prob_lr"  DOUBLE PRECISION,
                       ADD COLUMN IF NOT EXISTS "prob_rf"  DOUBLE PRECISION,
                       ADD COLUMN IF NOT EXISTS "prob_gbt" DOUBLE PRECISION;

-- 2. TABEL FAKTA: ringkasan per jam (seluruh 743 step)
CREATE TABLE IF NOT EXISTS hourly_summary (
    "step"                   INT NOT NULL,
    "n_tx"                   BIGINT,
    "n_fraud"                BIGINT,
    "total_amount"           DOUBLE PRECISION,
    "n_transfer_cashout"     BIGINT,
    "hour_of_day"            INT,
    "day"                    INT,
    PRIMARY KEY ("step")
);

-- 3. METRIK MODEL KLASIFIKASI (PR-AUC, recall, precision, dll.)
CREATE TABLE IF NOT EXISTS model_metrics (
    "task"                   VARCHAR(20) NOT NULL,
    "model"                  VARCHAR(40) NOT NULL,
    "pr_auc"                 DOUBLE PRECISION,
    "roc_auc"                DOUBLE PRECISION,
    "threshold"              DOUBLE PRECISION,
    "valid_pr_auc"           DOUBLE PRECISION,
    "tp"                     BIGINT,
    "fp"                     BIGINT,
    "fn"                     BIGINT,
    "tn"                     BIGINT,
    "precision"              DOUBLE PRECISION,
    "recall"                 DOUBLE PRECISION,
    "f1"                     DOUBLE PRECISION,
    "n_test"                 BIGINT,
    "fraud_test"             BIGINT,
    "train_seconds"          DOUBLE PRECISION,
    "feature_set"            TEXT,
    "is_best"                BOOLEAN,
    PRIMARY KEY ("task", "model")
);

-- 4. DETAIL EVALUASI: confusion matrix per model
CREATE TABLE IF NOT EXISTS confusion_matrix (
    "model"                  VARCHAR(40) NOT NULL,
    "actual"                 VARCHAR(10) NOT NULL,
    "predicted"              VARCHAR(10) NOT NULL,
    "n"                      BIGINT,
    PRIMARY KEY ("model", "actual", "predicted")
);

-- 5. DETAIL EVALUASI: precision/recall pada berbagai threshold (untuk analisis pemilihan threshold)
CREATE TABLE IF NOT EXISTS threshold_table (
    "model"                  VARCHAR(40) NOT NULL,
    "threshold"              NUMERIC(6, 3) NOT NULL,
    "tp"                     BIGINT,
    "fp"                     BIGINT,
    "fn"                     BIGINT,
    "tn"                     BIGINT,
    "precision"              DOUBLE PRECISION,
    "recall"                 DOUBLE PRECISION,
    "f1"                     DOUBLE PRECISION,
    PRIMARY KEY ("model", "threshold")
);

-- 6. DETAIL EVALUASI: titik-titik kurva precision-recall
CREATE TABLE IF NOT EXISTS pr_curve (
    "model"                  VARCHAR(40) NOT NULL,
    "point_id"               BIGINT NOT NULL,
    "precision"              DOUBLE PRECISION,
    "recall"                 DOUBLE PRECISION,
    PRIMARY KEY ("model", "point_id")
);

-- 7. DETAIL EVALUASI: kepentingan fitur per model
CREATE TABLE IF NOT EXISTS feature_importance (
    "model"                  VARCHAR(40) NOT NULL,
    "feature"                VARCHAR(60) NOT NULL,
    "importance"             DOUBLE PRECISION,
    PRIMARY KEY ("model", "feature")
);

-- 8. HASIL VALIDASI DATA (PySpark)
CREATE TABLE IF NOT EXISTS data_quality (
    "pemeriksaan"            VARCHAR(80) NOT NULL,
    "hasil"                  VARCHAR(40),
    "status"                 VARCHAR(20),
    PRIMARY KEY ("pemeriksaan")
);

-- 9. EDA: ringkasan per jenis transaksi
CREATE TABLE IF NOT EXISTS eda_by_type (
    "type"                   VARCHAR(20) NOT NULL,
    "n_tx"                   BIGINT,
    "n_fraud"                BIGINT,
    "total_amount"           DOUBLE PRECISION,
    "fraud_amount"           DOUBLE PRECISION,
    "median_amount"          DOUBLE PRECISION,
    "fraud_rate"             DOUBLE PRECISION,
    PRIMARY KEY ("type")
);

-- 10. EDA: distribusi nominal (bin log10) fraud vs normal
CREATE TABLE IF NOT EXISTS eda_amount_bins (
    "bin"                    DOUBLE PRECISION NOT NULL,
    "is_fraud"               INT NOT NULL,
    "n_tx"                   BIGINT,
    PRIMARY KEY ("bin", "is_fraud")
);

-- 11. EDA: statistik nominal fraud vs normal
CREATE TABLE IF NOT EXISTS eda_amount_stats (
    "is_fraud"               INT NOT NULL,
    "n"                      BIGINT,
    "mean_amount"            DOUBLE PRECISION,
    "median_amount"          DOUBLE PRECISION,
    "p90_amount"             DOUBLE PRECISION,
    "max_amount"             DOUBLE PRECISION,
    PRIMARY KEY ("is_fraud")
);

-- 12. EDA: pola jam dalam hari
CREATE TABLE IF NOT EXISTS eda_by_hour (
    "hour_of_day"            INT NOT NULL,
    "n_tx"                   BIGINT,
    "n_fraud"                BIGINT,
    "fraud_rate"             DOUBLE PRECISION,
    PRIMARY KEY ("hour_of_day")
);

-- 13. EDA: perbandingan aturan lama isFlaggedFraud dengan label asli
CREATE TABLE IF NOT EXISTS eda_flagged (
    "is_fraud"               INT NOT NULL,
    "is_flagged_fraud"       INT NOT NULL,
    "n_tx"                   BIGINT,
    PRIMARY KEY ("is_fraud", "is_flagged_fraud")
);

-- 14. EDA: transaksi ke akun tujuan baru (fitur window function)
CREATE TABLE IF NOT EXISTS eda_dest_new (
    "dest_is_new"            INT NOT NULL,
    "is_fraud"               INT NOT NULL,
    "n_tx"                   BIGINT,
    PRIMARY KEY ("dest_is_new", "is_fraud")
);

-- =============================================================================
-- VIEW siap pakai (daftar alert & ringkasan risiko)
-- =============================================================================

-- Transaksi yang diprediksi fraud oleh model terbaik, urut skor tertinggi
CREATE OR REPLACE VIEW v_fraud_alert AS
SELECT tx_id, step, hour_of_day, type, amount, name_orig, name_dest,
       dest_prior_count, fraud_prob, risk_label, is_fraud, model
FROM trx_scored
WHERE pred_fraud = 1
ORDER BY fraud_prob DESC;

-- Ringkasan jumlah transaksi per tingkat risiko
CREATE OR REPLACE VIEW v_risk_summary AS
SELECT risk_label,
       COUNT(*)                         AS n_tx,
       SUM(is_fraud)                    AS n_fraud,
       ROUND(AVG(fraud_prob)::numeric, 4) AS avg_prob
FROM trx_scored
GROUP BY risk_label;

-- Indeks untuk mempercepat filter per tingkat risiko
CREATE INDEX IF NOT EXISTS idx_trx_scored_risk ON trx_scored (risk_label, fraud_prob DESC);