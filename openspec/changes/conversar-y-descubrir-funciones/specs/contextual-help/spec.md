## ADDED Requirements

### Requirement: Bounded contextual conversation

The system SHALL orient authenticated users using the current screen and up to three recent authorized topics bound to the authenticated session and clinic. It SHALL recheck permissions on every turn and SHALL keep instructions and destinations anchored in verified guides.

#### Scenario: Follow-up after a verified topic
- **GIVEN** a physician authorized for laboratory results and an unexpired context for that topic
- **WHEN** the physician asks how to enter without repeating the topic name
- **THEN** the assistant explains the applicable entry point or offers its authorized navigation action.

#### Scenario: Ambiguous reference
- **GIVEN** two authorized topics fit the current request
- **WHEN** the user does not identify which one to use
- **THEN** the assistant asks which one and offers the verified topics as choices.

#### Scenario: Session, clinic or permission changes
- **GIVEN** a topic selected in an earlier scope
- **WHEN** the user switches session or clinic, or the guide ceases to be authorized
- **THEN** the earlier topic is discarded and the current scope controls the response.

### Requirement: Authorized discovery and actions

The system SHALL present a short welcome and at most three initial suggestions. Additional verified functions SHALL be available on request. The system SHALL distinguish explanation, navigation and entry into the existing booking flow. Model output SHALL be validated before it influences any action.

#### Scenario: Discover functions as authenticated user
- **GIVEN** a verified role and its permissions
- **WHEN** the user opens the assistant or asks what it can do
- **THEN** the response offers only relevant authorized functions with a way to discover more.

#### Scenario: Provider fails or proposes forbidden output
- **GIVEN** a request for a verified system function
- **WHEN** Gemini is unavailable or returns an unknown action, identifier or unsupported output
- **THEN** static help remains usable and the response identifies that fallback.
