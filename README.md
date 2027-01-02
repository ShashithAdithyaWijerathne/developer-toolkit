# Developer Toolkit

Small, dependency-free command-line utilities for everyday development. Written in Python 3.10 or newer.

## Utilities

| Command | Purpose |
| --- | --- |
| `json` | Validate JSON and format it with two-space indentation |
| `jsonl` | Validate JSON Lines logs/fixtures one record at a time; optionally report the count |
| `sha256` | Calculate or verify SHA-256 for a file or binary stdin using bounded memory |

## Getting started

Clone this repository and open its directory:

```sh
git clone https://github.com/ShashithAdithyaWijerathne/developer-toolkit.git
cd developer-toolkit
python toolkit.py --help
```

On Windows, use `py -3` instead of `python` when needed. No packages or API keys are required.

### Format JSON

```sh
python toolkit.py json payload.json
python toolkit.py json payload.json --sort-keys
```

Omit the file argument or use `-` to read from standard input. Output goes to stdout; the source file is never modified. Redirect to a **different** filename to save it:

```sh
python toolkit.py json payload.json > formatted.json
```

JSON files are decoded as UTF-8, with an optional byte-order mark. Byte input from standard input is also decoded strictly as UTF-8, independently of the system's standard-stream encoding, and accepts one leading byte-order mark. File and byte stdin input preserve line endings, so JSON syntax error locations refer to the original decoded text after the optional BOM. Invalid UTF-8 is rejected before any formatted output is written. BOM characters inside JSON string values are preserved. Duplicate object keys, NaN, Infinity, malformed JSON and numbers that overflow the supported float representation are rejected. Unicode text is preserved. Escaped unpaired surrogates stay escaped so the result can be written as UTF-8. Output uses Python's configured stdout encoding; use UTF-8 mode (`python -X utf8 toolkit.py json payload.json`) when the destination must contain UTF-8 bytes. For exact decimal arithmetic, use an application-specific decimal parser; this formatter uses Python's standard JSON number handling.

Duplicate-key errors quote the offending decoded key as an ASCII-escaped JSON string. For example, a key containing a newline is shown as `"line\nbreak"` on one diagnostic line rather than embedding the newline in stderr. Quotes, backslashes, control characters and non-ASCII characters are escaped for unambiguous display. This diagnostic representation applies in formatting and check modes, independently of `--ascii`; duplicate comparison still uses the original decoded keys.

### Produce compact JSON

Use `--compact` to prepare a smaller payload or fixture without indentation or spaces between JSON tokens:

```sh
python toolkit.py json payload.json --compact > compact.json
python toolkit.py json - --compact --ascii --sort-keys
```

For example, `{ "items": [1, true], "message": "a b" }` becomes `{"items":[1,true],"message":"a b"}` followed by a newline. Spaces inside strings and decoded JSON values are preserved; output still uses Python's standard number handling. Default formatting remains two-space indented. Source files are never modified; redirect to a different filename.

Compact mode supports file/stdin input, the optional UTF-8 BOM, `--ascii` and `--sort-keys`, with the same strict validation and error exits. With `--check`, it has no output effect: validation remains silent without serialization. Python callers can use `format_json(text, compact=True)`.

This is not a canonical JSON format for signatures, even with sorted keys, and does not preserve original numeric spelling or provide streaming processing. The full input, parsed object and output are held in memory during formatting.

### Produce ASCII-escaped JSON

Use `--ascii` when the destination requires ASCII JSON text:

```sh
python toolkit.py json payload.json --ascii
python toolkit.py json - --ascii --sort-keys
```

Non-ASCII keys and values are emitted as JSON Unicode escapes, including surrogate pairs for supplementary characters such as emoji. Parsing the result restores the same data; default output still preserves Unicode characters directly. For example, the JSON string `"café"` becomes `"caf\u00e9"` with `--ascii`.

