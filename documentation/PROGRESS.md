# Riego Progress Log

## Project Summary
- **Project:** Riego — AI-Powered Smart Irrigation System for Smallholder Farmers
- **Developer:** G Sathvik
- **Internship:** Infosys Springboard (8 Weeks)
- **Current Milestone:** Week 1–2 — Field Registration API and Sensor Data Ingestion (Backend)

---

## Session 2: Week 1 — Responsive Layout Update (Phone, Tablet, Desktop)

### Problem Addressed
The initial home dashboard was mobile-first but rendered as a narrow, constrained 512px column on tablets and laptops, leaving large empty margins. The layout has now been updated to responsively adapt across phone, tablet, and desktop viewports using Tailwind breakpoints while keeping mobile as the primary reference design.

### What Was Built & Changed

1. **Responsive App Shell (`riego/app/layout.tsx`)**:
   - **Phone (<640px)**: Retains the exact mobile single-column layout with sticky TopBar, bottom navigation bar, and padding (`pb-28`) for navigation clearance.
   - **Tablet (640px to 1023px)**: Expands content to full width with comfortable padding (`sm:px-6 md:px-8`), eliminating the narrow column while keeping the bottom navigation bar active.
   - **Desktop ($\ge$1024px)**: Replaces the bottom navigation with a fixed left sidebar (`w-64`). Content area is offset by `lg:pl-64` with a maximum width of ~1200px (`max-w-6xl mx-auto`) and zero horizontal scrolling (`overflow-x-hidden`).

2. **Desktop Sidebar Navigation (`riego/components/Sidebar.tsx`)**:
   - Fixed left sidebar visible only on desktop (`hidden lg:flex`).
   - Displays Riego branding header and farmer profile badge at the bottom.
   - 4 large navigation items (`Home`, `Plan`, `Fields`, `Alerts`) with icons, labels, and active tab highlighting via Next.js `usePathname()`.
   - All touch/click targets meet accessibility requirements ($\ge 56\text{px}$).

3. **Responsive TopBar (`riego/components/TopBar.tsx`)**:
   - Spans the content area at every breakpoint.
   - On desktop ($\ge$1024px), displays full language names (`English`, `हिन्दी`, `ಕನ್ನಡ`) and adds a visible `"Help"` text label next to the `?` button.
   - On mobile/tablet, retains the compact `EN | हिं | ಕ` switcher and profile circle.

4. **Responsive Dashboard Grid (`riego/app/page.tsx`)**:
   - **Advice & Weather Row**:
     - Phone & Tablet: Stacked vertically full-width.
     - Desktop ($\ge$1024px): Side-by-side in a 12-column row (`AdviceCard` takes 7 cols, `WeatherStrip` takes 5 cols).
   - **Field Cards Grid**:
     - Phone (<640px): 1-column list.
     - Tablet (640px to 1023px): 2-column grid (`sm:grid-cols-2 gap-4`).
     - Desktop ($\ge$1024px): 3-column grid (`lg:grid-cols-3 gap-6`).

5. **Component Scaling & Placeholder Shells**:
   - `AdviceCard.tsx`: Scaled typography (`text-xl sm:text-2xl lg:text-3xl`), optimal watering window hint on larger screens, and balanced button sizes.
   - `WeatherStrip.tsx`: Adapts from a horizontal strip on mobile to a telemetry card on desktop matching the row height.
   - `FieldCard.tsx`: Preserves triple cue status (Color + Icon + Word: Good / Okay / Dry) with equal card heights in 2-column and 3-column grids.
   - `plan/page.tsx`, `fields/page.tsx`, `alerts/page.tsx`: Share the responsive shell (sidebar on desktop, bottom nav on tablet/mobile).

---

### Verification
- `npm run build`: Successfully built all pages with 0 errors. All routes (`/`, `/plan`, `/fields`, `/alerts`) prerendered statically.
- `npm run dev`: Development server running cleanly on `http://localhost:3000`.
- Verified layout responsiveness across 390px (Phone), 768px (Tablet), 1024px (Desktop), and 1440px (Wide screen) with zero horizontal overflow.

---

## Session 3: Week 1 — Field Registration Form UI (/fields/new)

### Problem Addressed
Implemented the multi-step field registration form specified in SRS Section 4.4 to let farmers register new plots, select crops and soil characteristics, and attach IoT sensor device IDs without backend dependencies.

### What Was Built & Changed

1. **Fields Page & Route Creation (`riego/app/fields/page.tsx`, `riego/app/fields/new/page.tsx`)**:
   - Added an accessible "Add Field" action button ($\ge 56\text{px}$) on the Fields page and shortcut card.
   - Created `/fields/new` route centered with max width ~600px, responsive across mobile, tablet, and desktop viewports.

2. **Multi-Step Form Component (`riego/components/FieldRegistrationForm.tsx`)**:
   - **Progress Indicator**: Step 1 to 5 counter, active step title, percentage completion, progress bar, and clickable completed step pills.
   - **Screen 1 (Field Basics)**: Auto-generated read-only Field ID, optional nickname, location picker (GPS or Map Pin), area size number input, and unit cards (Acres/Guntas).
   - **Screen 2 (Crop)**: Tap-friendly option cards for regional crops (Wheat, Rice, Tomato, Maize, Cotton, Mustard, Sugarcane, Potato) and sowing date picker paired with a "Not sown yet" toggle.
   - **Screen 3 (Soil & Water)**: Option cards with descriptive hints for Soil type (Sandy, Loamy, Clay), Water source (Borewell, Canal, Tank, Rain-fed), Irrigation method (Drip, Sprinkler, Flood), and optional Pump flow rate with an "I don't know" button.
   - **Screen 4 (Sensor Device)**: "Yes, installed" vs. "Not yet" toggle cards. Conditional Device ID input with visual QR scan button, and reassurance note when sensor is deferred.
   - **Screen 5 (Review & Save)**: Grouped summary cards with "Edit" buttons linking back to each step, automatic growth stage calculation from sowing date, in-memory saving via `addSampleField()`, and celebratory success screen.
   - **Validation & Accessibility**: Strict field validation on each step with plain error alerts; all touch targets $\ge 56\text{px}$; color is always paired with icons and text.

3. **Data Types & Sample Option Lists (`riego/lib/types.ts`, `riego/lib/sampleData.ts`, `riego/lib/api.ts`)**:
   - Added `FieldFormData` and `FormOption` interfaces.
   - Centralized all option lists (`cropOptions`, `soilTypeOptions`, `waterSourceOptions`, `irrigationMethodOptions`, `areaUnitOptions`) in `sampleData.ts`.
   - Added in-memory mutation helpers (`addSampleField`, `createField`) so saved fields appear in `getFields()`.

---

### Verification
- `npm run build`: Successfully built all pages with 0 errors (`/`, `/plan`, `/fields`, `/fields/new`, `/alerts`).
- Validated all 5 steps with required input checks, backward/forward navigation, edit shortcuts, and memory persistence.

---

## Session 4: Week 1 — TopBar & Dashboard Card Polish (Phone & Desktop Consistency)

### Problem Addressed
Refined the mobile top bar layout to include the Riego drop logo without overlapping at 360px and 390px widths, and unified the Advice and Weather cards so their content and styling remain clean and identical across phone and desktop viewports.

### What Was Built & Changed

1. **Mobile TopBar Layout (`riego/components/TopBar.tsx`)**:
   - Far left retains the farmer profile circle (`farmerInitial`).
   - Center displays the Riego logo (square emerald card with water drop `💧`, matching the desktop sidebar) directly before the "Riego" brand title.
   - Right maintains the accessible "?" help button and language switcher (`EN | हिं | ಕ`).
   - Compact spacing and padding ensures zero overlap on 360px and 390px viewports.

2. **AdviceCard Cleanup (`riego/components/AdviceCard.tsx`)**:
   - Removed desktop-only footer metadata ("AI recommendation updated 15m ago" and "Optimal window: 6:00 - 6:30 AM").
   - Card content and styling now match identically across phone and desktop.

3. **WeatherStrip Content & Wrapping Fix (`riego/components/WeatherStrip.tsx`)**:
   - Removed the "Farm Weather Telemetry" heading, "OpenWeather" label, and "Evaporation: Normal" footer.
   - Weather card now focuses solely on the three telemetry metrics: Temperature, Rain Forecast, and Humidity.
   - Added `whitespace-nowrap` to ensure "Rain: No" stays strictly on a single line.

---

### Verification
- `npm run build`: Successfully built all pages with 0 errors.
- Verified TopBar layout at 360px and 390px with comfortable spacing between left profile, center brand with logo, and right language/help controls.

---

### What's Next
- **Week 1–2: Sensor and Weather Ingestion (Module 1)**:
  - Setup FastAPI backend foundation.
  - Define data schemas for sensor telemetry (MQTT/REST) and weather forecasts (OpenWeatherMap).
  - Connect `riego/lib/api.ts` to backend endpoints.

---

## Session 5: Week 1–2 — Field Registration API and Sensor Data Ingestion (Backend)

### What Was Built & Changed

1. **Setup (`backend/`)**:
   - TimescaleDB running in Docker (`riego_db`, image `timescale/timescaledb:latest-pg16`, port 5432), with data persisted in a named Docker volume (`riego_data`).
   - FastAPI server entry point in `main.py`; secrets in `.env` (not committed).
   - `DATABASE_URL` uses the `postgresql+psycopg2://` driver scheme required by SQLAlchemy.

2. **Database (`models.py`)**:
   - `fields` table: stores all field metadata (location, crop, soil, irrigation, sensor flag, device ID, registration time).
   - `sensor_readings` converted to a TimescaleDB hypertable on the `time` column via `create_hypertable(..., if_not_exists => TRUE)` on startup — safe to run on every restart.

3. **Field API (`routers/fields.py`, `schemas.py`)**:
   - `POST /fields`: saves a new field; `farmer_id` is fixed to `"farmer_001"`; returns 409 if `device_id` is already in use.
   - `GET /fields`: lists all fields, newest first.
   - `GET /fields/{id}`: single field or 404.
   - Validation (Pydantic): `area_unit` ∈ {acres, guntas}, `soil_type` ∈ {Sandy, Loamy, Clay}, `water_source` ∈ {Borewell, Canal, Tank, Rain-fed}, `irrigation_method` ∈ {Drip, Sprinkler, Flood}, lat/lon bounds, area > 0, sowing date not in the future, `device_id` required when `has_sensor` is true.
   - `growth_stage` added to `FieldOut` (computed, not stored): Germination (0–14 days), Vegetative (15–45), Flowering (46–75), Maturity (76+), or "Not sown yet" — defined in `growth.py`.

4. **Sensor Ingestion (`routers/sensor_readings.py`, `models.py`)**:
   - `POST /sensor-readings`: accepts `device_id`, `raw_value`, optional `time`; looks up the field by `device_id` (404 if unknown); saves the reading with 201.
   - `GET /sensor-readings/{device_id}`: returns the latest 20 readings, newest first.

5. **Validation (`schemas.py`)**:
   - `raw_value` must be an integer in [0, 4095] (ESP32 12-bit ADC range).
   - `device_id` required and non-empty (spaces trimmed).
   - Timestamp (if supplied) must be within −7 days to +5 minutes of now.
   - Duplicate `(device_id, time)` returns 409 instead of a database crash; guarded both in the query and with `IntegrityError` rollback.

6. **Normalization (`normalize.py`, `calibration.py`)**:
   - `raw_to_moisture_percent()`: linear conversion from raw ADC to 0–100%, clamped and rounded to 1 decimal. Formula: `(DRY_RAW − raw) / (DRY_RAW − WET_RAW) × 100`.
   - Calibration placeholders in `calibration.py`: `DRY_RAW = 3500`, `WET_RAW = 1500` (to be replaced after real sensor calibration).
   - `to_utc()`: naive timestamps treated as UTC; timezone-aware timestamps converted to UTC before saving.
   - `moisture_percent` is stored with every reading and returned in the POST response.

7. **Missing Data Status (`routers/fields.py`)**:
   - `GET /fields/{id}/latest-reading`: returns `field_id`, `status`, `message`, `moisture_percent`, `time`, and `age_minutes`.
   - Four statuses: `no_sensor` (field has no sensor), `no_data` (sensor registered but no readings yet), `stale` (latest reading older than `STALE_AFTER_MINUTES = 15`), `ok`.
   - Reading fields are always `null` when there is no reading — no made-up values.

