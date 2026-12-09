import struct


def u16(data, at):
    return struct.unpack_from("<H", data, at)[0]


def i16(data, at):
    return struct.unpack_from("<h", data, at)[0]


def read_string(data, at):
    length = u16(data, at)
    return data[at + 2:at + 2 + length].decode("latin-1"), at + 2 + length


def skip_strings(data, at, count):
    for _ in range(count):
        _, at = read_string(data, at)
    return at


def encode_string(text):
    return struct.pack("<H", len(text)) + text.encode("latin-1")


def valid_name_part(part):
    return bool(part) and len(part) <= 40 and all(32 <= ord(c) < 127 for c in part)
