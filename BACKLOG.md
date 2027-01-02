# Development backlog

Keep this list ordered by concrete user value. Recheck current code and existing issues before starting a task; entries are not a daily activity quota.

## Pending

No additional task has been independently verified and prioritized yet. Inspect current code, user reports and existing issues before adding the next focused task; do not add speculative work to fill a quota.

## Delivered: reject conflicting record-count flags

Reject `--require-records --expect-records 0` before input access in plain and
gzip modes. The flags impose incompatible constraints, and waiting for EOF
can delay diagnosis in pipelines. Positive expected counts still work with
`--require-records`.

## Delivered: validate object-only JSON Lines imports

A record such as `null` is valid JSON Lines but cannot serve as an object row.
The opt-in `--objects-only` check rejects the first non-object and reports its
line number. Reviewed plain and gzip paths, count output and line limits.

## Delivered: verify JSON Lines export counts

A syntactically valid prefix of an export passes plain validation and `--require-records`.
Use `--expect-records N` with an upstream count to catch missing or extra records in
one pass. Reviewed plain and gzip counting, argument errors and output timing.
Tests cover matching and mismatching counts, empty exports and validation errors.
Count verification does not check record contents against an upstream manifest.

## Delivered: blocking embedded text JSON input

[#53](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/53) reproduces acceptance of a valid text prefix from a known nonblocking descriptor. Apply the shared input guard before text reads. Tests cover formatting/check modes, no consumption, stream ownership and blocking text BOM support. Reviewed both JSON stdin paths. Streams without queryable descriptors still rely on their read contract.

## Delivered: unavailable embedded text input

[#51](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/51) reproduces a None text read escaping as AttributeError. JSON formatting and check mode now report the existing would-block error with exit 1. Regression tests verify silent stdout, caller ownership and valid Unicode/BOM text. Reviewed JSON input and error paths. Physical stderr failures remain outside this change.

## Delivered: strict stderr encoding

[#49](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/49): reproduced UnicodeEncodeError from embedded main callers using strict ASCII stderr when a missing filename contains Unicode. Preserve encodable diagnostics and fall back to ASCII escapes on encoding failure. Tests cover all three commands, ASCII/cp1252/UTF-8 and caller stream ownership. Standard Python process stderr already uses replacement handling. Reviewed common error reporting and existing checksum/JSON command paths.

## Delivered: prompt failure on compressed records

[#47](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/47): reproduced a raw blocking pipe waiting for more bytes after a complete invalid gzip JSON Lines record. Limit read coalescing to the two-byte gzip signature and preserve short body reads. Portable tests verify invalid/oversized records, count silence, first-error line numbers and stream ownership. A POSIX subprocess keeps the pipe writer open and confirms prompt rejection. Existing short-read, unavailable-input, member and trailer regressions remain in the suite. Reviewed the entire toolkit, with focused inspection of compressed-source adaptation and checksum input. No checksum defect was verified.

## Delivered: short compressed reads

[#45](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/45): reproduced valid gzip rejection when a blocking source returns one byte per read. Combine bounded positive reads for the decoder, preserving EOF, unavailable-input errors and source ownership. Added concatenated-member, truncation, pending-header, CLI count and byte-limit regressions. Reviewed compressed source adaptation.

## Delivered: unavailable compressed reads

[#43](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/43): reproduced a decoder TypeError when compressed embedded input returns None. Reject that result before gzip header/trailer processing, preserve caller ownership and EOF semantics, and cover pending reads before/after a valid member, byte limits and CLI count failures. Reviewed gzip input handling.

## Delivered: unavailable embedded JSON Lines reads

[#41](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/41): review reproduced an unlimited-mode AttributeError and a misleading limited-mode binary-type error when descriptor-less embedded sources return `None`. Both paths now raise the existing blocking-input error immediately, with no retry, partial count or source closure. Portable regressions cover initial/after-record failures, silent/count CLI modes, bounded reads and unchanged empty-byte EOF behavior.

## Delivered: validated JSON Lines record counts

[#39](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/39): opt-in `jsonl --count` exposes the validators' existing count after full successful validation, avoiding a second input/decompression pass or a wrapper script. Supports files/stdin, gzip and line limits while preserving silent defaults. Includes strict/read/trailer failure, streaming output timing, ownership and destination-failure regressions; no partial count is reported for failed validation.

## Delivered: portable gzip example quoting

[#37](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/37): remove duplicated backslashes in the README gzip producer so both POSIX-parsed and backslash-preserving Python code arguments produce two LF-separated JSON Lines records. Verified the copied POSIX pipeline, literal producer bytes, silent validation and the optional line-size boundary. Binary-transforming shell pipelines still require the documented file-path alternative; no native Windows shell validation was performed locally.

## Delivered: reject partial nonblocking JSON stdin

[#35](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/35): code review reproduced single-document JSON accepting a valid currently available prefix before a nonblocking pipe reached EOF. Share the descriptor guard with JSON Lines and reject known nonblocking binary stdin before reads or output. Cover format/check/compact modes, stream ownership, UTF-8/BOM, embedded text input and unsupported descriptor queries. The prior JSON Lines guard and diagnostics remain available; no asynchronous processing is added.

## Delivered: reject known nonblocking JSON Lines descriptors

[#33](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/33): reject descriptors known to be nonblocking before plain/gzip JSON Lines reading, preventing false validation success before EOF and gzip decoder tracebacks. Includes real open-pipe regressions before/after available records, optional byte-limit coverage, portable descriptor checks and unchanged caller ownership. Platforms/streams without a usable blocking-mode query retain existing behavior and require caller-provided blocking input; asynchronous processing remains unsupported.

## Delivered: handled unavailable binary reads

[#31](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/31): JSON byte stdin and SHA-256 stream reads detect `None` as a would-block I/O error and use the existing clean CLI failure path. They preserve EOF handling, avoid retries/success output and leave caller streams open. Includes portable simulated reads and POSIX nonblocking-pipe regressions; asynchronous input remains unsupported.

## Delivered: optional JSON Lines byte limit

[#29](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/29): `jsonl --max-line-bytes N` and keyword-only API limits use bounded `readline(N+1)` calls and reject oversized physical lines before full decoding/parsing. Applies after gzip decompression, counts UTF-8 bytes including terminators, and retains unbounded defaults. Includes boundary, early-rejection, stream, file/stdin/gzip and argument tests. This is a per-line cap, not a total-resource limit.

## Delivered: gzip JSON Lines input

[#27](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/27): explicit `jsonl --gzip` and `validate_gzip_json_lines(source)` validate compressed logs incrementally without intermediate files. Retains strict decompressed-record errors, caller stream ownership and plain-mode behavior; adds corrupt/truncated-stream, member, file/stdin and binary-input tests. See the optional per-line limit above; no total decompressed-size or processing-time limit is enforced.

## Delivered: incremental JSON Lines validation

[#25](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/25): silent `jsonl [FILE|-]` and `validate_json_lines(source)` validate UTF-8 records one line at a time, stop at the first invalid record with a physical line number, and retain strict JSON rules. Includes file/stdin parity, encoding/line-ending boundaries, incremental iteration and stream ownership tests. Memory depends on the largest record; see gzip input above. Conversion remains outside scope.

## Delivered: compact JSON payloads

[#23](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/23): opt-in `json --compact` and `format_json(..., compact=True)` remove structural whitespace while preserving string content, strict validation, sorting/ASCII options and a final newline. Includes file/stdin/BOM parity, silent check mode and output-failure coverage. This remains full-document formatting, not canonical JSON for signing.

## Delivered: buffered output failure handling

[#21](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/21): JSON/checksum commands flush output inside error handling and return `1` for delayed destination failures. Standalone exit cleanup avoids a second failed shutdown flush; embedded callers keep ownership of stdout, and check mode does not touch it. Includes simulated failures, real closed pipes and an optional `/dev/full` regression.

## Delivered: validation without discarded output

[#19](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/19): `json --check` uses shared strict parsing without allocating an indented output document. Float-overflow rejection now happens during parsing; existing validation, silent exits and file/stdin behavior remain covered. This reduces avoidable serialization work while retaining full-input/full-object memory use.

## Delivered: readable duplicate-key diagnostics

[#17](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/17): duplicate-key diagnostics quote and ASCII-escape the key on one line. Detection still compares the original decoded keys, with unchanged error exits and no stdout. Regression coverage includes controls, quoting/backslashes, Unicode/emoji, restricted stderr encodings and file/stdin/check-mode parity.

## Delivered: opt-in ASCII JSON output

[#15](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/15): `json --ascii` emits Unicode escapes for restricted destinations while preserving default Unicode output, decoded data, strict validation, sorting and silent check mode. Includes ASCII-stdout and file/stdin regression tests.

## Delivered: streaming checksum input

[#13](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/issues/13): explicit `sha256 -` with bounded binary reads, existing verification semantics, no stdin ownership transfer, regression tests and pipeline examples.
