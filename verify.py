"""Independent stdlib validation of the generated PNG."""
from pathlib import Path
import struct
import zlib


def check(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "PNG signature"
    assert len(data) < 1024 * 1024, "PNG must be smaller than 1 MiB"
    pos, compressed, kinds = 8, bytearray(), []
    while pos < len(data):
        size = struct.unpack_from(">I", data, pos)[0]
        kind = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + size]
        assert pos + 12 + size <= len(data), "Truncated chunk"
        crc = struct.unpack_from(">I", data, pos + 8 + size)[0]
        assert zlib.crc32(kind + payload) & 0xffffffff == crc, "Chunk CRC"
        kinds.append(kind)
        if kind == b"IHDR":
            assert payload == struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0), "1024x1024 RGB8 required"
        if kind == b"IDAT":
            compressed.extend(payload)
        pos += size + 12
        if kind == b"IEND":
            assert not payload and pos == len(data), "Invalid PNG ending"
            break
    assert kinds[0] == b"IHDR" and kinds[-1] == b"IEND", "PNG structure"
    raw = zlib.decompress(compressed)
    assert len(raw) == 1024 * 3073, "Decoded pixel size"
    assert all(raw[y * 3073] == 0 for y in range(1024)), "Unexpected filter"


if __name__ == "__main__":
    image = Path("out/entry.png")
    assert image.is_file(), "out/entry.png missing"
    data = image.read_bytes()
    check(data)
    damaged = bytearray(data)
    damaged[-5] ^= 1
    try:
        check(damaged)
    except AssertionError:
        pass
    else:
        raise AssertionError("Corrupt PNG accepted")
    print(f"PASS {len(data)} bytes")
