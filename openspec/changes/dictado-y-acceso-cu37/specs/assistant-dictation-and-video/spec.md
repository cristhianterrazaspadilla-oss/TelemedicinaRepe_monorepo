## ADDED Requirements

### Requirement: Read and check a virtual appointment separately

An existence query SHALL return the real authorized appointment summary without a room button. A request to check or open the room SHALL revalidate the specific appointment using CU15. Only an available room SHALL return the exact authorized navigation action.

#### Scenario: Several authorized candidates
- **WHEN** more than one appointment matches
- **THEN** the assistant asks which one the participant means and retains the ordered candidates in signed context
- **AND** the next access turn checks the selected appointment and current clinic

#### Scenario: Future appointment previously identified
- **WHEN** the participant asks if they can enter a future appointment
- **THEN** the assistant states the reason without offering entrance or claiming the doctor is connected

### Requirement: Editable Spanish dictation

The authenticated assistant SHALL accept a bounded audio recording for transcription only. Angular SHALL preserve the current draft, append the transcription once, and wait for an explicit Send action.

#### Scenario: Stop recording and edit
- **WHEN** a user stops recording and receives a transcript
- **THEN** the transcript is editable in the shared composer and does not trigger a help or booking request

#### Scenario: Cancel or change session
- **WHEN** the recording is cancelled, the panel closes, the session or clinic changes, or a call opens
- **THEN** the microphone is released and any outdated result is discarded

#### Scenario: Dictate a booking confirmation
- **WHEN** a user dictates and submits a phrase asking to confirm a reservation
- **THEN** booking confirmation continues to require the explicit summary button
