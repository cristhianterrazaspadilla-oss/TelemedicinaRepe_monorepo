## ADDED Requirements

### Requirement: Discover exact virtual appointments

The assistant SHALL list authorized virtual appointments from the active clinic for the authenticated patient or assigned doctor. It SHALL present the real appointment status and schedule without activating media or creating a session.

#### Scenario: Several eligible virtual appointments
- **WHEN** the participant asks for their next videoconsultations
- **THEN** the assistant presents separately selectable authorized appointments
- **AND** a follow-up preserves the active virtual appointment search

### Requirement: Controlled entry and isolated signaling

The room SHALL revalidate the exact appointment, clinic, participant, modality, confirmation and scheduled window before entry. Presence and WebRTC signals SHALL be scoped to a single appointment.

#### Scenario: Appointment changes after an assistant turn
- **WHEN** the appointment is cancelled or no longer eligible before entry
- **THEN** the existing screen prevents entry and shows the current reason

#### Scenario: Participant opens the authorized room
- **WHEN** the participant explicitly opens the existing room during its eligible window
- **THEN** only that appointment uses the existing presence and signaling transport
