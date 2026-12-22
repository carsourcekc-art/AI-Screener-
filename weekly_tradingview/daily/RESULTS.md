# Validation

Automated unit tests cover CSV and Parquet equality, append and replay protection, month changes, calendar cutoff, source exclusion and fallback, cross month news, catalyst lookahead, GitHub readback and recovery. Each production run executes these tests. Source and storage verification results are reported in the Actions log; the monthly release displays actual coverage and verified downloads. A four ticker source test is not a full universe run. Drive status is never inferred from a local conversion.
