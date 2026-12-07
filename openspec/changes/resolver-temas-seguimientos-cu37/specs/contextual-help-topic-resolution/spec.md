## ADDED Requirements

### Requirement: Resolve qualified subjects before permissions and operations

CU37 SHALL distinguish an organization's enrollment request from a request for a waiting-list slot. It SHALL recognize equivalent constructions in catalog names and revalidate each destination for the current role and clinic.

#### Scenario: Patient reads their waiting list
- **WHEN** a patient asks whether they have one or more requests on the waiting list
- **THEN** CU37 returns only the authorized CU07 records or a valid empty response

#### Scenario: Equivalent laboratory wording
- **WHEN** the doctor asks how to access laboratory results using the contracted preposition
- **THEN** CU37 offers the authorized catalog guide and destination without reading clinical results

### Requirement: Ground generic access follow-ups

An access reference without a subject SHALL resolve against the verified subject or operation in the signed session context. A proposal from the language model alone SHALL NOT establish a videoconsultation as its referent.

#### Scenario: Access reference without a topic
- **WHEN** a user asks how to enter after an unresolved turn or in a new conversation
- **THEN** CU37 asks which function they mean without reading records

#### Scenario: Context is a specific videoconsultation
- **WHEN** the authenticated participant asks whether they can enter after querying their videoconsultation
- **THEN** the existing exact appointment and room checks are performed again
