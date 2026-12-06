## ADDED Requirements

### Requirement: Verified screen orientation

The system SHALL explain the purpose and documented actions of authorized screens, according to role, clinic and permissions, and distinguish related screens.

#### Scenario: Explanation from current screen
- **WHEN** an authenticated user asks what the current screen does
- **THEN** the response explains its purpose before presenting its actions

### Requirement: Bounded authorized reads

The system SHALL offer bounded read operations for appointments, the doctor's daily agenda, permitted document metadata and waitlist. It SHALL validate authorization on every turn and keep results outside the model prompt.

#### Scenario: Patient asks for the next pending appointments
- **WHEN** a patient asks for two upcoming pending appointments
- **THEN** the system returns at most two of the patient's own pending appointments in the current clinic, ordered by date, time and ID

#### Scenario: Follow-up and changing date
- **WHEN** an authenticated actor changes the date or asks for the next record
- **THEN** the backend revalidates the signed operation constraints and preserves the remaining filters

#### Scenario: Invalid provider action
- **WHEN** the provider suggests an unknown operation or out-of-scope identifier
- **THEN** the backend rejects it without executing an unauthorized operation

### Requirement: Reservation remains explicit

The system SHALL keep appointment confirmation gated by the existing CU38 confirmation button.

#### Scenario: Existing draft while consulting information
- **WHEN** a patient switches from booking to help to consult existing appointments or documents
- **THEN** the previously prepared booking may be resumed and no appointment is created by the help request
