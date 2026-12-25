-- ==============================================================================
-- CEK HASIL PIPELINE (jalankan setelah 6 task DAG hijau)
-- ==============================================================================
-- CMD        : docker exec -i fp-target-postgres psql -U de_user -d fraud_warehouse < sql\cek_hasil.sql
-- PowerShell : Get-Content sql\cek_hasil.sql | docker exec -i fp-target-postgres psql -U de_user -d fraud_warehouse

\echo '== 1. Jumlah baris tiap tabel utama =='
SELECT 'trx_scored' AS tabel, COUNT(*) AS jumlah_baris FROM trx_scored
UNION ALL SELECT 'v_fraud_alert', COUNT(*) FROM v_fraud_alert
UNION ALL SELECT 'hourly_summary', COUNT(*) FROM hourly_summary
UNION ALL SELECT 'model_metrics', COUNT(*) FROM model_metrics;

\echo '== 2. Kualitas data =='
SELECT * FROM data_quality;

\echo '== 3. Perbandingan model (data uji, step 301-400) =='
SELECT model,
       ROUND(pr_auc::numeric, 3)    AS pr_auc,
       ROUND(roc_auc::numeric, 3)   AS roc_auc,
       ROUND(recall::numeric, 3)    AS recall,
       ROUND(precision::numeric, 3) AS precision,
       ROUND(threshold::numeric, 3) AS threshold,
       tp                           AS fraud_tertangkap,
       fp                           AS alarm_palsu,
       is_best
FROM model_metrics
ORDER BY pr_auc DESC;

\echo '== 4. Jumlah transaksi per tingkat risiko =='
SELECT * FROM v_risk_summary;

\echo '== 5. 10 transaksi dengan skor fraud tertinggi =='
SELECT step, type, amount, name_dest,
       ROUND(fraud_prob::numeric, 3) AS skor, risk_label, is_fraud
FROM v_fraud_alert
LIMIT 10;
