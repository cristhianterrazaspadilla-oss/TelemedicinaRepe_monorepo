## ADDED Requirements

### Requirement: Booking authorization
The system SHALL resolve the patient's identity from the authenticated user and selected clinic, validate staff references in their clinic, and restrict a clinician to their own appointments.

#### Scenario: Changing the patient identifier
- **GIVEN** an authenticated patient with a clinic record
- **WHEN** they supply a different patient identifier during creation or update
- **THEN** the API returns 403 and leaves the appointment data unchanged

#### Scenario: Historical appointment points to a patient outside the clinic
- **GIVEN** a copied appointment whose patient's record has no clinic or belongs to another clinic
- **WHEN** staff open the list or access the appointment directly
- **THEN** the system hides the appointment from the list and returns 404 for direct access or mutation

### Requirement: Transactional schedule validation
The system SHALL validate CU25 bookings and reschedules against the authorized agenda and prevent overlapping bookings for a clinician, including bookings at different clinics using the same clinician. Adjacent appointments SHALL be accepted.

#### Scenario: Overlapping reservations submitted concurrently
- **GIVEN** two valid slots that overlap for the same clinician
- **WHEN** clients reserve them concurrently
- **THEN** one reservation commits and the other returns 409

#### Scenario: Existing appointment with unknown duration
- **GIVEN** a non-cancelled appointment dated on the requested day whose interval is missing or invalid
- **WHEN** a client checks or attempts to book a slot for that clinician and day
- **THEN** the system reports unavailable without assigning a duration to the existing appointment
