## ADDED Requirements

### Requirement: Authorized laboratory guides
The system SHALL offer versioned laboratory guides only when the user meets the existing role, clinic and permission requirements of the corresponding feature.

#### Scenario: Results guide and report fallback
- **GIVEN** an authorized staff user
- **WHEN** the user asks about laboratory results or reports and the provider is unavailable
- **THEN** the system returns matching static guidance for the authorized feature.

#### Scenario: No selected result or patient
- **GIVEN** an authorized physician asking about measurement review or evolution
- **WHEN** the assistant provides a navigation action
- **THEN** it points to the verified results list and explains how to select the context in the application.

#### Scenario: Multiple laboratory intents
- **GIVEN** multiple authorized laboratory functions matching a question
- **WHEN** the user asks for help
- **THEN** the assistant asks which function is intended and shows only authorized options.
