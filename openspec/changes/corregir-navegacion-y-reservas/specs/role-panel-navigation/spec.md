## ADDED Requirements

### Requirement: Panel and authorized navigation
The system SHALL show a role-appropriate panel entry at desktop and narrow widths and retain its layout when navigating its main functions. It SHALL distinguish administrative clinic registration from institutional management and retain compatible URLs.

#### Scenario: Reports opened from the sidebar or a saved link
- **GIVEN** an active clinical administrator with an authorized clinic
- **WHEN** they choose Reportes or open `/analitica` with query parameters and a fragment
- **THEN** the reports page loads at `/admin/reportes` with the existing filters and tools, the panel, and one visible header
- **AND** the legacy link preserves the query parameters and fragment

#### Scenario: An unauthorized role opens reports
- **GIVEN** a user with a role other than clinical administrator
- **WHEN** they open either reports URL
- **THEN** the system SHALL apply the existing access restrictions

#### Scenario: Opening a document from a list
- **GIVEN** a staff user in the panel or a patient in Mis documentos
- **WHEN** they open a document and return
- **THEN** they remain in the corresponding staff or personal document flow