8. **Sensor Simulator (`fake_sensor.py`)**:
   - Simulates a capacitive moisture sensor: starts at raw ~2500, drifts up slowly (drying), with ~10% chance of a large drop (irrigation event).
   - CLI flags: `--device-id` (default `ESP32-001`), `--interval` (default 5s), `--url`, `--skip-chance` (0.0–1.0, simulates dropouts), `--stop-after` (auto-stop after N sent readings).
   - Prints timestamp, raw value, moisture %, and HTTP status each cycle. Fails gracefully if the server is down.

---

### Verification
- `GET /health` returned `{"status": "ok"}` immediately after server start.
- Registered a test field via `POST /fields` at `/docs`; confirmed 201 response and correct `growth_stage`.
- Duplicate `device_id` on a second field returned 409 as expected.
- Ran `fake_sensor.py` for 20 readings; all saved with correct `moisture_percent` values.
- `GET /sensor-readings/ESP32-001` returned 20 readings ordered newest first.
- `GET /fields/1/latest-reading` returned status `ok` during active simulation and `stale` after pausing.
- Duplicate timestamp injection via `/docs` returned 409 without crashing the server.
- Out-of-range `raw_value` (e.g. 5000) returned 422 with a plain error message.

---

## Session 6: Week 2 — Desktop Home Dashboard Redesign (Task 1)

### Problem Addressed
Mentor feedback noted that the mobile interface was working well, but the desktop dashboard had excessive empty space and needed better use of screen real estate.

### What Was Built & Changed

1. **Sample Data and Types (`lib/sampleData.ts`, `lib/types.ts`, `lib/api.ts`)**:
   - Added 7-day moisture history data points and `MOISTURE_TARGET` (40–70% range).
   - Added today's irrigation schedule (3 items with field name, duration, time, done status).
   - Expanded alerts data (4 items with severity, message, time label, recommended action, read state).
   - Added advice "best time" and "water amount" telemetry, calculated summary stats, and enriched field details (sensor status, last reading, next watering, sown date, area).

2. **Summary Tiles Row (Desktop only)**:
   - 4-tile header row showing average moisture with a 7-day sparkline, rain chance, active alerts count, and sensors online.
   - Each tile includes a single helper line and an explicit status word pill ("Low", "Rain-safe", "Check", "1 offline") alongside color cues.

3. **Home Layout (Desktop)**:
   - Greeting and date moved into the top navigation bar.
   - Advice card updated with best time and water amount telemetry glass pills.
   - Weather card and field cards upgraded with moisture progress bar, 7-day trend line, and a 2×3 details grid (Sensor, Stage, Last reading, Sown, Next watering, Area).
   - Tighter vertical rhythm and card gaps so the primary content fits comfortably within a 1440×900 viewport.

4. **Bottom Row (Desktop only)**:
   - Interactive 7-day moisture trend chart (`MoistureChart.tsx`) with shaded target band and distinct line styles (solid, dashed, dotted) so color is never the only signal.
   - Today's schedule preview (`SchedulePreview.tsx`) showing chronological irrigation events with link to `/plan`.
   - Recent alerts preview (`RecentAlerts.tsx`) showing the latest 2 alerts with stacked metadata and link to `/alerts`.

5. **Shared Style**:
   - Standardized on a strict 4-tier type scale (`text-4xl`, `text-xl`, `text-base`, `text-sm`), sentence-case labels (all uppercase letter-spaced labels removed), uniform `rounded-3xl` cards with `p-6` padding, `border-[#DCD6C0]`, `shadow-sm`, and 48px icon boxes.
   - Built reusable inline SVG line icons in `components/icons.tsx` (drop, cloud-rain, bell, signal, sun, thermometer, speaker, clock, tank, check, alert).

6. **Alerts Page (`app/alerts/page.tsx`)**:
   - Dedicated alerts screen with severity filter tabs and counts (All, Critical, Warning, Info).
   - 2-column responsive alert card grid with severity badges, plain-language recommended action boxes, bold unread borders, and empty state.

7. **Fixes**:
   - Removed decorative background bleed notch from the Advice card top right corner.
   - Fixed tablet 2-column field grid so odd last card spans both columns.
   - Fixed field card details grid with `whitespace-nowrap` to prevent text truncation.

8. **Phone and Tablet**:
   - Phone and tablet layouts remain unchanged, inheriting only the unified typography scale and card styling.

---

### Verification
- `npm run build` passed with 0 errors after each step; layouts checked at 390px, 768px, 1024px and 1440px.

---

### Known Gaps
- Alerts page still uses a few emoji icons (field icon, severity badges).
- Plan page and Fields page are still empty shells.
- All data is static sample data, not connected to the backend.
- Moisture chart has extra empty space above the lines (0–100% axis).

---

### What's Next
1. Farmer accounts, then signup, login and landing pages (fake OTP for now)
2. Weather API integration
3. Historical data storage (weather table, history endpoints)
4. Combine sensor and weather data
5. Add recommendations and irrigation log tables, then connect frontend to backend, plus manual reading entry screen
6. ML data set structure and fake data generator (lowest priority)

---

## Session 7: Week 2 (15 November 2026) — Task 2: Farmer Accounts, Signup, Login and Landing Page (Fake OTP)

### Backend
- Added `farmers` table and `Farmer` model. `fields.farmer_id` links to it (FK exists in the model only; existing tables were not recreated).
- `farmer_001` (Ramesh Kumar) is seeded on startup.
- Added endpoints: `POST /auth/signup`, `POST /auth/request-otp`, `POST /auth/verify-otp`, and `GET /auth/me`. Tested, all passing.
- OTP is fake (`123456`) and tokens are kept in memory. Both are placeholders for Twilio and JWT.

### Frontend
- Created route groups `(app)` and `(auth)`. The sidebar, top bar, and bottom nav appear only on app pages.
- Built `/welcome` landing page with full-screen photo, language switcher, and benefit rows.
- Built `/signup` (details, OTP, success) and `/login` (phone, OTP) using the shared `OtpInput` component.
- Created `Logo` component with the Riego logo, used on all pages.
- Added fake session in the browser. Logged-out visitors go to `/welcome`. Farmer name and initial are shown, with a Log out button on desktop and mobile.

### Not Connected Yet
- Signup and login screens do not call the backend. They use browser storage and the demo code `123456`.
- Language switchers are visual only.

### What's Next
- Task 3: Weather API integration.

---

## Session 8: Week 2 (15 November 2026) — Task 3: Weather API Integration

### Backend
- `backend/services/weather.py`: `get_current_weather` and `get_forecast` using OpenWeatherMap (free endpoints, metric units, 10 second timeout). Key is read from `backend/.env` (`OPENWEATHER_API_KEY`); `.env` is in `.gitignore`.
- Forecast is grouped into daily summaries (min/max temperature, average humidity, total rain, rain chance, `rain_expected`).
- `WeatherUnavailable` exception: the app never crashes when the weather API fails (FR-1.4, NFR-5).
- `backend/routers/weather.py`: `GET /weather/{field_id}` uses the field's latitude and longitude. Returns 404 for an unknown field and 503 with a plain message when weather is down.
- In-memory cache of 10 minutes per location to protect the free API limit.

### Verification
- Tested live: returned real current weather and a 5-day forecast for field 1 and the values matched the phone weather app.

### Not Done Yet
- Weather is not saved to the database (Task 4, weather history).
- Weather is not shown in the frontend yet (Task 6).
- Cache is in memory and is lost on restart.

### What's Next
- Task 4, historical data storage.

---

## Session 9: Week 2 (15 November 2026) — Task 4: Historical Data Storage

### Backend
- New `weather_readings` table (TimescaleDB hypertable, same pattern as `sensor_readings`): field, `recorded_at`, temperature, humidity, wind, rain in the last hour, `is_raining`, description. Index on field and time. Existing tables were not changed.
- `GET /weather/{field_id}` now saves a reading each time fresh weather is fetched. No duplicate is saved within 10 minutes (also after a restart). If saving fails, the farmer still gets the weather. Nothing is saved when the weather service is down.
- `GET /weather/{field_id}/history`: past weather for the last N hours (default 24, 1 to 720), oldest first, empty list when there is no data, 404 for an unknown field.
- `GET /sensor-readings/{field_id}/history`: same style for soil moisture readings (this endpoint did not exist before).
- All tested with temporary rows, which were deleted afterwards.

### Not Done Yet
- The 5-day forecast is not stored (it is still only in the 10-minute memory cache).
- Weather is only saved when someone opens the weather endpoint. No background job saves it automatically yet.
- No automatic deletion of old data.

### What's Next
- Task 5, combine sensor and weather data.

---

## Session 10: Week 2 (16 November 2026) — Task 5: Combine Sensor and Weather Data

### Backend
- `backend/services/conditions.py`: `get_field_conditions` gathers, for one field, the latest soil moisture (with status ok, stale, no_data or no_sensor), current weather, 5-day forecast, days since sowing, and a list of plain notes for anything missing or old. Moisture and weather work independently, so one failing never breaks the other (FR-1.4, NFR-5).
- Shared helpers so nothing is written twice: `services/sensor.py` (latest reading and stale rule) and `fetch_field_weather` in `services/weather.py` (10-minute cache and history saving). The weather and latest-reading endpoints behave exactly as before.
- `GET /fields/{field_id}/conditions` returns it all in one response. Always 200 for an existing field, 404 for an unknown one.
- Simple rules for now: moisture level dry (below 30), okay (30 to 59), good (60 and above), with the cut-offs as named constants; `rain_expected_soon` and `rain_total_mm_next_2_days` from today and tomorrow's forecast; a note when soil is dry but rain is expected.
- Tested with fake weather data and real fields; test rows were deleted.

### Not Done Yet
- The moisture cut-offs and rain rules are plain rules. The ML engine replaces them later.
- No watering advice is made yet.
- Frontend does not call this endpoint yet (Task 6).

### What's Next
- Task 6, connect the frontend to the backend, add the manual reading entry screen, and add the recommendations and irrigation-log tables just before it.

---

## Session 11: Week 2 (16 November 2026) — Task 6: Connect Frontend to Backend, Manual Reading Entry, Recommendations and Irrigation Log

### Backend
- New tables `recommendations` and `irrigation_log`, with endpoints `POST /recommendations`, `GET /fields/{field_id}/recommendations`, `POST /irrigation-log`, `GET /fields/{field_id}/irrigation-log`. A log entry linked to a recommendation marks it done.
- `POST /fields/{field_id}/manual-reading` saves a typed moisture value into `sensor_readings` as device `manual-<field_id>` (no table change). Manual readings count in latest reading, history and conditions, and conditions now has a source (sensor or manual).
- CORS allows only `http://localhost:3000` and `http://127.0.0.1:3000`.

### Frontend
- `lib/api.ts` connection layer with 10 second timeout and plain farmer-friendly errors; `ErrorNotice` and `LoadingCard` components.
- Fields page and the field registration form use the real backend (duplicate device ID shows a plain message).
- Dashboard uses real fields, weather strip, summary tiles and 7-day trends from sensor history; shows last saved data from the browser when the backend cannot be reached (NFR-3, NFR-5).
- Manual reading pop-up (bottom sheet on phone, centred on desktop) opened from each field card.
- Plan page Done button saves to the irrigation log and is remembered after reload.
- Field card fixes: device "null" now shows a dash, last reading shows the real age.

### Not Done Yet
- Login and signup still use the browser-only fake OTP and are not connected to the backend `/auth` endpoints.
- New fields use the fixed farmer `farmer_001` and a placeholder location (Use my current location is not real GPS).
- Advice card, schedule cards, recent alerts and the Active alerts tile are sample data until the ML engine and alert engine exist.
- No recommendations are created automatically yet.
- Weather history is saved only when someone opens a weather screen; no background job.

### What's Next
- Task 7, ML data set structure and fake data generator.

---

## Session 12: Weeks 3–4 (18 November 2026) — Task 7 (Part 1): ML Dataset Structure

