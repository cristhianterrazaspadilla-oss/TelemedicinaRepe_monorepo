## ADDED Requirements

### Requirement: Authorized contextual help
The system SHALL provide authenticated users with versioned help and authorized destinations extracted from verified guides.

#### Scenario: User asks about a permitted feature
- **GIVEN** an authenticated user on an authorized screen
- **WHEN** the user asks about a feature covered by a verified guide
- **THEN** the system displays its verified steps and only authorized navigation actions.

#### Scenario: Provider fails or proposes unknown content
- **GIVEN** an authorized user and a bounded set of verified guides
- **WHEN** the provider fails or returns malformed, forbidden or arbitrary actions
- **THEN** only matching static guides or an honest clarification are shown.

#### Scenario: Insufficient scope
- **GIVEN** a question without a relevant guide or a screen outside the user's scope
- **WHEN** the user requests help
- **THEN** the system requests clarification or rejects the screen, without accessing clinical data.
