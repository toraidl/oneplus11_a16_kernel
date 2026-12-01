# FX3USTR1 transport framing contract

**State: specified and exercised by the host fake transport; not connected to
the E2c ADB server or USB FunctionFS loop.** The existing E2c service returns a
single text response capped at 3,000 bytes. It cannot currently perform this
protocol.

## Frame layout

Each frame is exactly one ADB `WRTE` data payload, maximum 4,096 bytes. The
little-endian fixed header is 80 bytes (`<8sBBH16sQIII32s`):

| Field | Bytes | Meaning |
|---|---:|---|
| magic | 8 | `FX3USTR1` |
| version, type, flags | 1, 1, 2 | version 1; BEGIN=1, DATA=2, END=3; flags must be zero |
| stream_id | 16 | host-generated nonce for this transfer |
| offset | 8 | byte offset in the declared stream |
| total_length | 4 | exact transfer length (64 MiB export or 4 KiB page upload) |
| payload_length, CRC32 | 4, 4 | exact payload length and IEEE CRC32 |
| payload_sha256 | 32 | SHA-256 of this frame payload |
| payload | 0–4,016 | bytes; no ADB packet may exceed 4,096 bytes |

BEGIN is offset 0 and carries the 32-byte SHA-256 of the complete stream as its
payload. DATA starts at offset 0 and must be contiguous; a reader uses 4,016
byte chunks except the final chunk. END has empty payload and offset exactly
equal to total_length. The receiver checks each frame CRC32 and SHA-256, stream
ID, declared length, contiguity, exact EOF, and final whole-stream SHA-256.
Short data, overrun, repeated BEGIN/END, timeout, bad checksum, missing EOF,
or trailing DATA is terminal STOP; no resume/retry token exists.

## ADB integration still required

1. Add `fx3raw:export-pre`, `fx3raw:export-post`, and `fx3raw:upload-page`
   services; no `adb push`, `sync`, shell redirection, or device temp files.
2. Keep one `WRTE` outstanding per stream and advance only after a matching
   ADB `OKAY`; do not place a 64 MiB image in RAM. Read and send each chunk from
   the open read-only block fd, applying backpressure.
3. For page upload, accept exactly 4,096 bytes into a fixed RAM buffer; verify
   the full expected hash before allowing the one-shot writer state machine.
4. Before and after each export, record boot ID and the complete identity tuple.
   The same boot ID and tuple must bind preimage, write receipt and postimage.

The Python fake transport tests exercise the frame encoder/decoder and
terminal rejection cases. They do not establish compatibility with Android's
ADB host implementation, USB FunctionFS behavior or target timing.
