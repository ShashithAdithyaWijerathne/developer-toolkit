"""Small, dependency-free developer utilities."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
import zlib


def reject_constant(value):
    raise ValueError("Non-standard JSON constant: " + value)


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key: " + json.dumps(key, ensure_ascii=True))
        result[key] = value
    return result


def parse_finite_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("JSON number exceeds the supported float range")
    return value


def parse_json(text):
    """Parse strict JSON without allocating a formatted output document."""
    return json.loads(text, parse_constant=reject_constant,
                      parse_float=parse_finite_float,
                      object_pairs_hook=reject_duplicate_keys)


def format_json(text, sort_keys=False, *, ensure_ascii=False, compact=False):
    """Validate strict JSON and return its formatted representation."""
    value = parse_json(text)
    output = json.dumps(value, ensure_ascii=ensure_ascii, indent=None if compact else 2,
                      separators=(",", ":") if compact else None,
                      sort_keys=sort_keys, allow_nan=False)
    # Escaped unpaired surrogates can parse, but cannot be written as UTF-8.
    return re.sub(r"[\ud800-\udfff]", lambda match: f"\\u{ord(match[0]):04x}", output) + "\n"


def check_line_limit(limit):
    if limit is not None and (type(limit) is not int or not 0 < limit < sys.maxsize):
        raise ValueError("Expected a positive byte limit smaller than sys.maxsize")


def parse_line_limit(value):
    try:
        limit = int(value)
        check_line_limit(limit)
    except ValueError as error:
        raise argparse.ArgumentTypeError(
            "expected a positive byte limit smaller than sys.maxsize"
        ) from error
    return limit


def parse_record_count(value):
    try:
        if re.fullmatch(r"[0-9]+", value):
            return int(value)
    except ValueError:
        # Python may limit the number of digits accepted by int().
        pass
    raise argparse.ArgumentTypeError("expected a nonnegative integer")


def require_blocking_input(source, *, description):
    """Reject known nonblocking descriptors before accepting partial input."""
    probe = getattr(os, "get_blocking", None)
    if probe is None:
        return
    try:
        descriptor = source.fileno()
    except (AttributeError, OSError, ValueError):
        # In-memory streams and general iterables need not expose a descriptor.
        return
    try:
        blocking = probe(descriptor)
    except OSError:
        # Some platforms cannot query all descriptor types.
        return
    if not blocking:
        raise BlockingIOError(description + " requires a blocking input stream")


def require_blocking_json_lines(source):
    """Keep the JSON Lines guard and its diagnostic available to callers."""
    require_blocking_input(source, description="JSON Lines")


def validate_json_lines(source, *, max_line_bytes=None, objects_only=False):
    """Validate an iterable of UTF-8 byte/text lines; return its record count."""
    check_line_limit(max_line_bytes)
    require_blocking_json_lines(source)
    if max_line_bytes is not None:
        if not callable(getattr(source, "readline", None)):
            raise ValueError("A byte limit requires a binary stream with readline")
        lines = iter(lambda: source.readline(max_line_bytes + 1), b"")
    else:
        lines = source
    count = 0
    for count, line in enumerate(lines, start=1):
        if line is None:
            raise BlockingIOError("Input read would block; use a blocking input stream")
        try:
            if max_line_bytes is not None:
                if not isinstance(line, bytes):
                    raise ValueError("A byte limit requires a binary stream")
                if len(line) > max_line_bytes:
                    raise ValueError(f"Line exceeds {max_line_bytes} bytes including terminator")
            text = line.decode("utf-8") if isinstance(line, bytes) else line
            if not text.strip():
                raise ValueError("Blank lines are not valid JSON values")
            record = parse_json(text)
            if objects_only and not isinstance(record, dict):
                raise ValueError("Expected a JSON object")
            del record
        except (ValueError, RecursionError) as error:
            raise ValueError(f"JSON Lines line {count}: {error}") from error
    return count


class _BlockingGzipSource:
    """Keep unavailable compressed reads out of the gzip decoder."""

    def __init__(self, source):
        self.source = source

    def read(self, size=-1):
        data = self.source.read(size)
        if data is None:
            raise BlockingIOError("Input read would block; use a blocking input stream")
        if size != 2 or not data or len(data) == size:
            return data
        # gzip reads its two-byte magic signature without an exact-read loop.
        # Other header/trailer fields already handle short reads. Preserve short
        # body reads so an available invalid record can fail before another read.
        chunks = [data]
        remaining = size - len(data)
        while remaining > 0:
            chunk = self.source.read(remaining)
            if chunk is None:
                raise BlockingIOError("Input read would block; use a blocking input stream")
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def __getattr__(self, name):
        return getattr(self.source, name)


def validate_gzip_json_lines(source, *, max_line_bytes=None, objects_only=False):
    """Validate gzip-compressed JSON Lines without closing the binary source."""
    require_blocking_json_lines(source)
    try:
        with gzip.GzipFile(fileobj=_BlockingGzipSource(source), mode="rb") as decoded:
            return validate_json_lines(decoded, max_line_bytes=max_line_bytes,
                                       objects_only=objects_only)
    except (EOFError, zlib.error) as error:
        raise ValueError("Invalid gzip input: " + str(error)) from error


def sha256_stream(source):
    """Hash a binary stream from its current position without closing it."""
    require_blocking_input(source, description="SHA-256")
    digest = hashlib.sha256()
    for chunk in iter(lambda: source.read(1024 * 1024), b""):
        if chunk is None:
            raise BlockingIOError("Input read would block; use a blocking input stream")
        digest.update(chunk)
    return digest.hexdigest()


def sha256_file(path):
    """Hash a file without loading its entire contents into memory."""
    with Path(path).open("rb") as source:
        return sha256_stream(source)


def parse_sha256_digest(value):
    """Validate an expected digest before any file is opened."""
    if re.fullmatch(r"[0-9a-fA-F]{64}", value) is None:
        raise argparse.ArgumentTypeError(
            "expected SHA-256 must contain exactly 64 hexadecimal characters"
        )
    return value.lower()


def read_json_stdin():
    """Decode byte stdin as strict UTF-8, independent of the stream locale."""
    binary = getattr(sys.stdin, "buffer", None)
    if binary is not None:
        require_blocking_input(binary, description="JSON stdin")
        data = binary.read()
        if data is None:
            raise BlockingIOError("Input read would block; use a blocking input stream")
        return data.decode("utf-8-sig")
    # Embedded callers may replace stdin with an already decoded text stream.
    require_blocking_input(sys.stdin, description="JSON stdin")
    text = sys.stdin.read()
    if text is None:
        raise BlockingIOError("Input read would block; use a blocking input stream")
    return text.removeprefix("\ufeff")


def write_stdout(text):
    """Report incomplete writes and delayed flush failures."""
    if sys.stdout.write(text) != len(text):
        raise OSError("Incomplete write to stdout")
    sys.stdout.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    json_command = commands.add_parser("json", help="Validate and format JSON")
    json_command.add_argument("file", nargs="?", default="-",
                              help="UTF-8 JSON file, or - for stdin")
    json_command.add_argument("--sort-keys", action="store_true")
    json_command.add_argument("--compact", action="store_true",
                              help="Omit indentation and spaces between JSON tokens")
    json_command.add_argument("--ascii", dest="ascii_output", action="store_true",
                              help="Escape non-ASCII characters in JSON output")
    json_command.add_argument("--check", action="store_true",
                              help="Validate JSON without writing formatted output")
    lines_command = commands.add_parser("jsonl", help="Validate JSON Lines")
    lines_command.add_argument("file", nargs="?", default="-",
                               help="UTF-8 JSON Lines file, or - for stdin")
    lines_command.add_argument("--count", action="store_true",
                               help="Print the record count after successful validation")
    lines_command.add_argument("--require-records", action="store_true",
                               help="Fail when the input contains no JSON Lines records")
    lines_command.add_argument("--expect-records", type=parse_record_count, metavar="N",
                               help="Fail unless exactly N JSON Lines records validate")
    lines_command.add_argument("--objects-only", action="store_true",
                               help="Require a JSON object on each line")
    lines_command.add_argument("--gzip", action="store_true",
                               help="Read gzip-compressed binary input")
    lines_command.add_argument("--max-line-bytes", type=parse_line_limit, metavar="N",
                               help="Reject lines longer than N bytes, including line terminators")
    hash_command = commands.add_parser("sha256", help="Calculate a file checksum")
    hash_command.add_argument("file", help="file to hash, or - for binary stdin")
    hash_command.add_argument("--expect", type=parse_sha256_digest, metavar="DIGEST",
                              help="Fail unless the input matches this SHA-256 digest")
    args = parser.parse_args(argv)
    if args.command == "jsonl" and args.require_records and args.expect_records == 0:
        lines_command.error("--expect-records 0 cannot be combined with --require-records")

    try:
        if args.command == "json":
            if args.file == "-":
                text = read_json_stdin()
            else:
                # Keep syntax error positions relative to the original text.
                with Path(args.file).open(encoding="utf-8-sig", newline="") as source:
                    text = source.read()
            if args.check:
                parse_json(text)
            else:
                output = format_json(text, sort_keys=args.sort_keys,
                                     ensure_ascii=args.ascii_output, compact=args.compact)
                write_stdout(output)
        elif args.command == "jsonl":
            validate = validate_gzip_json_lines if args.gzip else validate_json_lines
            if args.file == "-":
                source = getattr(sys.stdin, "buffer", None)
                if source is None:
                    if args.gzip:
                        raise ValueError("Gzip stdin requires a binary input stream")
                    if args.max_line_bytes is not None:
                        raise ValueError("JSON Lines byte limits require a binary input stream")
                    source = sys.stdin
                count = validate(source, max_line_bytes=args.max_line_bytes,
                                 objects_only=args.objects_only)
            else:
                with Path(args.file).open("rb") as source:
                    count = validate(source, max_line_bytes=args.max_line_bytes,
                                     objects_only=args.objects_only)
            if args.require_records and count == 0:
                raise ValueError("Expected at least one JSON Lines record")
            if args.expect_records is not None and count != args.expect_records:
                raise ValueError(f"Expected {args.expect_records} JSON Lines records, got {count}")
            if args.count:
                write_stdout(f"{count}\n")
        else:
            if args.file == "-":
                source = getattr(sys.stdin, "buffer", None)
                if source is None:
                    raise ValueError("SHA-256 stdin requires a binary input stream")
                digest = sha256_stream(source)
            else:
                digest = sha256_file(args.file)
            if args.expect is not None and digest != args.expect:
                raise ValueError("SHA-256 mismatch: expected " + args.expect
                                 + ", got " + digest)
            write_stdout(digest + "\n")
    except (OSError, UnicodeError, ValueError, RecursionError) as error:
        message = "error: " + str(error)
        try:
            print(message, file=sys.stderr)
        except UnicodeEncodeError:
            # Embedded callers may supply a stricter stderr than Python's default.
            print(message.encode("ascii", "backslashreplace").decode("ascii"), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    exit_code = main()
    if exit_code == 1:
        # Only the standalone process owns stdout. Avoid a second failed flush
        # at interpreter shutdown after the operation has already reported it.
        try:
            sys.stdout.close()
        except (OSError, UnicodeError):
            pass
    raise SystemExit(exit_code)
