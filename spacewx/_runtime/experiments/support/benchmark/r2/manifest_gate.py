"""Verify the exact R2 roster bytes, including the minimized public archive."""

from hashlib import sha256
from zipfile import ZipFile

MANIFEST_SHA = "bd09b921d6bc76fd087d2f9641e87b8d6d0e35eab773998a2eed73f0e8de57e6"
PUBLIC_MEMBERS = {
    "wind_raw_file_manifest.json": "ae6c59d5bd35ef5db7391aa3dd475f267941ca4ad6751fca41c7c58683417ed0",
    "c2_scalar_raw_file_manifest.json": "904353d359110c55fb9cac4f1e93444424aadc0c55ab70c3fa18f0846a07310a",
    "c1_wind_b72_origins.jsonl.gz": "7be00e384bb2dcf4896fb8680751dbbb2dabfca4a1a7b7beedc295b5e95201d0",
    "c2_dst24_origins.jsonl.gz": "2219f8c4c098ab70f63135ebe02a011f0df927bc2bf7867b9cc02a0580061839",
    "c2_training_memberships.jsonl.gz": "8ae61f7e2f04a866d6df82340798749033d0ee490933c58b371f175ebe651f52",
    "folds.json": "94696f331f49bcdcca3116e0603f87082063ae4bcf7fea6b6ae0f81a09206524",
}


def verify_manifest(path):
    if sha256(path.read_bytes()).hexdigest() == MANIFEST_SHA:
        return
    with ZipFile(path) as archive:
        if len(archive.namelist()) != len(PUBLIC_MEMBERS) or set(archive.namelist()) != set(PUBLIC_MEMBERS):
            raise ValueError("Unexpected public R2 manifest members")
        for name, expected in PUBLIC_MEMBERS.items():
            if sha256(archive.read(name)).hexdigest() != expected:
                raise ValueError(f"Unexpected R2 manifest bytes: {name}")