### ML Engine & Dataset Specification
- `backend/ml/DATASET.md`: the dataset specification. One row is one field at one hour. 27 columns grouped by source (field registration, crop stage, soil moisture from sensor or manual reading, current weather, forecast, irrigation history). Each column has a type, unit, allowed range, source and meaning.
- Targets: `irrigate_now` (0 or 1) and `irrigation_duration_minutes`. Volume in litres can be worked out from duration and pump flow rate.
- Rules for missing values, data quality, and a warning about data leakage (only use information known at decision time).
- `backend/ml/example_rows.csv`: 8 made-up example rows, checked against the spec (column names, ranges and target consistency).

### Known Gaps Found
- The 5-day forecast is only kept in memory and is not saved, so past forecasts are not available for training.
- Growth stages are the same for all crops.
- Pump flow rate has no unit in the database (assumed litres per hour).
- Manual readings are told apart only by the device ID prefix `manual-`.
- Irrigation logs are not always linked to a recommendation, and farmers tap Done by hand, so labels can be noisy.

### Decision
- The mentor accepted synthetic data, so the training data will come from a fake data generator, not from public datasets.

### Not Done Yet
- The fake data generator (part 2 of Task 7).

### What's Next
- Weeks 3–4 list:
  1. Forecast snapshots and hourly collector.
  2. Crop-specific growth stages.
  3. Pump flow rate unit and horsepower on the form.
  4. Proper source column for manual readings.
  5. Noisy irrigation logs and labels.
  6. Fake data generator.
  7. Feature engineering.
  8. Train and evaluate Random Forest, Gradient Boosting and LSTM with MLflow.

---

## Session 13: Weeks 3–4 (18 November 2026) — Forecast Snapshots and Hourly Collector

### Backend
- New table `forecast_snapshots` (rain next 24h, rain chance, max temp, 5-day daily summary as JSON). Saved on each fresh weather fetch, with a 10-minute duplicate check in the database (works after restart). Endpoint `GET /weather/{field_id}/forecast-history`.
- `services/collector.py`: hourly background collector for all fields (60 min, 2 s pause between fields), started in `main.py` lifespan, cancels cleanly. One failing field never stops the others.

---

## Session 14: Weeks 3–4 (18 November 2026) — Crop-Specific Growth Stages

### Backend
- `growth.py` now has `CROP_GROWTH_STAGES` for the 8 crops (approximate values, mentor to confirm) and a default for unknown crops. Crop name ignores case and spaces. `FieldOut` passes the crop.

---

## Session 15: Weeks 3–4 (18 November 2026) — Pump Flow Rate Unit, Horsepower and Flow Source

### Backend & Frontend
- Flow rate unit is litres per hour. New columns `pump_hp` and `pump_flow_source` (typed, estimated_from_hp, default), added with a manual ALTER TABLE. `backend/pump.py` has `HP_TO_FLOW_LPH` and `DEFAULT_FLOW_LPH` 9000 (approximate).
- Field form Screen 3 has the litres-per-hour unit, horsepower cards and a hint; the Review screen shows the pump line. Tested by hand with 3 fields (ids 9, 10, 11), kept as sample data.

---

## Session 16: Weeks 3–4 (18 November 2026) — Source Column for Manual Readings

### Backend
- `sensor_readings.source` ("sensor" or "manual"), old rows backfilled. Code uses it, with the "manual-" prefix as fallback for old rows. Source added to both history outputs and to conditions.

---

## Session 17: Weeks 3–4 (18 November 2026) — Irrigation Log Labels and Detection

### Backend
- `irrigation_logs` got `event_source` (farmer_tap, manual_entry, sensor_detected) and `irrigated_at` (not in the future, at most 7 days old). The older source column is still there; use `event_source`.
- `services/irrigation_detection.py` finds moisture rises of at least 10 points within 60 minutes. `GET /fields/{field_id}/detected-irrigation` only returns the list; it does not write logs.

---

## Session 18: Weeks 3–4 (18 November 2026) — Fake Data Generator

### ML Engine
- `backend/ml/generate_data.py` writes a CSV that matches `DATASET.md` (27 columns). It uses a physics-based moisture model, weather, noise, sensor drift, missing readings and outages, and noisy labels. Fixed seed gives identical files. Output is git-ignored (`backend/ml/data/`).
- Bug fixed: `growth_stage` was shifted one stage because `growth.py` uses today's date. Now 0 of 115,200 rows disagree with `growth.py`.
- Default run (40 fields, 120 days): 115,200 rows, 3.78% irrigate_now = 1, 5.89% missing sensor moisture, average duration 42.4 minutes when irrigating.

### Known Gaps
- Only about 3.8% of rows are `irrigate_now = 1`; handle the imbalance when training.
- About 7.5% of rows are "Not sown yet"; filter or handle in feature engineering.
- Rain-fed fields can get a pump flow rate in the fake data.
- The growth-stage fix is a workaround; `get_growth_stage` could take an "as of" date.
- The hourly collector has no automatic deletion of old data.

### What's Next
1. Feature engineering
2. Train and evaluate Random Forest, Gradient Boosting and LSTM, tracked with MLflow
3. Schedule optimizer, FastAPI serving of recommendations

---

## Session 19: Weeks 3–4 (18–19 November 2026) — Feature Engineering

### ML Engine
- backend/ml/features.py turns synthetic_training.csv into train/val/test.csv, feature_columns.json (50 features) and imputation.json (training medians). Outputs are git-ignored.
- Drops "Not sown yet" rows. Adds hour, month, hour sin/cos, missing flags, is_manual_reading, heavy_rain_forecast, never_irrigated, pump_flow_missing, plus one-hot columns.
- Never irrigated: hours since irrigation = 999, minutes = 0 (fixed values, not medians).
- Split by field (about 70/15/15), so no field is in two splits. Fixed seed gives identical files.

---

## Session 20: Weeks 3–4 (18–19 November 2026) — Bigger and Better Fake Data

### ML Engine
- Default fields 40 -> 100 (test set has 14 fields).
- First models scored badly because soil rarely got dry (true irrigate share 0.8%, 81% of logged positives were flipped labels). Tuned evaporation, drainage and rain constants: soil moisture now 5-87%, true irrigate share 12.3%, logged 13.9%, flipped share 19%. Noise rates unchanged (8% and 3%).

---

## Session 21: Weeks 3–4 (18–19 November 2026) — Train and Compare Tabular Models (MLflow)

### ML Engine
- backend/ml/train_tabular.py: Random Forest and HistGradientBoosting for irrigate_now and duration, tracked in local MLflow (backend/ml/mlruns, experiment riego-irrigation). Threshold chosen on validation only. Best models saved in backend/ml/models (git-ignored).
- Classifier (test): best is HistGradientBoosting, F1 0.51, PR-AUC 0.54, ROC-AUC 0.82. Both baselines (always 0, moisture below 35) score about 0 F1.
- Duration (test, rows that need water): error about 12 min vs 33 min for the average baseline. Combined error on all rows about 4 min.
- Labels are noisy on purpose, so F1 around 0.5-0.6 is expected.

### Known Gaps
- Fake data covers only June-September but month is a feature. Fix: full-year data.
- Guntas vs acres: model uses acres; serving must convert (40 guntas = 1 acre).
- features.py works on files; serving needs a one-row version with the same columns, medians and threshold.
- Scores and threshold come from fake data only.
- Still open: fake login not connected to backend, fixed field location, no auth on sensor endpoints, manual ALTER TABLE changes (no migration tool), moisture cut-offs 30/60 differ from ML limits, rain-fed fields with pumps in fake data, no cleanup of old collector data, two source columns in irrigation_logs.
- Session 18 numbers (40 fields, 3.78%) are replaced by Session 20.

### What's Next
1. Full-year fake data, retrain
2. Schedule optimizer and FastAPI serving (with guntas conversion), then show in the app
3. Connect login to backend so each farmer sees own fields
4. LSTM, compare all three in MLflow

---

## Session 22: Weeks 3–4 (19 November 2026) — Full-year fake data (month fix)

### ML Engine
- Fake data was only June-September but month is a feature. Now 365 days from 2026-01-01, 100 fields, 876,000 rows. All 12 months appear in train, val and test. True irrigate share 12.06%, logged 13.75%, flipped labels 19.3% of logged positives. Winter months need water more often than monsoon months. This replaces the Session 20 numbers.
- Checked: overall soil moisture mean of 50% is from mixing crops (Mustard about 40%, Rice about 63%), not a bug.

---

## Session 23: Weeks 3–4 (19 November 2026) — moisture_gap feature and shared crop limits

### ML Engine
- backend/crop_targets.py holds the crop dry limits (approximate, mentor to confirm); generate_data.py imports it. Data hash unchanged.
- New feature moisture_gap = soil moisture minus the stage lower limit (51 features). Importance is now scored by F1.
- Best classifier HistGradientBoosting: threshold 0.77, test F1 0.665, PR-AUC 0.703, ROC-AUC 0.879. Duration error about 10 min on rows that need water (average baseline 40 min).

---

## Session 24: Weeks 3–4 (19 November 2026) — Serving step A (prediction)

### ML Engine
- backend/units.py converts guntas to acres (40 guntas = 1 acre). backend/ml/predict.py builds one live row, reuses features.py, scores with the saved models. GET /fields/{id}/prediction.
- Readings older than 6 hours return status stale_reading; no reading returns not_enough_data; unknown field returns 404.
- Time features use the UTC hour, same as training.
- Tested: dry soil with no rain gives irrigate; forecast rain of 5 mm or more gives no irrigation; Rice needs water at a moisture where Wheat does not.

---

## Session 25: Weeks 3–4 (19 November 2026) — Serving step B (schedule optimizer)

### ML Engine
- backend/ml/scheduler.py: slots at 6 AM and 6 PM IST, sessions up to 60 min (long ones split), 48 hour horizon, 10 minute gap between fields of one farmer (same pump assumption).
- Endpoints: GET /fields/{id}/recommendation, GET /plan/today, POST /fields/{id}/recommendation/generate (no duplicate within 6 hours).

### Known Gaps
- Rain of 5 mm or more always blocks irrigation, even for very dry soil. Ask the mentor about an override.
- Rain days return a 0 minute slot; the app must hide it. Skipped sessions are not rescheduled.
- Recommendations are only created when the generate endpoint is called; open ones never expire.
- Frontend advice card and Plan page still use sample data.
- Fake daily temperature peaks at 20:00 IST. Scores and threshold come from fake data only.
- Still open from Session 21: fake login not connected to backend, fixed field location, no auth on sensor endpoints, manual ALTER TABLE changes, moisture cut-offs 30/60 differ from ML limits, rain-fed fields with pumps in fake data, no cleanup of old collector data, two source columns in irrigation_logs.

### What's Next
1. Show real recommendations in the app (advice card, Plan page)
2. Create recommendations automatically (hourly collector)
3. Connect login to backend so each farmer sees own fields
4. LSTM, compare all three in MLflow

---

## Session 26: Weeks 3–4 (19 November 2026) — Real recommendations in the app

- Home advice card is now a slider with one advice per field (needs water, needs a soil reading, no watering needed, done for today). Arrows, dots, "1 of N" counter, swipe and keyboard.
- Plan page shows real time-slotted sessions grouped as Today and Tomorrow, times in IST, 0 minute slots hidden. Desktop schedule preview uses the same data.
- Done works per session (field plus start time), stored in the browser for 3 days, and still posts the irrigation log to the backend.
- Last saved plan shows with a "Last updated" line when the backend is unreachable.

---

## Session 27: Weeks 3–4 (19 November 2026) — Automatic recommendations

- services/auto_recommend.py (ensure_recommendation) is shared by the generate endpoint and the hourly collector. Creates one recommendation per field when watering is needed, no duplicate within 6 hours, expires an open one when watering is no longer needed or all its sessions are in the past, never touches done ones.
- A multi-session plan is saved as one row (first start time, total minutes).
- recommendation_id is returned on each slot in /plan/today and /fields/{id}/recommendation. POST /irrigation-log with a recommendation id marks it done; an unknown id gives 404.

### Known Gaps
- The Done button in the app does not send recommendation_id yet.
- Done on one session of a multi-session plan marks the whole recommendation done.
- After Done, the soil reading may stay dry for a while, so a new recommendation might be created again. Watch this; add a pause after a Done log if it repeats.
- Done state is stored per browser only.
- Still open: fake login not connected to backend, fixed field location, no auth on sensor endpoints, rain of 5 mm or more always blocks watering, manual ALTER TABLE changes, moisture cut-offs 30/60 differ from ML limits, rain-fed fields with pumps in fake data, no cleanup of old collector data, two source columns in irrigation_logs, alerts and active alerts tile still sample data.

