"""Penyaring kecil yang dipakai bersama oleh crawler yang situsnya tidak bisa menyaring sendiri."""

COUNTRY_WIDE = {"", "indonesia", "all", "any"}


def title_matches(title, keywords):
    """True bila semua kata pada keywords ada di judul (urutan bebas)."""
    title = title.lower()
    return all(word in title for word in keywords.lower().split())


def location_matches(job_location, location):
    """True bila lokasi lowongan memuat kota yang dicari, atau pencarian mencakup seluruh Indonesia."""
    wanted = (location or "").strip().lower()
    return wanted in COUNTRY_WIDE or wanted in job_location.lower()