This option controls JSON escaping, not input decoding or Python's stdout codec. Input must still be UTF-8, with the same optional BOM and strict validation rules. An ASCII-configured stdout can encode the escaped text; choosing a different output codec remains the caller's responsibility. Source files are not modified. `--ascii` can be combined with `--sort-keys` and `--check`; check mode remains silent. Python callers can use `format_json(text, ensure_ascii=True)` for the same escaping behavior.

### Validate JSON without output

Use `--check` in scripts or CI when you only need a validation result:

```sh
python toolkit.py json payload.json --check
python toolkit.py json - --check
```

Valid input exits with `0` and writes nothing to stdout or stderr. Invalid JSON, invalid UTF-8 and unreadable files keep exit code `1` with an error on stderr and no stdout. The input is never modified. File/stdin BOM handling and all strict validation rules above also apply in check mode, including rejection of duplicate keys, non-standard constants and float overflow. Unicode validation works even when stdout cannot encode the input text because nothing is written to it.

`--sort-keys` and `--ascii` may be combined with `--check`, but have no output effect. Check mode parses and validates the document without sorting or building a formatted output string. Both check and formatting modes reject float overflow during parsing, including nested numeric values. Python callers can use `parse_json(text)` to obtain the validated Python value without formatting.

Check mode still reads the complete input and builds its parsed object in memory; it is not a streaming or constant-memory JSON validator. Memory/time savings from avoiding serialization depend on document shape, size and Python version. Normal formatting retains its existing two-space indentation, key ordering and Unicode/ASCII behavior.

### Validate JSON Lines logs and fixtures

Use `jsonl` for newline-delimited JSON, where every physical line contains one complete JSON value:

```sh
python toolkit.py jsonl events.jsonl
python toolkit.py jsonl -
python -c "print('{}'); print('[1,true,null]')" | python toolkit.py jsonl
```

Omitting the path also reads stdin. By default, valid input exits `0` without stdout or stderr; the pipeline above is a runnable example. The validator stops at the first invalid record, exits `1` and reports its 1-based physical line number on stderr. It never modifies input files or closes stdin. Read errors and missing files also exit `1`. Argument errors exit `2`.

