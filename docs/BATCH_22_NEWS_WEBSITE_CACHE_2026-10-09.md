# Batch 22: reuse existing company website inputs for news recovery

The new issuer-RSS fallback needs an observed company website. Older seven-day fundamental cache records do not contain that newly retained field, even when the collector subsequently makes its existing selected-company Yahoo enrichment request.

The selected enrichment request now retains `Company Website Enriched` from the same `get_info()` result already being used. Missing issuer-news recovery checks that selected-company cache when its initial fundamental record has no usable website. It performs no new information request and adds no ticker-to-domain routing, AI calls or changes to strategy fields. Existing public URL, issuer identity, publication date and request-budget checks remain unchanged.

Two actual-function tests confirm the cached fallback is passed to the source helper and that selected enrichment calls `get_info()` exactly once while retaining its website result. The earlier live corporate-website discovery evidence remains in batch17; this batch does not repeat those requests or claim new output coverage. Records that never returned a company website still remain unavailable for issuer discovery.
