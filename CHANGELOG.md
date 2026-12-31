# Changelog

## 0.2.15

- Treat typeset spaces like ordinary spaces for dates, NER, addresses, identifiers and browser money extraction. Keep the original text, character offsets and line breaks.
- Join numbered street names, postal codes, towns and optional Estonian country names, including line-wrapped localities.

## 0.2.14

- Parse grouped BCE years, Roman centuries, half centuries and standalone Estonian seasons. Distinguish ages from calendar years.
- Recognise numbered Estonian street abbreviations and postal headers with a blank line.
- Browser money extraction handles alternative sums and shared scales across “kuni” ranges.

## 0.2.13

- Keep the next numbered day in Estonian calendar lists from being read as a two-digit year, including wrapped ordinals.

## 0.2.12

- Use the pinned upstream Rapido ONNX and CRF export for Russian.
- Compare Estonian case variants against witnessed organisation names instead of a list of institutions.
- Join administrative address tails, financial years, month ranges and wrapped URLs. Reduce product-code and .NET false positives.

## 0.2.11

- Keep numeric table rows and mark amounts out of Estonian dates. Read day-first written dates and classify gazette and invoice cues.
- Extend source-backed historical street and apartment spans. Group spelling variants conservatively and ignore isolated organisation initials.
- Browser structured recogniser: read mixed thousands separators, fractional pennies and separate note denominations. Exclude apartment numbers following a house number.

## 0.2.10

- Add multilingual archival event cues, Estonian historical half-years and
  clock ranges, and exclude statutory section numbers from date recognition.
- Parse historical mark-and-penny expressions as single amounts and retain
  equivalent written and numeric ledger forms as one source mention.

## 0.2.9

- Recognise archival Estonian opening hours, recurring weekdays, wrapped day lists and labelled calendar fields.
- Improve local event cues for gazette editions, meetings, decisions, signatures, conflicts and deadlines.
- Require a Luhn checksum and a supported network format for payment-card candidates. Expose all possible networks on the span and through `payment_card_networks`.
- Group witnessed Estonian case variants when the rest of the name agrees.

## 0.2.8

- Identify supported ISBN registration agencies without a range file.
- Recognise numeric dates with a shared year and decades expressed within a
  named century. Require separators in Estonian BCE abbreviations to avoid
  reading OCR line numbers beside ordinary words as dates.
- Normalize country names and supported case forms in Estonian, Finnish, Latvian,
  and Russian against bundled Unicode CLDR territory names.

## 0.2.7

- Parse Estonian half-years, early and late months, seasons, semesters,
  shorthand year ranges and weekday dayparts. Preserve uncertain editorial
  relative dates instead of binding them to an unrelated archival date.
- Keep surname-first roster lines separate and reconstruct floor-bearing
  street spans without treating the floor as part of the building number.
- Recognise shared monetary units, directional amounts and abbreviated
  subsequent sums in Estonian prose.
- Expose checksum validation and caller-supplied ISBN range-file decoding
  without adding a network dependency.

## 0.2.6

- Index explicit numeric year anchors without altering month-led and quoted
  archival date grammars. Expand Estonian partial dates, shared years,
  inflected months and intervals.
- Recognise ISBN-10 and ISBN-13 using checksums, and detect Estonian service
  phone numbers when phone context is present.
- Recognise written Estonian amounts and ranges in millions or billions,
  normalise numbered street addresses, and link witnessed organisation initials.
- Keep name recognition on the prose between the endpoints of a recognised
  duration; only the witnessed endpoint ranges mask model spans.
- Report address combining only when a reconstruction actually replaced or
  extended a recognised span, so hosts can tell whether postal joins ran.
- Check the browser accelerator input against its UTF-8 byte budget.
- Move the browser date-extraction progress cue to its real position after
  inference and add a closing identifier-scan cue.

## 0.2.5

- Read historical Finnish abbreviated month, day and year forms and Estonian
  registry dates without splitting their fields or mistaking roster names for dates.
- Merge numbered Estonian street addresses with attached locality tags.
- Parse OCR-split kroon amounts, written rubles and historical kopeck variants;
  count an agreeing written/printed amount just once.

## 0.2.4

- Parse compact, wrapped and spelled-out Estonian dates, same-year intervals,
  archival month qualifiers, and year-bearing register identifiers more safely.
- Recognise archival written and repeated money, Finnish markka denominations,
  and Latvian lats, clocks, institution names and address markers.

## 0.2.3

- Parse archival Estonian dates with old weekday spellings, AM/PM markers,
  inflected deadline fields, academic/financial years, and wrapped ranges.
- Recognise abbreviations from Finnish and Latvian legal-gazette OCR, and
  retain source spans for historical monetary fractions, minor units and ranges.

## 0.2.2

