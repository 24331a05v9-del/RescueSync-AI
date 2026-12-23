# RescueSync AI
IGNITE 2026 simulated emergency command centre. Open index.html via any static web server. No API keys or server services needed.

## Password-only demo login
Enter the password associated with the required role; no email or role selection is displayed on the login screen.
- Central dispatcher: Demo@2026
- Medical dispatcher: Medical@2026
- Fire dispatcher: Fire@2026
- Police dispatcher: Police@2026
- Rescue dispatcher: Rescue@2026

Sign out before changing roles. Passwords are included in the distributed client code, so this is a demo access gate, not production authentication. Records persist in localStorage.

## Dispatcher allocation
Open Allocate resources, select an incident and department, choose a suitable available unit, select a receiving facility for medical dispatch if applicable, and press Allocate. The system revalidates availability, remaining need, equipment, minimum capacity, distance, hospital capacity, and protected active missions. An override of another incident's suggested unit requires a reason. Protected patient transfers require all three safety confirmations and a receiving facility.

## Ambulance tracking
Open Ambulance tracking and Start playback. Each second advances one simulated travel minute; the map shows schematic routes, moving markers, remaining travel time, mission and destination. Confirm scene arrival manually. Vehicles are not tracked using live GPS and the simulation never automatically changes clinical mission state.

## Algorithm
Resource demands are expanded into unit slots. An exact min-cost flow matcher considers all active incidents, compatible equipment and minimum operational capacity, travel-distance thresholds, mission locks, and availability. Large weighting first prioritizes critical-slot coverage, then total urgency-weighted demand and travel estimates. A separate receiving-facility suggestion pass checks simulated capacity and capability. Approval revalidates eligibility; active missions are protected.

Weights: severity 45%, affected people 20%, time sensitivity 25%, wait 10%; normalize weights to sum 100. Affected people capped at 10, waiting time capped at 30 minutes. These are experimental, not clinical thresholds.
Distance and ETA are approximate simulated estimates; map is schematic. It does not use real routing, hospital capacity, or telephone services.

Run Simulation Lab automated checks and test scenarios including breakdown, unavailable receiving facility, one-ambulance critical arrival, and patient-onboard transfer. All records are synthetic. Not suitable for actual emergency dispatch without validated protocols, security, multiuser back end and authorized oversight.

## Submission package
This ZIP contains the standalone static application at the root, an illustrative SQLite database and CSV tables in data/, and test.js. The SQLite database and CSVs are portable snapshots of the browser seed dataset, not a live backend. Run node test.js to check the engine. Run python -m http.server 8000 inside the extracted directory and open http://localhost:8000 for a local demo. For static hosting, upload index.html, engine.js, app.js and style.css together.
