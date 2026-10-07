# Five-year price ranges

The CSV retains `All-Time High`, `From All-Time High %`, `All-Time Low`, and
`From All-Time Low %` for downstream compatibility. These columns now contain
rolling five-year daily price extremes ending on the snapshot session date;
they are no longer lifetime values. `All-Time High/Low Period` states the
window and the dates Yahoo history actually covered. `All-Time High Date` and
`All-Time Low Date` identify the observed extreme dates.

The collector requests a snapshot-anchored bounded five-year daily history,
with an exclusive end one day after the snapshot date and a 20-second timeout.
It uses a dedicated cache keyed by schema and exact snapshot date; it never
uses legacy lifetime cache values or prior-session values when the request
fails. Yahoo's daily
High/Low are requested without dividend adjustment and are split-adjusted;
current `Price` and the extremes therefore use the same post-split share scale.
The percent columns remain `(Price / range extreme - 1) * 100`. New listings
use the available history and state its shorter date span in the period field.
