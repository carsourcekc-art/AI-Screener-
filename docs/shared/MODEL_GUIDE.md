# Model guide
Updated: 2026-10-23

This is a starting rule for choosing a model. A folder can recommend a model; it cannot switch the model chosen for every future ChatGPT chat.

| Work | Starting choice | Escalate when |
|---|---|---|
| File a short note, format a table, extract clear metadata | Luna, low reasoning | Evidence is inconsistent or the note changes a decision |
| Compare repository records, reconcile run results, review code or implement a multi-file change | GPT-6.1 Sol, medium reasoning | The result is ambiguous, conflicts across sources, or needs unusually deep analysis |
| High-ambiguity research or a decision that depends on several conflicting evidence sources | Astra, medium/high reasoning | Use only when the lower-cost pass cannot resolve it |

For routine recordkeeping, do not start extra agents. Agent work can add token use. If delegating is useful, assign Luna to a narrow scan or filing task and Sol to a difficult review, then ask for a short result with evidence paths.

This is a recommendation, not a measured guarantee for this screener. Compare the same inputs when model quality is uncertain, then keep the least expensive setting that meets the quality bar. Model availability and cost can vary by product and plan.
