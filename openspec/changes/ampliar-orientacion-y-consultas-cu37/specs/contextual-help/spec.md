## ADDED Requirements

### Requirement: Verified screen orientation

The system SHALL explain the purpose and documented actions of authorized screens, according to role, clinic and permissions, and distinguish related screens.

#### Scenario: Explanation from current screen
- **WHEN** an authenticated user asks what the current screen does
- **THEN** the response explains its purpose before presenting its actions

### Requirement: Separate greetings from capability discovery

The system SHALL distinguish panel welcome, social greeting, capability discovery and substantive help requests. It SHALL preserve the valid query context and any booking while handling a greeting.

#### Scenario: Opening the panel or greeting
- **WHEN** an actor opens the assistant or sends a standalone greeting
- **THEN** the response is brief and contains no catalog actions or pagination
- **AND** explicit Help and permitted Booking controls stay available

#### Scenario: Asking what the assistant can do
- **WHEN** an actor asks about capabilities or selects Help
- **THEN** the response summarizes the capabilities authorized in that session and offers useful example questions and authorized suggestions

#### Scenario: A greeting precedes a request
- **WHEN** an actor greets and asks a concrete question in the same turn
- **THEN** the assistant answers the question using its normal rules

### Requirement: Grounded guidance and quick access

The system SHALL resolve the subject independently of access, distinguish guidance from a read and offer navigation only for authorized subjects.

#### Scenario: Conceptual question about a readable feature
- **WHEN** the actor asks what a catalogue feature means, how it works or what it is for
- **THEN** the assistant answers with verified guidance and does not read personal records

#### Scenario: The requested feature is restricted
- **WHEN** an actor asks about a known feature they cannot access
- **THEN** the assistant names the access restriction without substituting someone else's authorized feature

#### Scenario: A comparison has partial access
- **WHEN** the actor compares two documented features and one is restricted
- **THEN** the assistant may compare public purposes but links only to authorized features

#### Scenario: Opening quick access
- **WHEN** an actor opens the panel
- **THEN** authorized shortcuts appear outside the history without resetting the query or the booking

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

#### Scenario: A natural paraphrase asks for an authorized read
- **WHEN** the provider identifies a registered read from the actor's paraphrase without a local vocabulary match
- **THEN** the server validates its operation, scope and parameters and executes the read only if they are applicable
- **AND** an explicit write request cannot be interpreted as a read

#### Scenario: A negated state cannot become an inclusive state filter
- **WHEN** an actor asks for appointments excluding an appointment status or an unsupported payment filter
- **THEN** the server asks for an explicit positive appointment status without querying records

#### Scenario: A short answer resolves a pending filter
- **WHEN** an actor supplies only the date or positive status requested by a previous clarification
- **THEN** the server resumes the signed operation with its other verified filters and revalidates scope before querying

#### Scenario: The next page is exhausted
- **WHEN** an actor asks for the next result after viewing records and there are no more for those filters
- **THEN** the server explains that the current query is exhausted, retains the same date and filters and offers the authorized listing

#### Scenario: Open the current listing by text
- **WHEN** an actor asks to open the complete listing
- **THEN** the server offers the same authorized destination and filters as the current query
- **AND** if the context or a required filter is missing, it asks for the missing information

### Requirement: Reservation remains explicit

The system SHALL keep appointment confirmation gated by the existing CU38 confirmation button.

#### Scenario: Existing draft while consulting information
- **WHEN** a patient switches from booking to help to consult existing appointments or documents
- **THEN** the previously prepared booking may be resumed and no appointment is created by the help request
