## ADDED Requirements

### Requirement: Consent and transcript for a virtual consultation
The system SHALL require the two authenticated participants to opt in. Each client SHALL capture only its own microphone. The server SHALL scope segments to the exact session, reject stale consent and deduplicate retries.

#### Scenario: Consent is withdrawn during transcription
- **WHEN** either participant disables consent
- **THEN** the call remains active and stale segments are rejected

### Requirement: Doctor confirms the draft
The system SHALL create a reviewable draft from the available transcript after the call. The patient SHALL see the summary only after the assigned doctor confirms its current revision.

#### Scenario: Patient opens an unconfirmed result
- **WHEN** the patient requests the completed virtual consultation
- **THEN** the transcript may be shown and the unconfirmed summary is withheld

### Requirement: Chronological segments and capture ownership
The system SHALL preserve the authenticated participant, device sequence and approximate shared capture interval. Intervals that may overlap SHALL be identified as such. A client SHALL stop participating when its capture ownership or bilateral consent changes.

#### Scenario: Uploads arrive out of order or overlap
- **WHEN** two authorized participants upload overlapping or delayed segments
- **THEN** the transcript uses the approximate session capture time, indicates uncertain overlaps and includes each accepted segment once

### Requirement: Pending segments at room close
The system SHALL reject newly submitted fragments after closure. Already accepted fragments SHALL resolve within a bounded period, subject to the capture permission at acceptance and no subsequent revocation. Draft generation SHALL wait for these results or their expiry.

#### Scenario: The provider is still transcribing when the room closes
- **WHEN** the doctor finalizes a room with a fragment already accepted by the server
- **THEN** the call closes, the transcript reports pending work and the draft can use the fragment once it is available

#### Scenario: Consent is withdrawn while the provider is processing
- **WHEN** consent is revoked before a pending fragment is committed
- **THEN** that fragment is discarded and cannot enter the summary

#### Scenario: TURN is configured without credentials
- **WHEN** a client requests the existing ICE configuration and a TURN server lacks a username or credential
- **THEN** the server omits that TURN entry and returns the available STUN entries

### Requirement: Authenticate media configuration
The ICE configuration SHALL require an authenticated app session. Its response SHALL be private and not cacheable.

#### Scenario: An anonymous client requests relay configuration
- **WHEN** a client requests ICE configuration without an authenticated session
- **THEN** it receives a 401 and no relay credentials
