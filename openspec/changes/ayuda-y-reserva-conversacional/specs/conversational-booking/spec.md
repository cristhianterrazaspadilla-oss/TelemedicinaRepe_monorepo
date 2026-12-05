## ADDED Requirements

### Requirement: Scoped booking proposal
The system SHALL prepare a time-limited proposal for an authenticated patient from real appointments availability, scoped to the patient's user, clinic and session.

#### Scenario: Patient prepares their own proposal
- **GIVEN** a patient and an incomplete set of booking preferences
- **WHEN** they provide the specialty, date, time band and modality and select a returned option
- **THEN** the proposal shows date, time, timezone, clinician, service and price without holding the slot.

#### Scenario: Proposal expires or preferences change
- **GIVEN** a patient with a prior proposal
- **WHEN** they confirm after expiry, modify preferences or use another session or clinic
- **THEN** the stale or unauthorized proposal cannot create a booking.

### Requirement: Atomic confirmation
The system SHALL book only after explicit confirmation of the current proposal and SHALL return the persisted booking receipt on a retry.

#### Scenario: Slot is taken or confirmation is retried
- **GIVEN** a valid proposal and a patient session
- **WHEN** the slot is taken before confirmation or the same confirmation is sent twice
- **THEN** the system returns a scheduling conflict or the original receipt, respectively, using CU25.
- **AND** confirmation does not pay the appointment.