Following the [JSON Lines format](https://jsonlines.org/), input must be UTF-8 **without a BOM**, each line must contain a JSON value, and blank lines are errors. Objects, arrays and scalars such as `null` are accepted. LF and CRLF are supported; the last record need not end in a newline. A final newline terminates the record, but an additional empty line is invalid. Empty input is accepted as a zero-record stream. Unlike the single-document `json` command, `jsonl` rejects a leading BOM. Existing strict rules also reject duplicate keys, non-standard constants and float overflow. Pretty-printed multi-line documents belong with `json --check` instead.

The validator reads and parses one line at a time without collecting records or formatting output. By default, memory use depends on the largest record and its parsed object; a single very long line can still exhaust memory. Use the optional line-size limit below to reject oversized lines before full decoding/parsing. Gzip support is opt-in as described below; other compression formats and JSON Lines formatting/conversion are not provided. Python callers can use `validate_json_lines(source)` with an iterable of UTF-8 byte lines or already-decoded text lines; it returns the record count without closing the source. Text callers must preserve LF record boundaries and provide correctly decoded text. Real byte stdin is decoded independently of its configured text encoding.

### Count validated JSON Lines records

Use `--count` to obtain the record count during the same validation pass:

```sh
python toolkit.py jsonl events.jsonl --count
python toolkit.py jsonl events.jsonl.gz --gzip --count --max-line-bytes 1048576
python -c "print('{}'); print('42')" | python toolkit.py jsonl --count
```

The pipeline prints `2` followed by a platform-native newline. The count is a decimal integer written to stdout only after the complete input validates; empty input prints `0`. CRLF and an unterminated last record are counted correctly. Files, binary/text stdin and gzip input retain the same strict validation rules and optional byte limit. Without `--count`, successful validation remains silent.

Invalid JSON/UTF-8, oversized records, read failures and corrupt/truncated gzip trailers exit `1` with stderr and no count, even if earlier records were valid. Count output is flushed before success; a write/flush failure uses the existing handled output-error path and may leave partial output. Input streams remain caller-owned, and no record collection or second input/decompression pass is added. Python validator return values are unchanged.

### Require at least one JSON Lines record

Use `--require-records` when an empty export would indicate a failed import or upstream job:

```bash
python toolkit.py jsonl export.jsonl --require-records --count
```

An input with zero records exits `1` with a diagnostic and no count. This also
applies to gzip input that decompresses to zero records. Omitting
`--require-records` preserves the default acceptance of empty input. The
command still validates every record and checks gzip trailers before success.

### Require object records for imports

Use `--objects-only` when the consumer expects a JSON object on each line.

```sh
python -c "print('{}'); print('{}')" | python toolkit.py jsonl --objects-only --count
```

The pipeline prints `2`. A top-level array or scalar exits with code 1, reports
the physical line number on stderr, and leaves stdout empty. Object fields may
contain any valid JSON value. This option checks the top-level type without
validating field names or types. It works with plain and gzip inputs and with
the count, expected-count and line-size options. Empty input still validates
unless you also provide a nonempty requirement. Python callers can pass
`objects_only=True` to either JSON Lines validator.

### Check an export against its expected record count

Use `--expect-records N` when the producer provides an expected count. This
catches missing or extra records even if every received record is valid JSON.

```sh
python -c "print('{}'); print('42')" | python toolkit.py jsonl --expect-records 2
python toolkit.py jsonl export.jsonl.gz --gzip --expect-records 500 --count
```

A match is silent unless you also pass `--count`. A mismatch exits `1`, reports
the expected and actual counts on stderr, and writes nothing to stdout.
`N` must be a nonnegative decimal integer. Use `0` to expect an empty export.
Combining `--expect-records 0` with `--require-records` exits `2` before opening a file or reading stdin.
The comparison runs after full validation, including gzip trailer checks,
and requires no second pass over the input. Matching counts alone cannot
detect substitutions or reordering.

### Validate gzip-compressed JSON Lines

Use `--gzip` to validate compressed logs without an intermediate decompressed file or an external decompressor:

```sh
python toolkit.py jsonl events.jsonl.gz --gzip
python -c "import gzip,sys; sys.stdout.buffer.write(gzip.compress(b'{}\n42\n'))" | python toolkit.py jsonl - --gzip
```

The producer compresses two records (`{}` and `42`) separated by LF bytes. Keep the single backslash in each Python `\n` escape as shown; doubling it can produce literal backslash text in shells that preserve backslashes.

The flag explicitly selects gzip decoding for files or binary stdin. Filename suffixes do not select a format: without `--gzip`, even a `.gz` path is treated as plain UTF-8 JSON Lines. Compressed stdin must preserve binary bytes; embedded callers with text-only stdin receive an error instead of re-encoding guessed data. Shells that transform binary pipelines can corrupt compressed input, so use a file path in those environments.

Decoding is incremental and feeds the same strict per-line validator. JSON/UTF-8 errors report the decompressed line number. Invalid headers, truncated streams, DEFLATE errors and gzip checksum failures produce a handled exit `1` with stderr and no stdout. Full successful validation reads through EOF, including gzip trailers. Validation stops at the first invalid JSON record; it does not promise to check the remainder of a gzip stream after that failure. Source files are unchanged and stdin stays open. Embedded compressed sources whose `read()` returns `None` raise the same handled blocking-input error as plain input, including after a valid gzip member. No partial count is emitted or unavailable read retried. Short positive reads from blocking compressed sources are supported. The adapter combines reads for the two-byte gzip signature, while passing short body reads through so an available invalid record or oversized prefix can fail without waiting to fill a decoder buffer. Successful validation still reads through EOF and verifies trailers. Buffering remains bounded by the decoder request, and input streams stay open.

Concatenated gzip members form one decompressed log; put record separators between records even across member boundaries. Empty members and empty input are accepted as zero records, following the standard-library decoder's empty-stream behavior. `validate_gzip_json_lines(binary_source)` returns the record count and leaves the caller's source open, on success or failure.

This avoids collecting the whole decompressed log. No line-size limit applies unless requested with `--max-line-bytes`; total decompressed bytes, compression ratio and processing time are not capped. It is not an archive extraction tool or a total-resource sandbox.

### Limit JSON Lines physical line size

Use `--max-line-bytes N` when a script should reject oversized log records before reading and parsing an entire line:

```sh
python toolkit.py jsonl events.jsonl --max-line-bytes 1048576
python toolkit.py jsonl events.jsonl.gz --gzip --max-line-bytes 1048576
python -c "print('{}'); print('42')" | python toolkit.py jsonl --max-line-bytes 4
```

The limit counts UTF-8 **bytes**, including an LF or CRLF terminator if present. A final unterminated record counts only its content. Thus `{}\n` needs 3 bytes, `{}\r\n` needs 4, and a final `42` needs 2. Multibyte characters count as their encoded bytes, not as one character. For gzip, the limit applies to the decompressed physical line. The pipeline above succeeds silently.

With a limit, each `readline` requests at most `N+1` bytes; an oversized prefix is rejected before decoding or parsing, with exit `1`, no stdout and its 1-based line number on stderr. Validation stops immediately, although buffered sources and gzip decoding may read ahead. Invalid limits exit `2` before input access; `N` must be a positive integer smaller than Python's platform `sys.maxsize`. Default behavior is unchanged when the flag is omitted.

Python callers can pass keyword-only `max_line_bytes=N` to either `validate_json_lines` or `validate_gzip_json_lines`. Limited plain input requires a binary stream with `readline`; text-only streams and general line iterables remain supported only without a byte limit. Sources remain caller-owned. A line cap bounds the requested line buffer and rejects before constructing its full parsed object, but decoder buffers, parsed objects for accepted records and Python overhead still consume memory. It does not impose a total-memory, total-input, decompression-ratio or time limit.

### JSON Lines input must be blocking

Both plain and gzip JSON Lines validation require complete input. On platforms that expose descriptor blocking mode, a source known to be nonblocking is rejected **before reading** with `BlockingIOError("JSON Lines requires a blocking input stream")`. The CLI reports exit `1` with stderr and no stdout, including with `--max-line-bytes`. An open pipe with no available bytes is not treated as a successfully validated empty log. Caller-owned streams remain open; use a blocking input stream rather than retrying this command on partial input.

In-memory streams and general iterables retain their existing contracts. If the platform lacks the blocking-mode query, or a stream has no queryable descriptor, the guard cannot determine readiness; callers must still provide blocking, complete-input behavior. This is not asynchronous stream support and does not add polling or retries. Normal files and blocking pipelines retain their existing behavior.

### Calculate a checksum

```sh
python toolkit.py sha256 archive.zip
```

The command prints only the hexadecimal digest. Files are read in 1 MiB chunks. A checksum can detect changed content when compared with a trusted expected digest; it does not establish who created a file.

### Verify a checksum

Use `--expect DIGEST` with a SHA-256 digest obtained from a trusted source:

```sh
python toolkit.py sha256 archive.zip --expect YOUR_64_CHARACTER_HEX_DIGEST
```

Replace the placeholder with the actual digest. A match prints the computed lowercase digest and exits with `0`. A mismatch prints an error to stderr, leaves stdout empty, and exits with `1`, so a script can stop when verification fails.

Expected digests must contain exactly 64 hexadecimal characters; uppercase is accepted. Malformed digests exit with `2` before reading the file. Neither calculation nor verification modifies the input file.

### Hash a binary pipeline

Use an explicit `-` instead of a filename to calculate or verify the bytes arriving on stdin:

```sh
python -c "import sys; sys.stdout.buffer.write(b'abc')" | python toolkit.py sha256 -
python -c "import sys; sys.stdout.buffer.write(b'abc')" | python toolkit.py sha256 - --expect ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad
```

Both commands print the SHA-256 digest of `abc`. The utility hashes bytes without text decoding, newline conversion or re-encoding, using 1 MiB reads for stdin as well as files. It does not close stdin. Ensure the producing command and shell preserve the intended bytes; text pipelines and older shells may transform data before it reaches Python. For an existing file, passing its path avoids these upstream transformations.

The file-or-dash argument remains required. Use `./-` to hash a file literally named `-`. Matching, mismatching, malformed-digest and read-error exit codes are the same for files and stdin. Embedded callers must supply a stdin with a binary `buffer`; a text-only replacement is rejected rather than guessed or re-encoded. Python callers may use `sha256_stream(binary_source)` to hash from the source's current position, without closing it.

## Exit codes

- `0`: successful operation.
- `1`: a checksum mismatch, invalid input or a file/read/write error handled by the utility.
- `2`: invalid command-line arguments.

JSON formatting, JSON Lines count and checksum output are flushed before success is returned. A write/flush failure, such as a closed pipe or full destination, reports an error on stderr and exits with `1`. A stdout stream that reports writing fewer characters than requested also causes exit `1`. Some output may already have reached the destination when it fails; a failed operation does not guarantee an empty or complete output file.

The standalone command closes stdout while exiting after an operation failure to avoid retrying a failed buffer during interpreter shutdown. Python callers of `main` retain ownership of their streams: output is flushed, but streams are not closed. Silent `json --check` neither writes nor flushes stdout.

JSON byte stdin requires complete, blocking input. A descriptor known to be nonblocking is rejected before reading with `BlockingIOError("JSON stdin requires a blocking input stream")`, including when a valid JSON prefix is already available. Formatting, compact output and `--check` then exit `1` with stderr and no stdout, rather than treating an available prefix as proof of EOF. Caller streams remain open. If the platform has no blocking-mode query or the descriptor cannot be queried, callers remain responsible for providing blocking input; in-memory and embedded text-stream behavior is unchanged. No polling or retries are added.

JSON byte-stdin reads and checksum streams expect blocking input. If a binary `read()` returns `None` because bytes are not yet available, these helpers raise `BlockingIOError("Input read would block; use a blocking input stream")`; CLI commands handle it with exit `1`, stderr and no success output. They do not retry or close caller-owned input streams. An empty byte result (`b""`) still means EOF, so empty checksum input retains its valid digest. If the underlying read already raises `BlockingIOError`, that error follows the existing handled I/O path. This is clean failure handling, not asynchronous input support: use blocking streams for complete-input processing. SHA-256 rejects a queryable nonblocking descriptor before reading, so a temporary empty read cannot produce a digest for an incomplete stream. When the descriptor cannot be queried, callers must provide a blocking stream. A read error may occur after consuming bytes, but no partial digest is returned.

## Tests

Run from the repository root:

```sh
python -m unittest discover -s tests -v
```

Coverage includes malformed JSON, duplicate keys, Unicode, optional sorting, BOM input, legacy standard-stream encodings, invalid encoding, known and multi-chunk checksums, stdin, error exits, quiet imports, checksum matches/mismatches, uppercase digests and malformed expected digests, and silent JSON check-mode success/error behavior.

Checksum stream tests also cover empty and arbitrary binary stdin, file/pipe parity, bounded reads, stream ownership, read failures, text-only stdin rejection and literal dash filenames.

JSON escaping tests cover ASCII-only stdout, Unicode keys/values and emoji round trips, file/stdin BOM parity, sorting, unchanged Unicode defaults, check-mode silence and strict error handling.

Duplicate-key diagnostic tests cover control characters, quotes/backslashes, Unicode/emoji, restricted stderr encodings, file/stdin parity and unchanged decoded-key comparison.

Validation-only tests cover finite float boundaries, signed zero/underflow semantics, overflow in scalars and nested values, strict format/check parity, silent BOM/Unicode/file/stdin checks and avoiding discarded formatting work.

Output-lifecycle tests cover delayed flush failures, real closed pipes, caller-owned streams and untouched stdout in check mode. A full-device regression runs where `/dev/full` is available and is skipped elsewhere.

Compact-output tests cover exact separators and final newline, preserved string content, nested values/scalars, Unicode/ASCII output, sorting, BOM/file/stdin parity, unchanged inputs, strict errors and check mode without serialization or stdout access. Output-failure tests also exercise compact mode.

JSON Lines tests cover file/stdin parity, Unicode under restricted stdout encoding, CRLF, optional final newline, empty streams, invalid blank/BOM/UTF-8 records, strict per-line validation and first-error line numbers. API tests check incremental iteration, early stop, stream ownership and untouched stdout; read/missing-file errors are also covered.

Gzip tests cover file/binary-stdin parity, unchanged source bytes, explicit format selection, decompressed line errors, concatenated/empty members, corrupt headers/DEFLATE/checksums, truncation and trailing invalid data. API tests check bounded compressed reads and caller stream ownership, including failures; text-only stdin is rejected.

Line-limit tests cover exact UTF-8/terminator boundaries, file/stdin/gzip parity, rejection before parsing, bounded `readline` requests, invalid arguments before input access, API stream requirements/ownership, empty streams, strict validation and silent success.

Input-readiness tests cover unavailable binary reads before/after checksum data, absent digest output, JSON formatting/checking, no retry and caller stream ownership. Real nonblocking-pipe subprocess tests run on POSIX systems and are skipped elsewhere; portable simulated-read coverage runs on all CI platforms.

JSON Lines blocking-input tests cover rejection before reads, handled CLI failures, stream ownership and platforms/streams without a usable descriptor query. Real open nonblocking pipes with no bytes or an available valid record are tested on POSIX, across plain/gzip and limited/unlimited modes; these pipe tests are skipped elsewhere while portable simulated-descriptor tests run on every CI platform.

JSON stdin blocking-input regressions cover rejection before consumption/output, blocking and unqueryable descriptors, UTF-8/BOM and embedded text streams. POSIX subprocess cases keep a writer open with empty input or available object/scalar/BOM prefixes across formatting, check and compact modes; portable descriptor simulations run on all CI platforms.

Count-mode regressions cover file/stdin/gzip parity, empty and unterminated records, Unicode/CRLF, unchanged inputs, strict/size/read/trailer failures without partial counts, incremental output timing and caller ownership. Count output also exercises simulated write/flush failures, real closed pipes and `/dev/full` where available.

Embedded JSON Lines sources that yield `None` or return it from bounded `readline()` signal unavailable input. Validation raises `BlockingIOError`, and the CLI reports exit `1` without a count. It stops immediately without retrying or closing the source. This also applies when the source has no queryable descriptor. A bounded `readline()` returning `b""` continues to mean EOF. These checks do not add asynchronous input support.

## Continuous integration

[Python tests](https://github.com/ShashithAdithyaWijerathne/developer-toolkit/actions/workflows/tests.yml) runs the regression suite and CLI help on Linux, Windows and macOS with Python 3.10 and 3.14. The matrix exercises the documented minimum version and a newer stable version; it does not test every intermediate Python release.

Checks run on pull requests to `main`, pushes to `main`, and manual dispatch. Jobs use UTF-8 mode consistently for Unicode input/output tests, a read-only repository token, and commit-pinned checkout/setup actions. No dependency installation or secrets are required. Workflow checks do not enforce merge blocking unless repository protection rules require them.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for reproduction steps, validation expectations and co-author attribution.

See [BACKLOG.md](BACKLOG.md) for the small prioritized development backlog and acceptance criteria.
