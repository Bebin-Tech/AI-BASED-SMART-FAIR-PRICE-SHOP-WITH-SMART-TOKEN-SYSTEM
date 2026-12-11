# SmartRation advanced modules

1. **Digital ration wallet.** The customer portal combines the existing authenticated entitlement and distribution APIs, including the existing printable receipts.
2. **Forecasts and slots.** The shop forecast projects next month's shortage assuming no new deliveries and using the expected stock left after this month's demand. The slot predictor compares weekday-and-hour medians with hourly medians on later service days. It uses the weekday model only if it improves mean absolute error across at least ten comparable holdout waits. Available slots need at least five relevant observations from a shop's most recent 2,000 records in the past 90 days. Booking capacity checks remain in the booking transaction. A controlled weekday-pattern test yielded 0.00 versus 4.57 minutes mean absolute error across 14 holdout waits. Production had one usable observation and zero comparable holdout waits at release verification.
3. **Audit and anomaly review.** Government administrators can inspect recent audit events and stock movements by shop. The review screen calculates flags for the latest 50 distributions and 50 stock movements. It compares quantities with a robust median and median absolute deviation estimated from 10 to 100 prior comparable records. It also flags repeat collection for the same ration card in one entitlement month. An administrator must dismiss or escalate each flag. The audit log records the reviewer, target, decision and timestamp. Flags are calculated on demand. Continuous monitoring and production accuracy measurement remain pending.
4. **Household representatives.** The ration card holder authorizes a separate active customer account using its account ID. The app limits grants to the registered household size minus the holder. Representatives can book and collect against the shared balance. The holder sees collection totals by account and representatives see their own collection records. Revocation cancels unconfirmed bookings and blocks subsequent QR verification and new distributions. This workflow records app authorization and shared allocations. Statutory eligibility and individual allocation rules require the applicable PDS policy and verified household data.
5. **Government intelligence and complaints.** Extend the existing district and shop reports with demand, shortage and geographic comparisons. Add complaint classification with operator overrides, overdue escalation and resolution metrics. Publish aggregates through an approval workflow.
6. **Bilingual assistant and accessibility.** Connect authenticated read-only tools to customer data. Evaluate Tamil and English answers and complaint classification on relevant examples. Add optional voice and text-size controls. Make the app installable and cache public assets without storing authenticated records offline.

## Government intelligence

The Government Intelligence view compares recorded distribution activity over the reporting API's default 30-day window. Selecting a district drills into its shops. The shop forecast uses the current entitlement month and the same recorded history as the existing forecasting module.

The map uses 38 Tamil Nadu districts from [geoBoundaries India ADM2, boundary IND-ADM2-76128533, 2021](https://www.geoboundaries.org/api/current/gbOpen/IND/ADM2/) under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). The bundled subset was projected and rounded for display. It is an adapted boundary data asset. Districts with other names remain selectable in the comparison list.

## Advanced complaints

When a customer leaves the category on Automatic, a local bilingual TF-IDF classifier suggests a category from curated Tamil and English examples. It abstains on weak or ambiguous matches, which enter the Other category. The original suggestion is retained separately. A customer can choose a category during submission and an authorized administrator can override it later, with the change recorded in the audit log.

Open and in-review complaints enter the overdue queue after 72 hours from submission. The threshold applies when the queue is read and cases are prioritized for shop admins and government admins within their existing scope. The analytics panel groups cases filed in the last 30 days by current category and status. Average time to first resolution uses the first recorded resolution response. The overdue total includes active cases from earlier dates as well. Classifier accuracy on production complaint text has not been measured.

## SmartRation Assistant

The assistant classifies one question at a time into token, stock, entitlement, or shop intent using a local Tamil and English TF-IDF model and curated examples. Answers come from fixed guidance or authorized database reads. The public page offers general guidance. A signed-in customer can view their own recent tokens and monthly allocation or look up an active shop and its current recorded stock. Unclear questions return a prompt to try a supported topic.

Microphone input uses the browser's speech recognition service. Customers review the transcript before submitting it. Reading answers aloud uses a matching on-device voice when available. Text input and output are available independently of browser voice support. Classifier accuracy on production questions and physical microphone performance have not been measured.

## Installable app and accessibility

Accessibility settings are available before and after sign-in. The selected language, 125% large text option and low-bandwidth preference are saved on this browser. Low-bandwidth mode omits the interactive map and charts while keeping data tables, slows background notification checks, and reduces motion. Booking, stock updates and other transactions still use the online APIs.

Install SmartRation through its settings page when the browser offers an installation prompt, or from the browser menu. On iPhone, use Add to Home Screen from the Share menu. The service worker caches a bilingual offline notice and a bounded set of public build assets. Account pages are fetched from the network, and authenticated API data and receipts are excluded from the offline cache.

## Audit downloads and public transparency

Government administrators can download an audit CSV for up to 90 days in India Standard Time. The report includes event, actor and target identifiers, omits routine login and logout events, and records the download in the audit log. Narrow a range that exceeds 10,000 matching events.

Public statistics come from a separate approved snapshot table. The approval preview accepts completed months within the past year and requires at least ten distinct ration cards with recorded distributions. Service-wide receipt and participating-shop counts round down to multiples of five. Participating-shop counts below five are withheld. The public API exposes the month and those two aggregate fields. Administrators can withdraw a published snapshot, and the app keeps its publication record to prevent releasing a revised count for the same period.

The API project runs a Vercel cron on the first day of each month at 03:00 UTC (08:30 IST, subject to Vercel's scheduling window). Set a sensitive production `CRON_SECRET` on the API project before deploying. The check uses the same eligibility rules as the preview and sends each active Government Admin one in-app notification per eligible month. The notification opens the corresponding review month. Publication still requires a Government Admin to approve the snapshot manually.
