## ADDED Requirements

### Requirement: Camera as a source for the existing laboratory workflow
Each supported client SHALL offer camera capture with review or retry and keep file selection. Accepted photos SHALL follow the existing laboratory attachment and approval rules.

#### Scenario: Accept a photograph
- **WHEN** a photo is accepted
- **THEN** it becomes a candidate source file pending upload and medical approval
- **AND** only confirmed measurements are available to the existing evolution view

#### Scenario: A mobile camera returns a non-JPEG image
- **WHEN** the capture contains PNG bytes
- **THEN** the mobile client uses PNG metadata and the existing upload endpoint
- **AND** unsupported image signatures are rejected before upload
