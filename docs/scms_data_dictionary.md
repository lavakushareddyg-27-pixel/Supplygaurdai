# SCMS data dictionary

All columns below are in source order. Types describe the observed contents of the CSV. The file retains its original text and formatting. Timing notes are hypotheses for a PO-release scoring point and require confirmation against operational snapshots. See the [observed profile](scms_profile.json) for blank, distinct, numeric, and date counts.

| Column | Logical type | Meaning | Availability or use |
| --- | --- | --- | --- |
| ID | Integer | Source row identifier | Audit only |
| Project Code | Identifier text | Program project code | Candidate if recorded at cutoff |
| PQ # | Identifier text | Price quotation reference or workflow marker | Link records if available |
| PO / SO # | Identifier text | Purchase or sales order reference | Group and trace orders |
| ASN/DN # | Identifier text | Advance shipment notice or delivery note reference | Group shipments. Timing may follow PO release |
| Country | Text | Destination country label | Candidate if destination known |
| Managed By | Text | Managing program office | Candidate if assigned |
| Fulfill Via | Text | Fulfilment channel | Candidate if committed |
| Vendor INCO Term | Text | Trade term label for the vendor arrangement | Candidate if contracted |
| Shipment Mode | Text | Recorded transport mode or N/A | Use only a plan known at the cutoff |
| PQ First Sent to Client Date | Date text | Initial quotation sent date or workflow marker | Use only if captured before cutoff |
| PO Sent to Vendor Date | Date text | Order transmitted date or workflow marker | Possible cutoff anchor for eligible rows |
| Scheduled Delivery Date | Date text | Delivery date scheduled in this extract | Requires original schedule version at cutoff |
| Delivered to Client Date | Date text | Recorded actual delivery date | Outcome only |
| Delivery Recorded Date | Date text | Date the delivery was recorded | Post-outcome, exclude from predictors |
| Product Group | Text | Broad commodity group | Candidate from the original order |
| Sub Classification | Text | Commodity subgroup | Candidate from the original order |
| Vendor | Text | Supplier or vendor name as recorded | Candidate if selected. Resolve names before grouping vendors |
| Item Description | Text | Commodity and pack description | Candidate from the original order |
| Molecule/Test Type | Text | Active ingredient or test type label | Candidate from the original order |
| Brand | Text | Brand or generic label | Candidate from the original order |
| Dosage | Text | Dose or strength string, sometimes N/A | Candidate from the original order |
| Dosage Form | Text | Product or test form | Candidate from the original order |
| Unit of Measure (Per Pack) | Integer | Number of base units per pack | Candidate if pack configuration known |
| Line Item Quantity | Integer | Quantity recorded for the line | Use original ordered quantity if available |
| Line Item Value | Decimal | Commodity line amount in the export | Use only the committed amount known at cutoff |
| Pack Price | Decimal | Price per pack | Candidate if contracted |
| Unit Price | Decimal | Price per base unit | Candidate if contracted |
| Manufacturing Site | Text | Recorded production site or description | Candidate if fixed at cutoff |
| First Line Designation | Text | Yes/No flag identifying a first line | Reporting flag. Exclude until semantics and timing are verified |
| Weight (Kilograms) | Decimal or text | Weight, cross-reference or capture note | Exclude realized weight and references |
| Freight Cost (USD) | Decimal or text | Freight charge or accounting/cross-reference note | Exclude final costs and references |
| Line Item Insurance (USD) | Decimal | Insurance amount if reported | Exclude finalized amounts |

The field meanings are working interpretations of the source headers and values. The referenced catalogue and mirror establish scope and provenance separately. [Dataset details](dataset_details.md)
