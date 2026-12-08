## ADDED Requirements

### Requirement: Consume authorization and records from the common backend
Flutter SHALL reuse the current assistant, booking, transcript and lab interfaces, mapping supported action destinations to mobile routes.

#### Scenario: A user changes clinical scope
- **WHEN** the active session changes
- **THEN** the prior conversational context is discarded

#### Scenario: A doctor opens the existing Angular room from Flutter
- **WHEN** Flutter opens the authorized appointment in the browser
- **THEN** the URL contains only the verified route and appointment identifier, the browser establishes its own authenticated session and the backend rechecks the participant and appointment before granting room access

#### Scenario: An administrative destination exists only in Angular
- **WHEN** an authorized user selects a known web-only action
- **THEN** the app offers an explicit Angular destination from its allowlist, subject to the browser's own authorization