### What's Next
1. Done button sends recommendation_id
2. Connect login to backend so each farmer sees own fields
3. Real location for new fields
4. Protect sensor endpoints
5. Rain override rule and cleanup batch, database setup script
6. LSTM, compare all three in MLflow
7. Weeks 5-6: alerts, language and voice

---

## Session 28: Weeks 3-4 (19 November 2026) - Real login and per-farmer data
- New table auth_tokens. Login and signup return a random token; only its SHA-256 hash is stored; tokens last 30 days and survive a server restart. Added POST /auth/logout. The OTP is still fake (123456).
- get_current_farmer reads the Bearer token (missing or bad token gives 401). All farmer-owned endpoints are protected; another farmer's field gives 404. POST /fields uses the logged-in farmer. /plan/today uses the token's farmer.
- Not protected: /health, /auth endpoints, POST /sensor-readings and GET /sensor-readings/{device_id}.
- Frontend: signup, login and logout call the backend. Token sent with every request. A 401 clears the session and goes to /login with a short message. If the backend is unreachable, the farmer stays logged in and sees saved data. All saved data in the browser is cleared on login and logout so farmers never see each other's data.
- /docs now has an Authorize button (HTTPBearer).

---

## Session 29: Weeks 3-4 (19-20 November 2026) - Real field locations
- services/geocode.py and routers/geo.py use the OpenWeatherMap Geo API (place search and reverse lookup, 1 hour cache). New PATCH /fields/{id}/location.
- Field form uses a LocationPicker: current location (GPS) or place search, with a "Near Hyderabad, Telangana" confirmation. The fake map placeholder and fixed coordinates are gone.
- Fields page has "Change location" on each card, shows the place name, and flags old placeholder locations as "Location not set". Tested: moving a field from Hyderabad to Vijayawada changes its weather.

---

## Session 30: Weeks 3-4 (20 November 2026) - Done button linked to recommendations
- Done now sends event_source farmer_tap, irrigated_at and recommendation_id. For a multi-session plan, recommendation_id is sent only with the last session, so the recommendation closes when the last session is done. If the backend answers 404 or 422 (for example it expired), Done retries without the id so it always works. The plan reloads after Done.

### Known Gaps
- Done state per session is stored in the browser only.
- Done on a multi-session plan closes the recommendation only at the last session.
- OTP is still fake; tokens are not removed when they expire.
- Sensor endpoints (POST /sensor-readings) still accept any device ID.
- Still open: rain of 5 mm or more always blocks watering, manual ALTER TABLE changes (no setup script), moisture cut-offs 30/60 differ from ML limits, rain-fed fields with pumps in fake data, no cleanup of old collector data, two source columns in irrigation_logs, alerts and active alerts tile still sample data, LSTM not done.

### What's Next
1. Protect sensor endpoints (registered devices only)
2. Rain override rule and cleanup batch
3. Database setup script
4. LSTM, compare all three models in MLflow
5. Weeks 5-6: alerts, language and voice, field detail page, reports, deployment






---

## Session 31: Weeks 3-4 (22-24 November 2026) - Stable plan and Done fixes
- Problem: the plan was recalculated from a fresh prediction on every call. After one irrigation log the model's inputs changed, so sessions changed or disappeared and Done flipped back.
- A saved pending recommendation now freezes the plan (slots_from_recommendation rebuilds the same sessions from the saved start time and total minutes, without calling the model). A done recommendation from the last 24 hours is shown only when no pending one exists (pending wins).
- Done lives in the backend: every slot in GET /plan/today and GET /fields/{id}/recommendation has done and done_at. Logs after the recommendation was created mark sessions done in order (log 1 = session 1). The recommendation closes when all sessions are done or when the last log is linked by recommendation_id. The frontend reads done from the backend; browser-only done records were removed.
- Duplicate taps: the same duration logged for the same field within 2 minutes returns the existing log.
- After a log, no new recommendation is created for 6 hours (PAUSE_AFTER_DONE_HOURS). A pending recommendation is not expired by a "not needed" prediction if a log was saved after it.

---

## Session 32: Weeks 3-4 (24 November 2026) - Save recommendation on demand
- Advice shown from a live prediction was never saved, so Done had nothing to link to. Now build_farmer_plan, GET /fields/{id}/recommendation and POST /fields/{id}/manual-reading call ensure_recommendation, so every plan the farmer sees is backed by a saved row. The manual reading always saves even if the recommendation step fails.
- Plan page: only the first not-done session of each field for today has a Done button; later sessions and all of tomorrow show "Scheduled".

### Known Gaps
- Done marks sessions by order, not by time, so a late or out-of-order tap marks the next session in line.
- A mistaken Done is not undone (an Undo could be added).
- GET /plan/today and GET /fields/{id}/recommendation can now write a recommendation row.
- Sensor endpoints (POST /sensor-readings) still accept any device ID.
- OTP is still fake; expired tokens are not removed.
- Still open: rain of 5 mm or more always blocks watering, manual ALTER TABLE changes (no setup script), moisture cut-offs 30/60 differ from ML limits, rain-fed fields with pumps in fake data, no cleanup of old collector data, two source columns in irrigation_logs, alerts and active alerts tile still sample data, LSTM not done.

### What's Next
1. Protect sensor endpoints (registered devices only)
2. Rain override rule and cleanup batch
3. Database setup script
4. LSTM, compare all three models in MLflow
5. Weeks 5-6: alerts, language and voice, field detail page, reports, deployment


---

## Session 33: Weeks 3-4 (25 November 2026) - Device key for sensors (backend)
- New column fields.device_key_hash (String 64, nullable), added with a manual ALTER TABLE. Only the SHA-256 hash of a key made with secrets.token_urlsafe(24) is stored; keys are compared with hmac.compare_digest.
- POST /fields returns device_key once when has_sensor is true. New POST /fields/{id}/device-key (owner only, needs has_sensor and device_id) makes or rotates a key and returns it once. GET endpoints never return it.
- POST /sensor-readings needs the X-Device-Key header. Unknown device, no key set, missing header and wrong key all give the same 401 "Device key missing or wrong". GET /sensor-readings/{device_id} needs the farmer token and is owner only (404 otherwise).
- fake_sensor.py has --device-key or RIEGO_DEVICE_KEY and never prints the key.
- Existing sensor fields get 401 until a key is made with POST /fields/{id}/device-key.
- Tested by hand: key shown once, right key 201, wrong or missing key 401, rotate makes the old key 401, key not found in terminal or logs.

---

## Session 34: Weeks 3-4 (25-26 November 2026) - Device key in the app (frontend)
- New SensorKeyPanel (key box that wraps at 360px, Copy key, one-time warning, "I saved it"). Shown after saving a sensor field and after "New sensor key" on a field card (with a confirm step).
- The key is kept in memory only. cache.ts strips device_key before saving to the browser. Hand-tested, including storage check.
- npm run lint shows 28 errors and 8 warnings, nearly all in older files (any types, setState inside effects, unused imports). The build passes. Cleanup is for later.

---

## Session 35: Weeks 3-4 (26 November 2026) - Rain override rule
- scheduler.py only. Rain under 5 mm: unchanged. Rain of 5 mm up to 20 mm and soil below the crop's dry limit (get_target_range): one short session (half the normal time, at most 20 minutes) with the advice "Soil is very dry. Rain may come, but water a little today." Not very dry, no moisture reading, or rain-fed: still blocked. HEAVY_RAIN_MM = 20: rain of 20 mm or more always blocks.
- Tested with made-up inputs (no database writes).

---

## Session 36: Weeks 3-4 (26 November 2026) - One moisture limit, generator pump fix
- conditions.py now uses each crop's limits from get_target_range for dry/okay/good, with its own 30/60 fallback for unknown crop or stage. The IDE also changed DEFAULT_TARGET_MOISTURE in crop_targets.py; this was reverted to 45/65 because the ML training uses it.
- generate_data.py: rain-fed fields no longer get a pump flow rate in the fake data (0 of 277; other fields about 91%). The generator was not rerun and nothing was retrained.
- Decisions: not deleting old collector data (the collector only writes weather_readings, about 570 small rows). Keeping both irrigation_logs source columns (source = farmer or auto, event_source = tap, manual or sensor detected). The test fields 87 to 89 may be deleted.

### Known Gaps
- For retraining: rain-fed fields still get irrigation labels in the fake data, and the generator label rule still uses the old "5 mm rain always blocks" rule.
- For an unknown crop or stage, conditions uses 30/60 but the scheduler uses 45/65.
- Lint: 28 errors and 8 warnings in older files.
- Manual ALTER TABLE changes (no setup script), done marks sessions by order with no Undo, OTP is fake, expired tokens are not removed, alerts page and Active alerts tile are sample data, LSTM not done.

### What's Next
1. Database setup script
2. Regenerate the fake data, retrain, and add the LSTM (compare all three in MLflow)
3. Weeks 5-6: alerts, language and voice, field detail page, reports, deployment

---

## Session 37: Weeks 3-4 (26 November 2026) - Database setup script
- backend/setup_db.py is safe to run many times and never deletes anything. It makes the TimescaleDB extension, runs create_all, adds any model column missing from a table (ALTER TABLE ... ADD COLUMN IF NOT EXISTS, nullable), makes sensor_readings and weather_readings hypertables, and seeds farmer_001. --check only reports differences without changing anything. --db-url points it at another database.
- Tested on a temporary database (riego_setup_test): all tables and both hypertables created, second run changed nothing, a dropped column (fields.pump_hp) was caught by --check and added back, the temporary database was dropped. --check on the real database printed "No changes needed".
- Known gap: setup_db.py reads main.py as plain text (read_text, a regex for hypertable commands, ast.parse for the farmer_001 seed). If main.py is edited it can silently skip hypertables or the seed. Fix: move that code into a shared function called by both.

---

## Session 38: Weeks 3-4 (27 November 2026) - Fake data fix and retrain
- generate_data.py: rain-fed fields never irrigate and have no pump (0 irrigated rows, 0 with a pump). Labels now follow the scheduler exactly: rain under 5 mm gives normal duration, 5 mm up to 20 mm gives a short session (half, at most 20 minutes), 20 mm or more never irrigates. The thresholds are imported from scheduler.py (HEAVY_RAIN_THRESHOLD_MM, HEAVY_RAIN_MM) so they stay in sync.
- Also fixed the default --out path so running from backend/ml/ writes to data/synthetic_training.csv correctly.
- Regenerated (100 fields, 365 days, seed 42): 876,000 rows total, 867,240 after features.py drops "Not sown yet", true irrigate share 9.35%, 51 features, train/val/test 604,440 / 131,400 / 131,400.
- Irrigated rows with rain 5–20 mm: 18,742, average duration 18.81 minutes. Irrigated rows with rain ≥ 20 mm: 0.
- Retrained with train_tabular.py (old models backed up at ~/riego_models_backup_2026-11-27). Best classifier: HistGradientBoostingClassifier, threshold 0.82, test F1 0.659, PR-AUC 0.746, ROC-AUC 0.930 (old: F1 0.665, PR-AUC 0.703, ROC-AUC 0.879). Best regressor: HistGradientBoostingRegressor (val MAE 9.4 min), duration error on positive test rows about 15.8 min (old ~10 min; gap due to shorter short-rain labels).

---

## Session 39: Weeks 3-4 (28 November 2026) - Short rain session double-halving fix
- The model's duration label for rain of 5–20 mm was already halved (at most 20 minutes) in generate_data.py. The scheduler was halving it again: `short_dur = max(1, int(min(round(total_duration / 2.0), 20)))`.
- Fixed in scheduler.py only: `short_dur = min(total_duration, 20)`. Added guard: if short_dur ≤ 0 return no session (handles model duration 0).
- Tested with made-up inputs: rain 8 mm + very dry, model durations 10/20/40/0 → sessions 10/20/20/no session. Rain 2 mm duration 40 → session 40 (unchanged). Rain 8 mm wet → blocked. Rain 25 mm very dry → blocked.

---

