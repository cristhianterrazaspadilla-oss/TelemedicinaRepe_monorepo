## ADDED Requirements

### Requirement: Safe transition between help and booking

The authenticated assistant SHALL allow eligible patients to enter CU38 from an explicit natural request or an authorized suggestion. Help SHALL preserve a booking in progress and offer an explicit return to it, with usual expiration still enforced.

#### Scenario: Start from text or a suggestion
- **GIVEN** a patient eligible to reserve in the active clinic
- **WHEN** the patient requests a consultation or chooses the booking suggestion
- **THEN** the existing CU38 conversation gathers preferences and searches available slots when complete.

#### Scenario: Ask for help while preparing a booking
- **GIVEN** a patient with a booking in progress
- **WHEN** the patient switches to help
- **THEN** the UI indicates the incomplete booking and offers to resume it without confirmation or silently discarding it.

#### Scenario: Distinguish preference replies from a help request
- **GIVEN** a patient with a booking in progress
- **WHEN** the patient answers with a preference, requests guidance about another function, or mentions a topic without a clear request
- **THEN** the interface sends the preference to CU38, pauses for a clear help request, or locally asks for clarification, respectively, while preserving the booking.

#### Scenario: Resume an unavailable conversation
- **GIVEN** a paused booking
- **WHEN** resuming by button or text returns a missing or expired conversation from the read endpoint
- **THEN** the UI removes its local ID and offers to start again without automatically creating a conversation or confirming an appointment.
- **AND** a proposal or revision conflict still offers to refresh the current booking.

#### Scenario: Text cannot confirm a proposal
- **GIVEN** a valid proposal
- **WHEN** the patient types that they want to confirm
- **THEN** the system does not create an appointment and requires the explicit button for the current proposal.

#### Scenario: Accessible chat
- **GIVEN** an open panel on desktop or a 360–390 px screen
- **WHEN** the user sends a turn or reads earlier messages while waiting
- **THEN** the input and processing status remain available, simultaneous requests are prevented, and unread replies can be reached by keyboard.
