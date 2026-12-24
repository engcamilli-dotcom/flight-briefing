# Flight weather relay

A Cloudflare Worker that fetches current METARs and TAFs from aviationweather.gov for the flight briefing app.
It answers `GET /wx?ids=OMAA,OPKC` and stores nothing.