- Recognize archival date lists, split office hours, and verified paired
  calendar dates without treating numbered name lists as dates.
- Preserve the two date endpoints when a duration includes intervening prose.
- Recognize more historical money formats, recover partial postal addresses,
  and keep unrelated address lines separate.
- Expand PyPI metadata for the supported languages, environments, platforms,
  and Pyodide integration.

## 0.2.1

- Reassemble more archival address layouts, including post office boxes,
  named properties and detached address fields, without merging across blank lines.
- Recognize more Estonian date punctuation, shared days and clock ranges.
  Standalone clocks and weekdays retain their source offsets without an inferred date.
- Recognize historical crown and mark amounts with minor units and explicitly
  labelled local telephone exchange numbers without guessing a modern country code.

## 0.2.0

- Preserve physical line boundaries in archival postal blocks, accept more
  international address layouts, and keep adjacent addresses separate.
- Repair street names mislabelled as people when a street designator, building
  number, and recognised locality corroborate the address.
- Recognize archival Estonian dates such as `6. näärikuul 1949` and
  `5,IV.1949`.

## 0.1.9

- Add conservative `group_names` and indexed Finnish case-form matching.
- Combine split postal addresses into source-backed LOCATION spans on
  native Python and in the browser, with a separate address lookup string.
- Resolve relative day words from a prior full date or explicit caller
  reference. Recognize Estonian archival slash dates, clock ranges, and
  crown amounts marked `kr.`.

## 0.1.8

- Reuse an index of numeric candidate positions across date grammars and
  reduce historical OCR normalization work while retaining source offsets.
- Share the Rust date index and core PII scanner with Pyodide through an
  optional Wasm asset. Keep the universal Python fallback.
- Allow server callers to supply a reusable process pool for date and PII batches.
- Validate pull requests and release tags without rebuilding again on merge.
- Reuse unchanged browser NER windows in the same model worker, and remove
  redundant tokenization and native tokenizer-to-Python copies.
- Recognize more Estonian shared-field periods, Finnish archival dates and
  decades, and Finnish crown amounts such as `40 kruunua`.

## 0.1.7

- Recognize Russian decade and year ranges and times following dates.
- Restore Estonian archival month inflections, common OCR variants, shared
  month ranges without a year, and verified Julian/Gregorian date pairs.
- Recognize historical marks and pennies, inflected ruble amounts, banknote
  denomination lists, and business/VAT codes joined to their labels by OCR.
- Avoid counting denominations as coordinates and reject more version and
  punctuation lookalikes in IP recognition.

## 0.1.6

- Recognize wrapped year ranges, shared-month date lists and ranges, isolated
  year headings with fractional clock times, and Estonian centuries.
- Recognize Finnish ranges such as `vuodesta 1986 vuoteen 1991 asti`.
- Use PERSON spans to identify parenthesized lifespans, including Estonian
  apostrophe-linked case endings.
- Recognize forints and francs in browser extraction, and avoid treating
  wrapped year markers or recognized dates as telephone numbers.
- Use the pinned Rapido FP32 ONNX export and its trained CRF for default
  Russian desktop NER, matching the browser model.

## 0.1.5

- Match FinBERT's WordPiece boundaries for unknown, punctuation, and CJK
  tokens. Report unaligned chunks without guessing offsets or throwing away
  the rest of the document's results.

## 0.1.4

- Browser FinBERT now downloads the pinned FP32 ONNX export from the official
  Kansallisarkisto model repository. The underlying checkpoint is unchanged.

## 0.1.3

- Browser NER fetches its separately hosted, pinned FP32 exports; Russian uses
  Rapido with the learned CRF decoder.
- Added wheel-delivered OCR-aware money, URL, banking, document and phone
  recognition, date event cues, and masking hints for dates. Source offsets
  stay in Unicode code points.

## 0.1.2

- Added a browser extraction API and a wheel-bundled FP32 ONNX engine.
  Browsers fetch the weights from an operator-configured model host.
  CPU fallback keeps full precision.

## 0.1.1

- Added a universal pure-Python wheel alongside the Rust-accelerated wheels.
  Both PII scanners use the same candidate patterns and span contract.
- Added `teave.PII_BACKEND` to report which scanner is installed.

## 0.1.0

- Typed, offline-first text indexing API for Estonian, Finnish, Latvian and Russian.
- Historical and contemporary date recognition from TeXplorer.
- Rust PII matching and ordered parallel batch scanning; region-aware phone matching.
- Optional FP32 NER with pinned, verified upstream checkpoint downloads and
  local PyTorch inference. A local FP32 ONNX adapter supports Rapido CRF decoding.
- Shared multilingual year-marker structure with per-language vocabulary.
- Platform wheels, source archive, CI and a version-tagged Trusted Publishing workflow.
