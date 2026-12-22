# Flight briefing

A web app for the iPhone Home Screen. It shows one flight's briefing and works without internet.

- `site/`: the app. It contains no flight data and no company data.
- `relay/build_wx.py`: collects worldwide METARs and TAFs from aviationweather.gov.
- `.github/workflows/site.yml`: publishes the app with fresh weather about every 30 minutes.
- `tools/build_app.py`: rebuilds the generated pages from the briefing page template.

Flights are loaded on the phone from a flight file and stay there. Never commit a flight plan or a flight file.
For cross-checking only. Not an approved source of flight information.
