# CSV104 parity in the existing private screener repository

Independent backtest-only workflow. No change to the daily screener, schedules, or its upload gateway.

Reuse the existing converter from backtest-bulk; use the current V33 release and five data lanes, with 40 shards and up to 20 simultaneous hosted runners. The preflight checks backtest-authorized Drive credentials and source inventory before conversion. Backtest-scoped rclone secret BACKTEST_DRIVE_CONFIG is preferred; existing SCREENER_DRIVE_RCLONE_CONFIG is an optional fallback only if it authorizes the historical source and staging folder. BACKTEST_DRIVE_CREDENTIALS plus BACKTEST_PARITY_CONFIG are the direct API alternative. The daily OIDC gateway is not a general Drive read/write API. No connector tokens or data are stored in GitHub.

Verified connector checkpoints are adopted only after checking source ID, MD5, modification time, output ID, size and MD5. Existing uncheckpointed staged CSV bytes are read and typed-validated; do not overwrite conflicts. The one validated CSV with a .bin suffix is renamed only after matching the saved receipt. The final report reconciles all 1095 CSVs and corresponding 104 field Parquet source partitions. No original files are modified. No strategy run.

Resume the same workflow if a job fails. Never publish/use staging as the verified release until final reconciliation succeeds.