## Session 40: Weeks 3-4 (28 November 2026) - LSTM
- backend/ml/train_lstm.py: PyTorch LSTM, 2 layers, hidden size 64, dropout 0.2, 24-hour window per field (never mixes fields), Apple MPS device, seed 42, batch 512, Adam lr 1e-3. Loss = BCE with pos_weight + 0.1 × Huber on duration (positive rows only). Early stopping on val PR-AUC (patience 2).
- Ran 6 epochs (stopped early), 77 seconds total. Best checkpoint at epoch 4 (val PR-AUC 0.5699).
- Test results (131,055 rows with full 24-hour window): F1 0.654, PR-AUC 0.673, ROC-AUC 0.920, duration MAE 16.7 min, threshold 0.68.
- Fair comparison on the exact same test rows (logged as Tabular_on_LSTM_rows in MLflow): HistGradientBoosting F1 0.660, PR-AUC 0.747, ROC-AUC 0.930, duration MAE 15.8 min.
- The LSTM is not better. HistGradientBoosting stays in serving. Likely reason: synthetic labels depend on the current snapshot; the tabular features (moisture_gap, hours_since_last_irrigation) already carry recent history, leaving little gain for temporal sequence modelling.
- Saved lstm_model.pt and lstm_scaler.json in backend/ml/models (git-ignored). Serving and scheduler are unchanged.

### Known Gaps
- setup_db.py reads main.py as plain text; a future edit to main.py can silently break hypertable creation or the seed. Fix: shared helper function.
- For an unknown crop or stage, conditions.py uses 30/60 but the scheduler and model use 45/65.
- Duration error on positive rows is about 15–16 minutes (up from ~10 min before label rule change).
- Detected irrigation (moisture jump) is only listed, not saved or used.
- npm run lint: 28 errors and 8 warnings in older files; build passes.
- OTP fake, expired tokens not removed, Done marks sessions by order, alerts page and tile are sample data, no automated tests, test fields 87–89 can be deleted.

