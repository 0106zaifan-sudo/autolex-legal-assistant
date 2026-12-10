# AutoClaim Review V1.0 cross-document acceptance

This record was produced on 2026-12-09 from the latest work branch HEAD. The repository does not contain the four user-named `澄岳 S7` PDFs, so the run uses equivalent in-memory native-text PDFs with the same model, claims, conditions, and filenames. No user business files were added to the repository.

## Sequential review results

| Stage | Inputs | Attachments in report | Reference checks | Categories | Extracted facts |
| --- | --- | ---: | ---: | --- | ---: |
| 1 | `01_澄岳S7_上市宣传海报.pdf` | 0 | 0 | — | 0 |
| 2 | 01 + `02_澄岳S7_产品技术参数.pdf` | 1 | 2 | CLTC range, driver duty | 3 |
| 3 | 01 + 02 + `04_澄岳S7_辅助驾驶功能说明.pdf` | 2 | 3 | CLTC range, driver duty | 4 |
| 4 | 01 + 02 + 04 + `03_澄岳S7_购车活动细则.pdf` | 3 | 5 | CLTC range, driver duty, price conditions, charging rights | 4 |

The final report retained page 1, line numbers, and exact supporting excerpts for every reference check. The 800/620 CLTC values are reported as a configuration-scope discrepancy pending human confirmation. The L2 driver-monitoring difference is linked to the attachment wording. The price and charging findings retain the financing, eligibility, quota, and five-year conditions. Missing proof is not promoted to a violation.

The continuous chat path was also covered by the existing API regression. A second review receives the original primary material and existing attachments plus the new attachment, returns a new report ID, and sets `supersedes_report_id` to the prior report. Case mismatch, changed primary material, incomplete old attachments, and cross-case report tokens fail closed.

## Browser evidence

The existing Playwright acceptance suite passed at 1440px, 1366px, and 390px. It covered new conversation, history restoration, primary/supporting attachment upload, drag and drop, report opening, original-image positioning, HTML/JSON/PNG exports, image OCR consent denial, and mock-provider report follow-up authorization.

- `1440-welcome.png` shows the desktop workspace and sidebar.
- `1366-report.png` shows the single legal report with source highlighting and legal bases.
- `390-pdf-report.png` shows the mobile report and original-material locator.

The mock-provider run is separate from the offline rules run. No real DashScope credential was used during acceptance.
