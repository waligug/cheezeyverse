import struct

from .errors import CodecError

# Seven consecutive int32 salaries, the only 32-bit field in a record. Fixed from T1, not from S, E or R:
# a variable-length block sits in front. Verified 530/530 against the game's own export (an off-by-one
# read of T1+113 returned 256000000, the same bytes shifted).
CONTRACT_YEARS = 7
CONTRACT_FROM_T1 = 114
CONTRACT_MAX = 2_000_000_000
SIGNING_CONTRACT = 1_000_000  # same token salary the v1 generator uses
# Longer than one year on purpose: a one-year deal expires at the next rollover's free agency.
SIGNING_YEARS = 3


def contract_at(data, player):
    at = player.T1 + CONTRACT_FROM_T1
    if at < 0 or at + 4 * CONTRACT_YEARS > len(data):
        raise CodecError(f"contract block for {player.name} falls outside the file")
    return at


def read_contract(data, player):
    return list(struct.unpack_from(f"<{CONTRACT_YEARS}i", data, contract_at(data, player)))


def write_contract(data, player, salaries):
    values = list(salaries or [])
    if len(values) > CONTRACT_YEARS:
        raise CodecError(f"a contract runs at most {CONTRACT_YEARS} years, got {len(values)}")
    values += [0] * (CONTRACT_YEARS - len(values))
    out = []
    for year, value in enumerate(values, 1):
        try:
            value = int(value)
        except (TypeError, ValueError):
            raise CodecError(f"contract year {year} is not a number: {value!r}") from None
        if not 0 <= value <= CONTRACT_MAX:
            raise CodecError(f"contract year {year} = {value} out of range 0..{CONTRACT_MAX}")
        out.append(value)
    struct.pack_into(f"<{CONTRACT_YEARS}i", data, contract_at(data, player), *out)
    player.contract = out
    return out


def ensure_paid(data, player, years=None):
    # all zeros means NO contract, and the game releases a contract-less player on load under Full Finances
    if any(read_contract(data, player)):
        return False
    try:
        count = max(1, min(int(SIGNING_YEARS if years is None else years), CONTRACT_YEARS))
    except (TypeError, ValueError):
        count = SIGNING_YEARS
    write_contract(data, player, [SIGNING_CONTRACT] * count)
    return True