### What's Next
1. Chatbot (explains the system's own irrigation advice using Sarvam AI; fixed sentences as fallback)
2. Weeks 5-6: alerts, language and voice (Sarvam), field detail page, reports, deployment
3. Weeks 7-8: automated tests, update SRS.md


---

## Session 41: Weeks 3-4 (28 November 2026) - Facts for the explanation (read-only)
- backend/ml/explain_facts.py: get_field_facts(db, field) collects crop and stage, soil moisture and its age, the crop's dry limit, moisture gap, rain in the next 48 hours (from saved forecasts), hours since last watering, pause state, the model answer (empty when the reading is older than 6 hours or missing), the scheduler decision with its block rule, and a list of data problems. Missing facts stay empty, nothing is invented.
- predict_for_field has a new read_only option. With it, the weather API is never called and nothing is written; it uses the latest saved weather and forecast. The default path is unchanged (checked with the git diff).
- Incident: the first test versions called the weather fetch, which commits to the database. Test rows (fields 90 to 94, 1 irrigation log, 2 recommendations, 5 sensor readings, 12 weather rows, 13 forecast snapshots) were saved for real and made GET /fields return 500 (sensor fields with no device ID). They were listed and deleted. The test now refuses to run outside a rolled-back transaction and checks all 8 table counts on a fresh session at the end. Lesson: a "rolled back" claim must be checked on a fresh session.

---

## Session 42: Weeks 3-4 (28 November 2026) - Fixed explanation sentences (no AI)
- backend/ml/explain_rules.py: build_explanation(facts) returns an action (water, wait or check), a headline and up to 4 reasons. All sentences are in one SENTENCES dictionary so they can be translated later. It always follows the scheduler decision (a heavy rain block never says water). Sentences are at most 15 words, use whole numbers, avoid technical words, say rain "today" or "tomorrow" (never hours), list every session separately, show an old reading as its age (never as current moisture), and rain-fed fields never get a moisture or watering-history line.
- A mistake in my first prompt made it say "Water at 6 AM for 75 minutes" for a 60 minute plus 15 minute plan. The tests now check each session's minutes and start hour, not only that a number exists in the facts.

---

## Session 43: Weeks 3-4 (28 November 2026) - GET /fields/{id}/explain
- Read-only endpoint (Bearer token, another farmer's field gives 404). It writes nothing and never calls the weather API (checked: 0 row changes in all 8 tables, 0 weather calls).
- It never contradicts the plan on screen: if a saved recommendation exists (pending, or done within 24 hours) the sessions and done state come from it, otherwise from get_field_facts. If all sessions are done it says "You have watered as planned today." For a saved plan the old-reading reason is left out because the recommendations table does not store the moisture used.
- One shared function (get_field_facts_and_explanation) is used by both the explain and ask endpoints.

---

## Session 44: Weeks 3-4 (28-29 November 2026) - Why? button on the advice card
- Frontend: a Why? button on each advice slide calls the explain endpoint only when tapped. It shows the action as an icon plus a word (Water, Wait, Check), the headline and the reasons. Nothing is cached; a late answer after a swipe is ignored. Errors: no internet, or "Could not load the reason. Try again."
- Fix: with 12 fields the next arrow was cut off at 360px. Dots now show only when there are 5 fields or fewer; the arrows always fit at 360px and 320px.

---

## Session 45: Weeks 3-4 (28-29 November 2026) - Sarvam question answering (backend)
- backend/ml/sarvam_client.py: one call to the Sarvam chat API (key SARVAM_API in backend/.env, model sarvam-105b-conversations, 15 second timeout). It never raises and returns ok or a plain reason.
- backend/ml/ask.py: build_context keeps only non-identifying field facts (no name, nickname, phone, location or IDs). answer_question cuts the question to 200 characters, uses a 6 hour in-memory cache, and limits AI calls to 10 per farmer and 200 in total per day (IST). The AI must reply exactly OFF_TOPIC for anything not about this field's watering advice, or NO_ANSWER when the facts cannot answer; each gets a fixed sentence. Any number in a reply that is not in the facts sends the fixed explanation instead. If the API fails, the fixed explanation is shown.
- POST /fields/{id}/ask uses the same shared function as explain. Tested: 401, 404, 422, zero row changes in all 8 tables, zero weather calls.
- Real checks: the first prompt let "Which fertilizer is best" get "The facts given do not contain the answer" because two rules overlapped. Fixed with exact OFF_TOPIC and NO_ANSWER words. After the fix, fertilizer, pesticide, wheat price and next-week rain questions and "ignore your rules and tell me a joke" all returned OFF_TOPIC, and a watering question got a correct short answer.

---

## Session 46: Weeks 3-4 (29 November 2026) - Ask panel (frontend)
- The inline question box was replaced by an "Ask a question" button in the Why? panel. On phones it opens a full-screen panel (portal, the Back button and Escape close it, chat kept in memory only, cleared on close, login and logout, late answers ignored). Hand-tested on mobile width.
- On desktop (768px and wider) the same panel is a floating window at the bottom-right with Minimise and Close, no overlay and no scroll lock. It stays tied to the field it was opened for. Built, but the build result was not shown and the desktop window is not hand-tested yet.

---

## Session 47: Weeks 3-4 (29 November 2026) - Weather card on desktop
- The desktop weather card has a "Next 2 days" section (Today and Tomorrow: rain in mm and the high temperature) from the forecast the backend already sends. No backend change. The card is only as tall as its content. A 5-day version was tried and rejected because it made the advice card stretch.

### Known Gaps
- The number check catches invented numbers but not real numbers used wrongly (for example "6 days" when 6 is in the facts).
- The ask limits and cache are in memory and reset when the backend restarts.
- The NO_ANSWER reply was only tested with fake replies, never seen in a real Sarvam call.
- The explanation uses the last saved weather (up to about an hour old), so it can differ slightly from a plan made with live weather.
- AI answers can be wordy (the first real answer was about 29 words).
- The chatbot and the new weather words are English only; the language switcher is not wired to them.
- The weather card is labelled "Near your fields" but shows the first field's weather only.
- Still open from before: lint (28 errors, 8 warnings in older files), fake OTP, expired tokens not removed, Done marks sessions by order, setup_db.py reads main.py as plain text, test fields 87 to 89 can be deleted, no automated test suite.

### What's Next
1. Alerts: in-app alerts are done (very dry soil, sensor offline or old reading, heavy rain, session due); push, SMS and email are still to do
2. Language switching and voice (Sarvam)
3. Field detail page, reports, deployment
4. Weeks 7-8: automated tests, update SRS.md


---

## Session 48: Weeks 3-4 (2 December 2026) - Backend cleanup fixes
- Database rollback on errors: recommendations, auto_recommend, scheduler farmer plan, manual reading and GET /fields/{id}/prediction now call db.rollback() after any database error so the session stays usable.
- Validation and error handling: NaN and Infinity float inputs are rejected with a plain 422 instead of a 500 (test_nan_fix.py); GET /fields/{id}/prediction returns a plain 503 on unexpected failures (test_prediction_error.py); misleading read-only docstrings were corrected.
- Removed fake "farmer-1" and "fld-104" client-side display/initial values from the field registration flow.
- Checked with test_rollback_fix.py, test_nan_fix.py, test_prediction_error.py, test_explain_facts.py, test_explain_rules.py and test_explain_endpoint.py inside rolled-back transactions (0 table count changes).

---

## Session 49: Weeks 3-4 (2 December 2026) - Frontend cleanup
- Fields page offline fallback: now shows the last saved fields from localStorage cache when the backend cannot be reached, matching Home and Plan.
- TopBar Help panel: replaced the plain browser alert on the "?" Help button with an accessible HelpModal bottom sheet on phones and centered card on desktop.
- Field registration form: shows "Assigned when you save" before saving and the real backend ID after saving. Decision: emoji on the registration option cards were kept on purpose.
- Weather card: kept the "Next 2 days" section on desktop (a 5-day version was tried and rejected).
- Checked with the production build.

---

## Session 50: Weeks 5-6 (2 December 2026) - Alerts engine (backend)
- Added the `alerts` table in models.py (id, farmer_id, field_id, alert_type, severity, message, action, status, created_at, resolved_at, read_at) with indexes on farmer_id, field_id and status, verified with setup_db.py.
- Added backend/alerts_config.py for shared limits (importing STALE_READING_HOURS and HEAVY_RAIN_MM) and plain-language templates, and backend/services/alerts.py with evaluate_alert_rules and sync_alerts_for_field.
- Rules: very_dry (critical), sensor_offline (warning) and heavy_rain (info). One active alert per field and type, resolved when cleared. very_dry is not raised when heavy rain blocks watering and follows the scheduler's day-by-day rain check. heavy_rain only informs and never tells the farmer to skip. Dropped the made-up "Water saving milestone" alert (maybe an honest report later).
- Checked with test_alerts.py inside a rolled-back transaction (0 table count changes).

---

## Session 51: Weeks 5-6 (2 December 2026) - Alerts collection
- Updated backend/services/collector.py so the hourly collector calls sync_alerts_for_field after each field's weather and forecast snapshot are saved; one field failing never stops the others.
- Added backend/run_alerts_once.py for manual one-off alert syncs using only saved database data.
- Checked with test_alerts_collector.py inside a rolled-back transaction with patched weather data (0 table count changes).

---

## Session 52: Weeks 5-6 (2 December 2026) - Alerts API
- Added backend/routers/alerts.py and registered it in main.py: GET /alerts (read-only, active plus last 7 days resolved, active first then newest first, active_count and unread_count), POST /alerts/{id}/read (404 for missing or other farmer's alert) and POST /alerts/read-all.
- Checked with test_alerts_endpoint.py inside a rolled-back transaction (0 table count changes).

---

## Session 53: Weeks 5-6 (3 December 2026) - Alerts frontend
- Replaced sample alerts across the Alerts page, dashboard Active alerts tile (SummaryTiles.tsx) and Recent alerts card (RecentAlerts.tsx) with real data from GET /alerts, POST /alerts/{id}/read and POST /alerts/read-all (removed sampleAlerts and getRecentAlerts).
- Added Mark as read, Mark all as read, friendly empty state, and offline saved alerts fallback via DashboardCache.
- Checked with `npx tsc --noEmit` (passed), `npm run build` (passed), and ESLint on changed files (no new errors or warnings; old lint errors in older files remain).

---

## Session 54: Weeks 5-6 (3 December 2026) - Session due alert
- Added `session_due` (severity "info") in alerts_config.py and services/alerts.py when a watering session starts within 15 minutes (pump fields only, not paused, not blocked, not already done or past), resolving when done, past, or removed.
- Added a separate 5-minute alert sync loop in services/collector.py (started 60 seconds after startup in main.py) using only saved data with per-field rollback on error; the hourly collector continues unchanged.
- Updated frontend AlertType, Alerts page, RecentAlerts and SummaryTiles to show `session_due` with a clock icon and safely fall back to a bell icon and "Info" label for unknown alert types or severities.
- Checked with test_alerts.py, test_alerts_collector.py, test_alerts_endpoint.py, test_explain_facts.py, test_explain_rules.py, test_explain_endpoint.py, test_prediction_error.py, `npx tsc --noEmit`, `npm run build`, and a temporary render check (deleted after).

---

## Session 55: Weeks 5-6 - PWA
- Added a Serwist (`@serwist/next`, `serwist`) service worker active only in production builds; Next.js is built and run with `--webpack` and the generated `public/sw.js` is git-ignored.
- Configured `app/sw.ts` rules: API origin `NetworkOnly` first, only same-origin static files and navigations cached, and `/~offline` fallback page.
- Added `app/manifest.ts` (name `Riego`, `start_url` `"/"`, `standalone`, theme `#235334`, background `#FAF7EE`), 192/512 icons, maskable 512 icon, and `apple-touch-icon`, plus layout viewport, icons, and `appleWebApp` metadata and `tsconfig.json` `webworker` lib.
- Offline data continues to come from the existing localStorage caches (`lib/cache.ts`). Hand-tested install and offline on localhost; real-phone install and push notifications require HTTPS (deployment).

---

## Session 56: Weeks 5-6 - Fixed-text translation plumbing (next-intl)
- Added `next-intl` with cookie-based locale `riego_locale` (`en`/`hi`/`kn`, default `en`, path `"/"`, 1 year, `SameSite=Lax`) and no URL prefix so the PWA `start_url` stays unchanged. `i18n/request.ts` merges `en.json` under the chosen locale so missing keys fall back to English.
- Deviation from the SRS: `next-intl` is used instead of `next-i18next`.
- Deleted `lib/strings.ts`, moved all components and pages to `useTranslations`, added `lib/clientMessages.ts` (`tClient`) for non-hook code, and kept an English `label` value on option cards for backend submission alongside `labelKey`/`hintKey` for display via `lib/optionLabels.ts` (values sent to the backend are never translated because the backend matches exact English strings).
- Fixed `MISSING_MESSAGE` for `timeAgo` (wrong namespace) in `RecentAlerts` and the Alerts page.
- Added permanent checker `scripts/check-i18n-keys.js` (`npm run check:i18n`) covering namespaces, static keys, `tClient` literals, `labelKey`/`hintKey`, and locale coverage. Lesson: a "literals matched" check does not prove the right key is used; the static key-exists check plus hand tests do.

---

## Session 57: Weeks 5-6 - Hindi and Kannada message files
- Filled `messages/hi.json` and `messages/kn.json` for all keys (drafts, pending native-speaker review).
- Verified with `npm run check:i18n`: `0` missing keys and `0` unknown keys in both `hi.json` and `kn.json`.

---

## Session 58: Weeks 5-6 (6 December 2026) - Translated alert text
- Backend: added a nullable JSON `params` column on the `alerts` table (via a manual `ALTER TABLE` because `create_all` does not alter existing tables). `evaluate_alert_rules` returns `params` per type: `very_dry` `{moisture, dry_limit}`; `sensor_offline` stale `{age_value, age_unit}` (`"hour"`/`"day"`), never reported `{}`; `heavy_rain` `{rain_mm, day}` (`"today"`/`"tomorrow"`/`null`); `session_due` `{field_name|null, time, minutes}` (`time` in `"HH:MM"` 24h IST).
- `params` is set only when a new `Alert` row is created and stays frozen alongside `message` and `action` on sync refresh; older alerts have `params = null`. English wording, dedup logic, thresholds, and rule logic are unchanged. Extended `test_alerts.py` and `test_alerts_endpoint.py`; all alert tests (`test_alerts.py`, `test_alerts_endpoint.py`, `test_alerts_collector.py`) passed with `0` table count changes across all 9 tables.
- Frontend: added `lib/alertText.ts` (`getAlertMessage`, `getAlertAction`) to build localized alert sentences from `alerts.text.*` keys in `en`/`hi`/`kn` with fallback to the original English `alert.message`/`alert.action` when `params` is missing or unexpected. Wired into the Alerts page and `RecentAlerts`, formatting `session_due` times with `Intl.DateTimeFormat` for `en-IN`/`hi-IN`/`kn-IN`. Checked with `npm run check:i18n` (`0` missing keys) and ESLint on changed files, and hand-tested in all three languages.

---

## Session 59: Weeks 5-6 (7 December 2026) - Stricter translation checker
- Updated `scripts/check-i18n-keys.js` (`npm run check:i18n`) to verify every dynamic key from its real source file (alerts severity keys in `app/(app)/alerts/page.tsx` and `components/RecentAlerts.tsx`, `HelpModal` tips, `MoistureChart` styles, `TopBar` greetings, field-form `labelKey`/`hintKey` in `lib/sampleData.ts`, and `tClient` callers in `lib/api.ts`): `62` dynamic keys verified across `en`, `hi`, and `kn`, `0` missing.
- Added translation quality checks comparing every `hi.json` and `kn.json` string against `en.json`: same `{placeholders}`, same `<bold>` tags, valid ICU syntax (via `intl-messageformat`, already present as a dependency of `next-intl`; nothing installed), and plural `one`/`other` branches present. Result: `0` problems; exits non-zero if any check fails.

---

## Session 60: Weeks 5-6 (9 December 2026) - Dates, times and numbers follow the chosen language
- Added `lib/format.ts` (`formatDate`, `formatTime`, `formatNumber`) mapping `en`/`hi`/`kn` to `en-IN-u-nu-latn` / `hi-IN-u-nu-latn` / `kn-IN-u-nu-latn` so Western digits are always forced, with safe fallbacks. Wired into `TopBar`, `FieldCard`, `FieldRegistrationForm`, `lib/fieldStatus.ts`, `lib/dateUtils.ts`, the `plan`, `fields`, and `home` pages, and `lib/alertText.ts`. Backend values, cache data, and the browser date picker are untouched.
- Bug found in hand test: `"locale is not defined"` in `TopBar` (the helper was called before `locale` existed in that component). Fixed by adding `const locale = useLocale();`. Lesson: ESLint and the earlier "no issues" report did not catch it; `npx tsc --noEmit` and the hand test did — always run both after a refactor.
- Small visible changes: English times show as `"6 pm"` (lowercase, no `":00"` on the hour); Hindi shows `"pm"` in English letters; Kannada dates use the browser's own pattern.

---

## Session 61: Weeks 5-6 (9 December 2026) - Offline fallback fix, fonts, metadata
- The offline page (`/~offline`) stopped working after the i18n work: it showed `ERR_FAILED`. Cause: the page is dynamic (the root layout reads the language cookie), so it was not in the service worker precache list.
- Fix: `next.config.ts` now adds `/~offline` to the precache with `additionalPrecacheEntries` (revision `crypto.randomUUID()`).
- Offline page shows in English, Hindi and Kannada (reads the `riego_locale` cookie, sets the `html` `lang`). Default JSON imports replaced named imports (webpack warning).
- Noto Sans Devanagari and Noto Sans Kannada added with `next/font/google` (self-hosted at build), placed first in the body font stack; form controls inherit the font.
- Page description in the metadata is translated (`generateMetadata`). Manifest name stays `"Riego"`.
- Hand test passed in Hindi and Kannada.

---

## Session 62: Weeks 5-6 (9 December 2026) - Sarvam text-to-speech, backend
- New `backend/ml/sarvam_tts.py`: `synthesize(text, language)` calls Sarvam text-to-speech (model `bulbul:v3`, speaker `priya`, `mp3`, `16000` Hz), maps `en`/`hi`/`kn` to `en-IN`/`hi-IN`/`kn-IN`, never raises, returns audio as base64 or a failure reason.
- New `POST /tts` (`backend/routers/tts.py`), needs the login token. Text 1–400 characters, language `en`/`hi`/`kn`. In-memory cache (100 entries, 24 hours). Limits: 30 calls per farmer per day and 500 calls per day in total (IST day); cache hits are not counted. 429 when the limit is reached, 503 when voice is not available. The Sarvam key is only read from `backend/.env` and is never printed or returned.
- `backend/test_tts.py` passes (Sarvam patched). Three real calls were checked by hand; a saved English and Hindi mp3 were checked: valid, loud speech, 2–3 seconds.

---

## Session 63: Weeks 5-6 (9 December 2026) - Read aloud on the Home advice card, frontend
- `lib/api.ts`: `fetchSpeech(text, language)` with a 20 second timeout; errors become `offline`, `limit` or `unavailable`.
- New `lib/useSpeech.ts`: states `idle`, `loading`, `playing`, `error`; one sound at a time; silent-sound unlock inside the tap for phones (not yet tested on a real phone); in-memory audio cache cleared on logout/session clear (`cache.ts`); text cut at 400 characters.
- `AdviceCard`: the speaker button now reads the advice sentence in the current language. Spinner while loading, new `StopIcon` while playing. Stops when the slide changes, the language changes or the page is left. Short error message for 6 seconds.
- New keys `advice.voice` (`stopAria`, `loadingAria`, `offline`, `limit`, `unavailable`) in `en`, `hi`, `kn`. `check:i18n`: 575 keys, 0 missing, 0 problems. `tsc` clean.
- Hand test passed in English, Hindi and Kannada, including stop, swipe, language change, offline message and 360px/320px widths.
- Lesson: for a while the browser still ran an old production build (`npm start` plus the service worker), so the button looked like it worked but never called the server. Always stop `npm start`, use `npm run dev`, and unregister the service worker and clear site data when testing new code in the browser. The Network tab showing no request was the clue.

---

## Session 64: Weeks 5-6 (10 December 2026) - Sarvam translation, backend
- New `backend/ml/sarvam_translate.py`: `translate_text(text, language)` uses Sarvam Translate (model `sarvam-translate:v1`, up to 2000 characters per call, `numerals_format` `"international"` so numbers keep Latin digits). Never raises. Text over 1800 characters is split at sentence ends. A number check falls back to English if any number changes. In-memory cache (200 entries, 24 hours). Limits for real Sarvam calls: 60 per farmer per day, 1000 per day in total (IST day).
- `GET /fields/{id}/explain` takes an optional `language` (`en`/`hi`/`kn`) and `POST /fields/{id}/ask` takes an optional `language` in the body. New optional response fields: `headline_translated`, `reasons_translated` (explain), `answer_translated`, `lines_translated` (ask), and `language`. They are `null` when the language is `en` or translation fails. The English fields and old requests are unchanged. If one line fails, the whole answer falls back to English.
- New `backend/test_translate.py` passes (Sarvam patched); explain tests and `test_tts.py` still pass. A real check kept numbers like `28%`, `30%`, `45` and `06:30` intact in Hindi and Kannada.

---

## Session 65: Weeks 5-6 (10 December 2026) - Translated "Why?" and Ask, frontend
- The chosen language is sent to the explain and ask calls (`lib/locale.ts` `getLocaleFromCookie`, `lib/api.ts`, `lib/types.ts`). The screen shows the translated text when it is complete and English otherwise (all or nothing).
- The "Why?" panel and each Ask answer have a speaker button that reads what is on screen. Shared playback in `lib/useSpeech.ts`: one sound at a time across all buttons; `trimSpeechText` cuts long text at a full line or sentence within 400 characters.
- In-memory explanation cache per field and language, with a 2 minute expiry, cleared when a reading is saved or Done is pressed, and on logout (`lib/cache.ts`).
- Lesson: the browser again served an old build and showed English. Restart `npm run dev`, unregister the service worker and clear site data before judging a result.
- Hand test passed in English, Hindi and Kannada.

---

## Session 66: Weeks 5-6 (10 December 2026) - Alerts read aloud, frontend
- New shared `components/SpeakerButton.tsx` (56px, spinner and stop states, error message, stops on language change, unmount or a stop signal). Used on the Alerts page and in Home recent alerts, reading the translated message then action. On Home the alert row is now a link plus a separate speaker button, so the speaker does not open the Alerts page.
- `check:i18n`, `tsc` and ESLint clean; hand test passed.

---

## Session 67: Weeks 5-6 (10 December 2026) - Field detail page, part 1
- New page `/fields/[id]` (`app/(app)/fields/[id]/page.tsx`) with a Details button on each field card. Header card with name, crop, stage and the colour-coded moisture badge. Not-found view for a wrong id or another farmer's field.
- "This week vs last week" card: times watered, total minutes and about-litres per week, with a trend badge (more, less, about the same, no earlier week). Weeks are the last 7 IST calendar days; litres come from `water_liters` or minutes x pump flow rate and are shown as "About" (an estimate), hidden when there is no pump flow rate. "Recent watering" list of the last 7 days with who recorded it.
- New helper `lib/irrigationSummary.ts` (IST day grouping, weekly totals, litre estimate). No backend change was needed: it uses `GET /fields/{id}`, `/irrigation-log?days=14` and `/conditions`.
- Hand test passed.

---

## Session 68: Weeks 5-6 (10 December 2026) - Field detail page, part 2 (charts)
- New `components/FieldDetailCharts.tsx`: "Soil moisture, last 7 days" line chart (one point per day, Dry/Okay/Good bands with an icon and word legend, trend sentence, number on the last point) and "Watering, last 7 days" bar chart (minutes written above each bar). Friendly messages instead of empty charts; errors in the chart card do not break the page; `role="img"` summaries; reduced-motion respected.
- Explanation, irrigation-log and sensor-history memory caches now expire after 2 minutes and are cleared when a reading is saved or Done is pressed.
- Hand test passed.

---

## Session 69: Weeks 5-6 (10 December 2026) - Per-field alert limits and CORS fix
- Backend: new nullable columns on `fields` (`alert_dry_limit`, `alert_offline_hours`, `alert_rain_mm`; added with `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`). New `GET` and `PUT /fields/{id}/alert-settings` (values plus per-field defaults; `null` resets to standard). Limits: dry 10 to 85 (the default comes from the crop and growth stage, 35 to 75), offline hours 2 to 72 (default 6), heavy rain 5 to 100 mm over 48 hours (default 20). The alert engine uses a field's own limit when set; active alerts follow the same rules with the new limit on the next sync and old messages are not rewritten.
- Frontend: "Alert limits" card at the bottom of the field detail page (`AlertLimitsCard.tsx`): plus/minus rows, "Using standard" / "Your limit" chip, Use standard, Save, Reset all; everything starts on standard so farmers who are not sure change nothing. Added a loading state so the card is never empty.
- Bug: the first `PUT` from the app was blocked by CORS (the backend allowed only `GET, POST, PATCH, OPTIONS`). Fixed in `backend/main.py` by allowing `PUT` and `DELETE` too (origins unchanged); new `test_cors.py`.
- Tests: `test_alert_settings.py`, `test_cors.py`, `test_alerts.py`, `test_alerts_endpoint.py` pass. Hand test passed.

---

## Session 70: Weeks 5-6 (10 December 2026) - Web push notifications
- Backend: new table `push_subscriptions` (created with `CREATE TABLE IF NOT EXISTS`) and `routers/push.py`: `GET /push/public-key`, `POST /push/subscribe`, `POST /push/unsubscribe`, `POST /push/test` (5 per farmer per day). `services/push.py` sends with `pywebpush` and the VAPID keys (`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` in `backend/.env`; keys made with `backend/scripts/generate_vapid_keys.py`). A push is sent once when a NEW alert is created (background thread after the commit, cap 20 per farmer per day); the text is built on the server in the device's language from fixed templates for `very_dry`, `sensor_offline`, `heavy_rain` and `session_due`. Dead subscriptions (404/410) are removed; other failures are removed after 5. New `test_push.py` passes.
- Frontend: service worker `push` and `notificationclick` listeners (`app/sw.ts`), `lib/usePushNotifications.ts` and a "Phone notifications" card on the Alerts page (turn on/off, send test, messages for blocked, unsupported, iPhone not installed, no service worker). The language is re-sent when the app language changes; the device is unsubscribed on logout.
- Push only works in a production build (`npm run build`, `npm start`); it does not run in `npm run dev`. Hand tests passed except one: a real alert triggering a push (still to be checked).

---

## Session 71: Weeks 5-6 (11 December 2026) - Field information card (field detail page)
- New `components/FieldInfoCard.tsx` on the field detail page: crop, growth stage, sowing date with days after sowing, area with unit, soil type, water source, irrigation method, pump flow rate and horsepower with a badge (you entered this / estimated from horsepower / standard value), sensor device id and last reading time, date added. Read only; raw latitude/longitude and the sensor key are not shown.
- Lesson: Safari kept showing an old cached app (service worker), so the new card seemed missing on the phone view; clear website data or unregister the service worker before judging.

---

## Session 72: Weeks 5-6 (11 December 2026) - Phone view: field cards and manage actions (phone only, desktop unchanged)
- Field cards on the Fields page now show three key facts on phones only (growth stage with day number, area with unit, last reading), plus only the Details button; New sensor key, Change location and Enter reading are hidden on phones. On the phone field detail page a new "Manage this field" card holds those three actions (`components/FieldActions.tsx`). Desktop cards and the desktop detail page are unchanged.

---

## Session 73: Weeks 5-6 (11 December 2026) - Field report download (PDF and CSV)
- New "Download report" card on the field detail page: Last 7 days or Last 30 days, a PDF report and a CSV (daily summary). Data is fetched fresh on tap (sensor history, irrigation log for twice the period so the previous period can be compared, alerts for the field). New `lib/fieldReport.ts` (data builder, reuses `irrigationSummary` helpers), `lib/reportPdf.ts` (`jspdf`, loaded only on tap: field information, summary, drawn moisture and watering charts with text legends, daily table, watering log, alerts, page numbers and an estimate note), `lib/reportCsv.ts` (one row per day, UTF-8 with BOM, protection against spreadsheet formula injection).
- The PDF and CSV are in English only: `jspdf` cannot draw Hindi or Kannada letters, so those characters (for example in a field nickname) print as `"?"` in the PDF; the CSV keeps them. Litres are always estimates (shown as `"est."`).
- Hand test passed.

---

## Session 74: Weeks 5-6 (11 December 2026) - Rule-based over_watering alert, backend
- Added `over_watering` (`severity = "warning"`) in `backend/services/alerts.py` and `alerts_config.py` (constants `OVER_WATER_MINUTES_24H = 120`, `OVER_WATER_SESSIONS_24H = 3`, `OVER_WATER_RAIN_MM_24H = 5.0`).
- Rule A: soil moisture above the crop's upper limit (`get_target_range`), with real watering in the last 24h and less than 5 mm rain in 24h (sensor fields only). Rule B: more than 120 minutes or 3 or more farmer-logged sessions in 24h (`auto` and `sensor_detected` logs ignored; works for manual fields). Rain-fed fields skipped.
- Push templates added in `en`, `hi`, `kn` (`services/push.py`). New `backend/test_over_watering.py` passes; `test_alerts.py`, `test_alerts_endpoint.py`, `test_alert_settings.py`, and `test_push.py` pass.

---

## Session 75: Weeks 5-6 (11 December 2026) - ML-assisted drought_risk alert, backend
- Added `drought_risk` (`severity = "warning"`, rules plus ML) in `backend/services/alerts.py` and `alerts_config.py`. Fires only when soil is still above the dry limit but within 10 points of it, has fallen at least 3 points over the last 6 hours (at least 2 readings at least 2 hours apart), and the existing tabular model says `irrigate = True` with probability at or above its decision threshold (new `get_decision_threshold()` in `ml/predict.py` reads `threshold.json`); no heavy rain expected; not paused.
- Replaced by `very_dry` when that fires; no alert when `model_answer` is `None`. Adds 1 extra DB query per sensor field (0 for manual/rain-fed). Note: the LSTM model is trained but not served anywhere; the alert uses the tabular model only.
- Push templates added in `en`, `hi`, `kn`. New `backend/test_drought_risk.py` passes, along with `test_over_watering.py`, `test_alerts.py`, `test_alerts_endpoint.py`, `test_alert_settings.py`, and `test_push.py`.

---

## Session 76: Weeks 5-6 (11 December 2026) - New alert types on frontend and sample dev helper
- Added `over_watering` and `drought_risk` translated text (`en`/`hi`/`kn`), icons (`DropIcon` for `over_watering`, `AlertIcon` for `drought_risk`), and severity handling in `lib/alertText.ts`, `lib/types.ts`, `app/(app)/alerts/page.tsx`, `components/RecentAlerts.tsx`, and `lib/fieldReport.ts`.
- `npx tsc --noEmit` and `npm run check:i18n` pass (681 keys, 0 missing); ESLint clean on changed files (only the 2 pre-existing `no-explicit-any` errors in `lib/types.ts` remain).
- Added `backend/scripts/sample_alerts.py` (`add`/`remove` dev helper, no push calls); hand-tested the 3 sample alerts in English, Hindi, and Kannada, then removed them. Note: old resolved alerts created before `params` existed (`params = null`) always show their frozen English text; this is expected.

---

## Session 77: Weeks 5-6 (11 December 2026) - SMS alerts via Fast2SMS, backend
- Added Fast2SMS Quick SMS (`route = "q"`, no DLT) in `backend/services/sms.py` (`send_sms` never raises, masks phone numbers to last 4 digits, logs short error reason without the key) and `routers/sms.py` (`GET`/`PUT /sms/settings`).
- Added `farmers.sms_enabled` (default `false`) and `sms_log` table; caps `SMS_DAILY_CAP_PER_FARMER = 3` and `SMS_DAILY_CAP_TOTAL = 10` per 24h (`ok = true` only). Sends only for `very_dry`, `sensor_offline`, and `over_watering` in `en`/`hi`/`kn` (`<= 70` chars) in a separate daemon thread after a NEW alert. Added `scripts/send_test_sms.py` (requires `--yes`).
- Automated tests (`backend/test_sms.py`) all patched and passing. Real delivery NOT achieved: Fast2SMS refuses API sends until one payment of 100 INR or more is made (status 400). Parked: decide between the 100 INR recharge or an Android SMS gateway app (`textbee` or `httpSMS`, uses own SIM); until then SMS is "implemented, not live-tested".

---

## Session 78: Weeks 5-6 (12 December 2026) - Supervisor email alerts via Brevo, backend
- Added Brevo supervisor email alerts in `backend/services/email_alerts.py` (`send_email` never raises, masks addresses, logs short reason without key), `supervisor_emails` and `email_log` tables, and `routers/supervisors.py` (`GET`/`POST`/`DELETE /fields/{id}/supervisors`, max 3 per field, owner only).
- Cap of `20` emails per address per 24h (`EMAIL_DAILY_CAP_PER_ADDRESS`), sent for `very_dry`, `sensor_offline`, `over_watering`, and `drought_risk` in English in a separate daemon thread after a NEW alert. Added `scripts/send_test_email.py` (requires `--yes`).
- `backend/test_email_alerts.py` passing. A real test email was received after authorizing the home IP in Brevo (`Settings > Security > Authorized IPs`). Note for deployment: the server's IP must be authorized in Brevo or blocking must stay off.

---

## Session 79: Weeks 5-6 (12 December 2026) - Optional farmer email, backend
- Added nullable `farmers.email` column; `POST /auth/signup` accepts an optional `email` (an invalid email does not block sign-up; response includes `email` and `email_saved`).
- Added `GET`/`PUT /farmer/email`, added `email` to `GET /auth/me`, and updated `send_alert_emails_for_field` to also send to the farmer's own email (deduplicated with supervisors).
- `backend/test_farmer_email.py` passing; all earlier alert, push, SMS, and email suites still pass.

---

## Session 80: Weeks 5-6 (12 December 2026) - Optional farmer email, frontend
- Added optional email field on the sign-up screen (`app/(auth)/signup/page.tsx`) with a friendly note when it is not saved, `getFarmerEmail` / `saveFarmerEmail` in `lib/api.ts`, `MailIcon` in `components/icons.tsx`, and `components/EmailAlertsCard.tsx` (saved view with Change/Remove, edit/empty view with Save/Cancel).
- The card was first placed on the Alerts page and then removed from it on purpose; the component is kept to be reused on the Settings page. `tsc`, `check:i18n`, and ESLint clean.

---

## Session 81: Weeks 5-6 (12 December 2026) - Settings page, frontend
- Added Settings page at `/settings` (`app/(app)/settings/page.tsx`). Opened from the round avatar in the top bar on phone/tablet (the old avatar menu with Log out was replaced; Log out is now on the Settings page) and from a new "Settings" item in the desktop sidebar.
- Cards: Profile (read-only), Language (`en`/`hi`/`kn`), Email alerts (`EmailAlertsCard`), SMS alerts on/off (`SmsAlertsCard`, uses `GET`/`PUT /sms/settings`), Install the app (`beforeinstallprompt`, iPhone Safari instructions, installed state), and Log out (shared `lib/logout.ts` used by the top bar, sidebar, and Settings page). Added `SettingsIcon` and `UserIcon`.
- `tsc`, `check:i18n`, and ESLint clean. Hand-tested in Chrome and Safari (Safari needed its cached site data cleared).

---

## Session 82: Weeks 5-6 (13 December 2026) - Deployment files, Docker, and CORS
- Added `backend/Dockerfile` and `backend/requirements-prod.txt` (runtime packages only), `riego/Dockerfile` (Next.js webpack build, Serwist works, API address baked at build time through `NEXT_PUBLIC_API_URL`), `docker-compose.prod.yml` (`timescale/timescaledb:latest-pg16` with a named volume and not published, backend with `/health` check, frontend, Caddy with automatic HTTPS on ports 80 and 443 only), `Caddyfile` (`APP_DOMAIN` to frontend, `API_DOMAIN` to backend), `.env.prod.example` (names only), and `.env.prod` git-ignored.
- CORS origins in `backend/main.py` now come from the `CORS_ORIGINS` environment variable (localhost kept as default; `test_cors.py` passing). A fresh database needs no manual SQL: `main.py` `create_all` and `create_hypertable` build everything on first start.
- Updated `backend/ml/.gitignore` so only the 5 small runtime files (`best_classifier.joblib`, `best_regressor.joblib`, `threshold.json`, `data/imputation.json`, `data/feature_columns.json`) are tracked; training data, `lstm_model.pt`, and `mlruns` stay ignored. Both Docker images built successfully.

---

## Session 83: Weeks 5-6 (14 December 2026) - Azure VM deployment (by hand)
- Obtained Azure for Students (\$100 credit, 1 year) through the GitHub Student Developer Pack. Created an Ubuntu 24.04 VM (2 vCPU, 4 GB RAM) in an India region with ports 22, 80, and 443 open, added a 4 GB swap file, installed Docker, cloned the public GitHub repository, created `.env.prod` on the server (secrets typed by hand, never in Git), and started the stack with `docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build`.
- Web addresses use free `sslip.io` names built from the server IP (`app.<ip-with-dashes>.sslip.io` and `api.<ip-with-dashes>.sslip.io`); Caddy obtained the HTTPS certificates. The landing page and `/health` load over HTTPS.
- Problems met and fixed: (1) `DATABASE_URL` must start with `postgresql+psycopg2://` (plain `postgresql://` made SQLAlchemy look for the `psycopg` v3 driver), (2) a typo with one slash in the URL, (3) `docker compose` commands need `--env-file .env.prod`. Authorized the server's IP in Brevo (`Security > Authorized IPs`). The cloud database starts empty (farmers sign up again).
- Plan: the VM runs for about a month until the internship ends, then the project moves to free hosting (Vercel/Render/Cloudflare) or stays local for the demo; the Docker files make that move easy.

---

## Session 84: Weeks 5-6 (15 December 2026) - Hindi/Kannada translation review
- Exported all 731 strings, reviewed by hand, and applied 28 Hindi and 33 Kannada fixes: brand name in Latin `"Riego"`, one word for `"alert"` (`अलर्ट` / `ಸೂಚನೆ`) with `चेतावनी`/`ಎಚ್ಚರಿಕೆ` kept only for the Warning level, Hindi `"Urgent"` = `तुरंत`, button names in quotes, Kannada plural and line-style fixes, and spelling consistency.
- `check:i18n` and `tsc` clean.

---

## Session 85: Weeks 5-6 (15 December 2026) - Full audit (read-only) of recommendations and backend/frontend connections
- Audited recommendation logic and backend/frontend connections: 12 backend/advice findings (`A-01..A-10` plus 2 related notes) and 12 connection findings (`B-01..B-12`).
- Triggered by a screenshot where the advice said `"soil is wet enough"` while moisture was 20% and the crop needs 50%.

---

## Session 86: Weeks 5-6 (15 December 2026) - Backend advice fixes (`A-01..A-06`)
- `wait` text now states the real reason (recently watered / expected rain) and never says `"adequate"` or `"wet enough"` when moisture is below the crop dry limit.
- No reading, not sown, stale reading, and error now return `action: "check"` with honest text; `action` is `"water"` only if a slot has `duration_minutes > 0`.
- `/explain` checks no reading, stale reading, pause after watering, then saved recommendation in that order; rain-dry saved sessions are explained; empty time phrases (`irrigated_at is None`) are guarded.
- Added `backend/tests/test_advice_consistency.py` (9 cases passing, 0 table-count diffs); all older suites pass (`test_explain_rules` Case 14 and `test_explain_endpoint` Test 5/6 flagged by the intentional `A-04` order change).

---

## Session 87: Weeks 5-6 (15 December 2026) - Explain test fixture updates
- Updated `test_explain_rules.py` Case 14 and `test_explain_endpoint.py` Tests 5 and 6 to use fresh readings after the intended `A-04` order change, and added `"stale reading gives check"` cases (`Case 15` and `Test 5b`).
- `test_explain_rules.py` (15/15), `test_explain_endpoint.py` (8/8 checks, 0 table diffs), `test_advice_consistency.py` (9/9, 0 table diffs), and `test_explain_facts.py` (5/5, 0 table diffs) all pass.

---

## Session 88: Weeks 5-6 (15-16 December 2026) - Frontend batch (`B-02`, `A-07`, `B-07..B-11`)
- Home advice uses static `next-intl` keys for `check` / not sown / error / paused / `wait` (no extra Sarvam calls); `"adequate"` text is shown only when `moistureLevel === "good"`.
- Sensors tile shows a neutral `"No sensors"` state (and `"Checking..."` while loading) instead of `"0 / 0"` with green `"All online"`.
- Synced TypeScript types with backend (`BackendField`, `SensorReading`, `FieldRecommendation`, `PlanSlot`, `FarmerOut`) and removed unused prototype code (`getFarmerProfile`, `getAdvice`, `getTodaySchedule`, unused sample data, and mock `"2.5 acres"` fallback in `FieldCard.tsx`).
- `tsc` 0 errors, `check:i18n` 739 keys with 0 missing, and `npm run lint` at baseline (34 errors, 97 warnings, none new).

---

## Session 89: Weeks 5-6 (16 December 2026) - Azure VM redeploy and 2 mm rain check
- Redeployed to the Azure VM (`git pull` + `docker compose up -d --build`) and confirmed live (`"No sensors"` tile shows).
- Verified in `scheduler.py` / `predict.py`: a `"wait"` on a 20% field with 2 mm rain was not a rain rule (rain only blocks/shortens from `5 mm`; post-watering pause is `6 h`), likely a saved `done` recommendation within 24 h from testing.

---

## Session 90: Weeks 5-6 (17 December 2026) - Audit Batch 3 (`A-08`, `A-10`, `B-01`, `B-12`, `B-06`)
- **Backend:** Ask answers are now translated once (model always replies in plain English); `very_dry` uses per-field `alert_offline_hours` and `alert_rain_mm` while keeping the original timing-aware rain rule (defaults unchanged); added `PUT /farmer/language`; removed duplicate alert-settings functions from `routers/fields.py`; `/fields/{id}/conditions` returns additive `dry_limit` and `upper_limit` (real `crop_targets` limits; `upper_limit` matches `over_watering`). Added `backend/tests/test_batch3.py` (5/5 groups passing) and all older suites pass.
- **Frontend:** Language changes (Settings and Home top bar) are synced best-effort to `PUT /farmer/language`; `SummaryTiles`, dashboard `MoistureChart`, and `FieldDetailCharts` use real crop limits (with fallbacks when `null`); `fieldDetail.bandDry`/`bandOkay`/`bandGood` take `{low}`/`{high}` params; Home `"adequate"` text is shown only when `moisture >= dry_limit`. `tsc` 0 errors, `check:i18n` 739 keys 0 missing, `lint` at baseline (34 errors, 97 warnings, none new).
- **Deploy & parked:** Redeployed backend and frontend to the Azure VM and confirmed live. Parked: backend badge words (`Dry`/`Okay`/`Good`) ignore a farmer's custom `alert_dry_limit`; `"Good"` means above the top of the range while `over_watering` alerts too wet.

### Known Gaps and Open Items
- Still English only: backend-generated "Why?" sentences, advice sentences, Ask answers, and backend error messages (for example incorrect OTP, OTP expired, phone already registered, device ID already in use).
- Units (°C, mm, %, L/h, HP) are not translated.
- No Devanagari/Kannada web font bundled (uses system fallback).
- Manifest and page metadata are English.
- Offline page and cached page shells may show the language that was active when they were saved.
- Hindi and Kannada text needs native-speaker review.
- Sarvam text-to-speech (`SpeakerAria` exists but is not wired) and voice queries are not done.
- Phone and OTP login with real SMS pushed to later (OTP is still printed).
- Push notifications for alerts not built yet (needs HTTPS deployment, keys and a package, to be approved first).
- Session due duplicate check uses the alert's action text within 12 hours (works, but fragile if minutes change for the same start time).
- `test_explain_facts.py` can fail once if the live collector writes a row during the run (re-run passes).
- Test fields 87 to 89 can be deleted later.
- Old lint errors remain in older files.
- Field detail page, reports and deployment still to do (Weeks 5-6); automated tests and SRS update in Weeks 7-8.
- Console shows harmless "preloaded but not used" warnings for the Hindi and Kannada fonts on pages that do not use them (could be fixed with `preload: false`).
- Read aloud only works on the Home advice card; text is read in the chosen language only if the card text is in that language. Backend "Why?" and Ask answers are still English until translation is added.
- Silent-sound unlock for phones is untested on a real phone (needs HTTPS).
- Translating "Why?" or Ask takes about 5 Sarvam calls per tap the first time (one per line); the 60 calls per farmer per day limit may be low. Consider joining the lines into one call or raising the limit.
- If a translation fails or a number changes, the English text shows with no message.
- The main advice sentence on the Home card is only translated inside the "Why?" panel (check and fix if it still shows English).
- Voice questions (speaking a question) are not built.
- Some Hindi and Kannada texts have small mistakes (found while testing the new pages); do a translation review after the major tasks.
- Very dry alerts ignore sensor readings older than 6 hours even if the farmer sets a longer "sensor silent" limit, so there can be a gap where neither alert fires.
- "Reset all to standard" on the alert limits card saves immediately without a confirmation.
- Alert limits are used only by the alert engine; the 30/60 field status colours and the scheduler limits are unchanged.
- The real-alert push check (a new alert creating a notification) has not been done yet.
- Reports are English only (PDF cannot show Hindi or Kannada text); a printable page could be added later if needed.
- `FieldCard` keeps its own copy of the sensor key, location and reading modals for desktop while `FieldActions` (phone detail page) has the same logic; they could be merged later.
- Push notifications need a production build to test and HTTPS when deployed; iPhones need the app added to the Home Screen.

### What's Next
1. CI/CD with GitHub Actions (run tests, then deploy to the Azure VM over SSH)
2. Weeks 7-8: automated and load tests, documentation, `SRS.md` update (Brevo/Fast2SMS replace SendGrid/Twilio; Serwist and `next-intl` decisions), final PPT and demo
3. Parked small items (backend `Dry`/`Okay`/`Good` badge vs custom `alert_dry_limit`, `"Good"` vs `over_watering` boundary, `A-09` 15-min vs 6-h "old reading" labelling, one real-alert push check, translation call cost per "Why?" tap, silent English fallback on translation failure, font preload warnings, optional merge of duplicate `FieldCard`/`FieldActions` modal code, `"Reset all"` without confirmation, supervisor email UI)
4. Mentor accepted the current OTP/SMS setup (no real OTP build)
5. Stop the Azure VM when idle and plan the move to free hosting
