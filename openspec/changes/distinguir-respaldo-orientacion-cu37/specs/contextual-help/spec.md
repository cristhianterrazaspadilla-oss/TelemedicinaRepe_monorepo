## ADDED Requirements

### Requirement: Independent introduction validation

The system SHALL validate the provider intent and guide identifiers independently of the introductory text. It SHALL show only brief non-operative introductions and build instructions and actions from verified guidance.

#### Scenario: Brief natural introductions
- **GIVEN** the provider returns a valid intent and authorized guides when applicable
- **WHEN** its introduction is a short greeting or invitation to consult the system
- **THEN** the assistant may display it while providing only verified instructions and actions.

#### Scenario: Reject unsafe or unusable introduction
- **GIVEN** a valid selection and an unsafe, missing or unusable introduction
- **WHEN** the assistant responds
- **THEN** it uses local copy and retains the authorized selection without announcing provider unavailability.

### Requirement: Classified assistance fallback

The system SHALL distinguish missing configuration, provider errors, timeouts, invalid formats, rejected intents, rejected guide identifiers and replaced introductions in application logs. It SHALL omit message content, credentials and personal data.

#### Scenario: Provider unavailable
- **GIVEN** an authorized user asks for help
- **WHEN** configuration is missing, the provider errors, or the call times out
- **THEN** the assistant uses verified local help where possible and indicates automatic guidance is unavailable.

#### Scenario: Provider output rejected
- **GIVEN** the provider returns an invalid format, intent or guide identifier
- **WHEN** that result is rejected
- **THEN** the assistant uses verified local help where possible and does not use rejected instructions or destinations.
