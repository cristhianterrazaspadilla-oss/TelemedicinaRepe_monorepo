## ADDED Requirements

### Requirement: Preserve reliable booking preferences
The system SHALL preserve reliably recognized preferences and separate explicit indifference, missing values, ambiguous input, and provider failure.

#### Scenario: Spanish date and coordinated preferences
- **GIVEN** a patient asking for a consultation on a Spanish date with year
- **WHEN** the message explicitly accepts any specialty, time band and modality
- **THEN** the system preserves all four values, searches availability, and requires explicit slot selection and confirmation.

#### Scenario: Ambiguous date or provider fallback
- **GIVEN** saved booking preferences and a new message
- **WHEN** only some fields are clear or the provider cannot validate the message
- **THEN** reliable values remain available, only unresolved fields are requested, and the manual form is available with a fallback notice when applicable.

### Requirement: Visible booking feedback
The panel SHALL show processing, serialize user requests and indicate new replies without moving a reader away from older messages.

#### Scenario: Reply arrives while browsing previous messages
- **GIVEN** a reader above the end of the conversation
- **WHEN** a response arrives
- **THEN** the panel keeps the scroll position and offers a button to reach the reply.

#### Scenario: Patient follows the latest messages
- **GIVEN** a patient following the end of the panel
- **WHEN** a response arrives
- **THEN** the response is brought into view and slot cards identify doctor, specialty, service and duration.

### Requirement: Explicit preference changes invalidate outstanding proposals
The system SHALL invalidate the outstanding proposal and its options when the user requests a change to a booking preference.

#### Scenario: Replacement value is missing
- **GIVEN** an active proposal and a request to change a specific preference without a new value
- **WHEN** the booking assistant receives the message
- **THEN** it clears the requested preference, preserves all other preferences, and asks only for its replacement
- **AND THEN** attempting to confirm the previous proposal is rejected.

#### Scenario: Valid replacement value is provided
- **GIVEN** an active proposal and a request with a valid replacement preference
- **WHEN** the booking assistant receives the message
- **THEN** it searches again with the replacement and the other saved preferences
- **AND THEN** the previous proposal remains invalid.
