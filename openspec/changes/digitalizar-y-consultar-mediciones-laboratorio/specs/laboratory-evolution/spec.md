## ADDED Requirements

### Requirement: Authorized laboratory evolution
The system SHALL display authorized confirmed current measurements from valid laboratory results.

#### Scenario: Compare exact measurements
- **WHEN** a clinician filters a patient's measurements
- **THEN** the exact data in the chart matches the table and each point opens the authorized source.

#### Scenario: Measurements cannot be compared
- **WHEN** units or clinical context differ, a value is censored or qualitative, or a source is annulled
- **THEN** the application separates incompatible series, retains censored and qualitative values in the table and excludes annulled sources.
