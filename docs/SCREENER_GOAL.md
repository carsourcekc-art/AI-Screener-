# Daily screener goal

One independently runnable daily CSV with the supplied Finviz schema, Nasdaq OR NYSE, USA issuers, all sectors. No strategy selection, scoring, archive collection or historical backtest prerequisite. Existing code, accepted definitions, frozen strategies and snapshots remain preserved.

Reference: 334 unique stocks, 72 exact ordered columns; sha256 558303142d61d48ec17726ab227597f77ccc149ca9e448243b47da959c2a6770. Original bytes saved at docs/reference/1013Smuni.csv. Export time/session UNVERIFIED. Article dates do not establish price date. Reference schema/units saved in docs/reference/finviz_reference.json.

Raw reference URL:
https://elite.finviz.com/screener?v=150&f=cap_0.1to10%2Cexch_nasd%7Cnyse%2Cgeo_usa%2Csh_avgvol_o100%2Csh_float_7.5to140x%2Csh_price_o2%2Csh_relvol_0.7to%2Cta_perf_4wup%2Cta_perf2_-5to-1w&ft=3&o=perf1w&c=0%2C1%2C2%2C3%2C4%2C6%2C16%2C77%2C17%2C23%2C22%2C82%2C127%2C128%2C145%2C25%2C85%2C26%2C27%2C28%2C29%2C30%2C31%2C84%2C35%2C36%2C37%2C38%2C39%2C40%2C41%2C99%2C42%2C43%2C44%2C45%2C47%2C46%2C48%2C49%2C50%2C51%2C52%2C53%2C54%2C55%2C56%2C57%2C58%2C125%2C126%2C59%2C68%2C60%2C61%2C62%2C63%2C64%2C67%2C89%2C81%2C86%2C87%2C88%2C65%2C66%2C71%2C72%2C141%2C135%2C137%2C150&preset=s151532932

Final rules: cap 100M–10B inclusive; average volume >100k; float 7.5M–140M inclusive and REQUIRED; price >2; RVOL >=0.7; monthly performance >0; weekly performance >-5; ascending weekly sort. These are the prompt and existing implementation definitions. Exact Finviz custom URL boundary semantics and monthly period equivalence still need vendor confirmation; preserve raw URL rather than guess.

Output: exact 72 reference headers/order; missing cells empty; reference units. Source-specific estimates, five-year ranges versus requested all-time ranges and unsupported Daily Digest equivalence must be clearly recorded and not silently renamed. Useful extra fields in extended sidecar. News/insider limits remain explicit.

Conflict resolved: older stable-list/research/archive plans are superseded. Missing float cannot pass compact mode. config/compact.json owns compact settings; existing config/system.json untouched.

Authoritative state: SCREENER_STATE.json, SCREENER_FIELD_STATUS.csv, SCREENER_SOURCE_STATUS.csv, append-only SCREENER_PROGRESS.jsonl. Old reports retain accepted accuracy evidence.
