import unicodedata


def ascii_name(text):
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").strip()
