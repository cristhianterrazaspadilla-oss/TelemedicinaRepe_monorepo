## ADDED Requirements

### Requirement: Traceable extraction and review
The system SHALL extract draft measurements from an authorized CU11 laboratory report and persist a recoverable job before invoking the provider.

#### Scenario: Review an extracted report
- **WHEN** a clinician opens an incorporated report and starts extraction
- **THEN** the job can be reloaded with its draft, source and outcome
- **AND** an unverified patient match requires authorized resolution before confirmation.

#### Scenario: Concurrent confirmation or correction
- **WHEN** the user confirms reviewed rows or rectifies a measurement with a reason
- **THEN** the operation uses the expected revision and retains at most one current version per measurement.
- **AND** retries preserve the existing outcome and correction retains the previous version.
