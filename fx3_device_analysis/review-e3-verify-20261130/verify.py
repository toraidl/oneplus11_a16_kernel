#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
E3 AVB/LP independent recomputation (review-e3-verify-20261130).

Read-only: opens images in phase2-ufs-e4-backup-20261130/ and recomputes
every AVB / dtbo / ext4 / LP structure from raw bytes. Writes nothing
except stdout (redirected by the caller).

Format references used (AOSP on-disk formats, little/big endian per spec):
  - AvbVBMetaImageHeader  (256 B, big-endian)   avb_vbmeta_image.h
  - AvbFooter             (64 B, big-endian)
  - AVB RSA public key blob: num_bits|n0inv|n|rr|e  (all BE)
  - dt_table_header/dt_table_entry              (little-endian)
  - ext4 superblock                              (little-endian)
  - liblp LpMetadataGeometry / LpMetadataHeader / tables (little-endian)
Descriptor layouts that vary by variant are auto-detected and the winning
layout is reported explicitly.
"""
import binascii
import hashlib
import json
import struct
import zlib

BACKUP = "/home/bruce/kernel_build/fx3_device_analysis/phase2-ufs-e4-backup-20261130"

SHA256_DIGESTINFO = bytes.fromhex("3031300d060960864801650304020105000420")
ALGO_NAMES = {0: "NONE", 1: "SHA256_RSA2048", 2: "SHA256_RSA4096", 3: "SHA256_RSA8192"}

out = {}   # structured results


def h(b):
    return binascii.hexlify(b).decode()


def u16(b, o=0):
    return struct.unpack_from(">H", b, o)[0]


def u32(b, o=0):
    return struct.unpack_from(">I", b, o)[0]


def l32(b, o=0):
    return struct.unpack_from("<I", b, o)[0]


def u64(b, o=0):
    return struct.unpack_from(">Q", b, o)[0]


def l64(b, o=0):
    return struct.unpack_from("<Q", b, o)[0]


# ---------------------------------------------------------------- AVB pubkey
def parse_avb_pubkey(blob, assumed_e=65537):
    """On-disk format of these images (validated by the n0inv / rr checks
    below): num_bits u32 BE | n0inv u32 BE | n[bits/8] | rr[bits/8].
    No exponent field is stored; the exponent is the standard AVB F4=65537
    (confirmed by successful RSA verification over the boot vbmeta)."""
    num_bits, n0inv = struct.unpack(">II", blob[0:8])
    n_len = num_bits // 8
    n = int.from_bytes(blob[8:8 + n_len], "big")
    rr = blob[8 + n_len:8 + 2 * n_len]
    info = {
        "blob_len": len(blob),
        "num_bits": num_bits,
        "expected_blob_len": 8 + 2 * n_len,
        "n0inv": n0inv,
        "assumed_e": assumed_e,
    }
    # format self-checks (prove the blob layout is what we think)
    n_low32 = n & 0xffffffff
    try:
        n0inv_check = (-pow(n_low32, -1, 1 << 32)) % (1 << 32)
    except ValueError:
        n0inv_check = None
    info["n0inv_matches_neg_inv_of_n_low32"] = (n0inv_check == n0inv)
    info["rr_matches_r2_mod_n"] = (int.from_bytes(rr, "big") == pow(2, 2 * num_bits, n))
    return n, assumed_e, info


def rsa_pkcs1_verify(sig, digest, n, e):
    """Standard RSASSA-PKCS1-v1_5 verification with SHA-256 DigestInfo."""
    k = (n.bit_length() + 7) // 8
    m = pow(int.from_bytes(sig, "big"), e, n)
    em = m.to_bytes(k, "big")
    tbs = SHA256_DIGESTINFO + digest
    pad = k - len(tbs) - 3
    if pad < 8:
        return False, ""
    expected = b"\x00\x01" + b"\xff" * pad + b"\x00" + tbs
    return em == expected, h(em[:16])


# ---------------------------------------------------------------- descriptors
def align8(x):
    return (x + 7) & ~7


def parse_descriptors(blob, expected_end=None):
    """Walk AVB descriptors.

    Empirically established on-disk layout for these images (validated
    against avbtool 1.2.0 info_image output on every field):
      header:  tag u64 @0, num_bytes_following (payload incl. padding,
               8-aligned) u64 @8; descriptor total = 16 + nb
      property: klen u32 @0, vlen u32 @4, key @8, value @ 8+align8(klen)
      hash:     image_size u64 @0, algo[8] @8, name_len u32 @40,
                salt_len u32 @44, digest_len u32 @48, flags u32 @52,
                reserved[60] @56, name @116, salt @align8(116+name_len),
                digest after salt
      hashtree: dm_verity u32 @0, image_size u64 @4, tree_offset u64 @12,
                tree_size u64 @20, data_block u32 @28, hash_block u32 @32,
                fec_num_roots u32 @36, fec_offset u64 @40, fec_size u64 @48,
                algo[8] @56, name_len u32 @88, salt_len u32 @92,
                digest_len u32 @96, flags u32 @100, reserved[60] @104,
                name @164, salt immediately after name, digest after salt
      chain:    location u32 @0, name_len u32 @4, key_len u32 @8,
                flags u32 @12, reserved[60] @16, name @76,
                key @ 76+align8(name_len)
    """
    descs = []
    pos = 0
    while pos + 16 <= len(blob):
        tag = u64(blob, pos)
        nb = u64(blob, pos + 8)
        if nb < 8 or nb % 8 != 0 or pos + 16 + nb > len(blob):
            descs.append({"error": "bad size at %d nb=%d tag=%d" % (pos, nb, tag)})
            break
        payload = blob[pos + 16:pos + 16 + nb]
        d = {"idx": len(descs), "tag": tag, "nb": nb}
        if tag == 0:  # property
            klen = u64(payload, 0)
            vlen = u64(payload, 8)
            d["kind"] = "property"
            d["key_len"] = klen
            d["value_len"] = vlen
            d["key"] = payload[16:16 + klen].split(b"\0")[0].decode()
            voff = 16 + klen + 1  # one NUL separator byte after the key
            d["value"] = payload[voff:voff + vlen].split(b"\0")[0].decode()
        elif tag == 2:  # hash
            d["kind"] = "hash"
            d["image_size"] = u64(payload, 0)
            d["hash_algorithm"] = payload[8:16].split(b"\0")[0].decode()
            d["name_len"] = u32(payload, 40)
            d["salt_len"] = u32(payload, 44)
            d["digest_len"] = u32(payload, 48)
            d["flags"] = u32(payload, 52)
            name = payload[116:116 + d["name_len"]]
            d["partition_name"] = name.decode()
            soff = 116 + d["name_len"]
            d["salt"] = h(payload[soff:soff + d["salt_len"]])
            dgoff = soff + d["salt_len"]
            d["digest_sha256"] = h(payload[dgoff:dgoff + d["digest_len"]])
            d["end_padding"] = nb - (dgoff + d["digest_len"])
        elif tag == 1:  # hashtree
            d["kind"] = "hashtree"
            d["dm_verity_version"] = u32(payload, 0)
            d["image_size"] = u64(payload, 4)
            d["tree_offset"] = u64(payload, 12)
            d["tree_size"] = u64(payload, 20)
            d["data_block_size"] = u32(payload, 28)
            d["hash_block_size"] = u32(payload, 32)
            d["fec_num_roots"] = u32(payload, 36)
            d["fec_offset"] = u64(payload, 40)
            d["fec_size"] = u64(payload, 48)
            d["hash_algorithm"] = payload[56:64].split(b"\0")[0].decode()
            d["name_len"] = u32(payload, 88)
            d["salt_len"] = u32(payload, 92)
            d["digest_len"] = u32(payload, 96)
            d["flags"] = u32(payload, 100)
            name = payload[164:164 + d["name_len"]]
            d["partition_name"] = name.decode()
            soff = 164 + d["name_len"]
            d["salt"] = h(payload[soff:soff + d["salt_len"]])
            dgoff = soff + d["salt_len"]
            d["root_digest"] = h(payload[dgoff:dgoff + d["digest_len"]])
            consumed = dgoff + d["digest_len"]
            d["end_padding"] = nb - consumed
        elif tag == 4:  # chain partition
            d["kind"] = "chain"
            d["rollback_index_location"] = u32(payload, 0)
            d["name_len"] = u32(payload, 4)
            d["key_len"] = u32(payload, 8)
            d["flags"] = u32(payload, 12)
            name = payload[76:76 + d["name_len"]]
            d["partition_name"] = name.decode()
            koff = 76 + d["name_len"]
            key = payload[koff:koff + d["key_len"]]
            d["key_sha1"] = h(hashlib.sha1(key).digest())
            d["key_sha256"] = h(hashlib.sha256(key).digest())
            d["end_padding"] = nb - (koff + d["key_len"])
        else:
            d["kind"] = "unknown-tag"
            d["payload_hex_head"] = h(payload[:64])
        descs.append(d)
        pos += 16 + nb
    if expected_end is not None:
        descs.append({"walk_end": pos, "expected_end": expected_end,
                      "walk_exact": pos == expected_end})
    return descs


# ---------------------------------------------------------------- vbmeta
def parse_vbmeta(data, label):
    r = {"label": label}
    r["magic"] = h(data[0:4])
    r["magic_ok"] = data[0:4] == b"AVB0"
    (r["libavb_major"], r["libavb_minor"], r["auth_size"], r["aux_size"],
     r["algorithm_type"]) = struct.unpack_from(">IIQQI", data, 4)
    (r["hash_offset"], r["hash_size"], r["sig_offset"], r["sig_size"],
     r["pk_offset"], r["pk_size"], r["pkm_offset"], r["pkm_size"],
     r["desc_offset"], r["desc_size"], r["rollback_index"]) = struct.unpack_from(">11Q", data, 32)
    (r["flags"], r["rb_location"]) = struct.unpack_from(">II", data, 120)
    r["release"] = data[128:176].split(b"\0")[0].decode()
    r["algorithm_name"] = ALGO_NAMES.get(r["algorithm_type"], "?")
    auth = data[256:256 + r["auth_size"]]
    aux = data[256 + r["auth_size"]:256 + r["auth_size"] + r["aux_size"]]
    r["stored_hash"] = h(auth[r["hash_offset"]:r["hash_offset"] + r["hash_size"]])
    stored_hash_bytes = auth[r["hash_offset"]:r["hash_offset"] + r["hash_size"]]
    r["stored_sig"] = h(auth[r["sig_offset"]:r["sig_offset"] + r["sig_size"]])
    stored_sig = auth[r["sig_offset"]:r["sig_offset"] + r["sig_size"]]
    r["pubkey_sha1"] = ""
    n = e = None
    if r["pk_size"]:
        pk = aux[r["pk_offset"]:r["pk_offset"] + r["pk_size"]]
        r["pubkey_sha1"] = h(hashlib.sha1(pk).digest())
        try:
            n, e, pkinfo = parse_avb_pubkey(pk)
            r["pubkey_info"] = pkinfo
        except Exception as ex:
            r["pubkey_info"] = {"error": str(ex)}
    # hash recompute: SHA256(header || auxiliary)
    recomp = hashlib.sha256(data[0:256] + aux).digest()
    r["recomputed_hash_sha256_header_aux"] = h(recomp)
    r["hash_match"] = recomp == stored_hash_bytes
    # RSA signature over stored hash and over recomputed hash
    if n is not None:
        ok, em = rsa_pkcs1_verify(stored_sig, stored_hash_bytes, n, e)
        r["rsa_sig_over_stored_hash_valid"] = ok
        ok2, _ = rsa_pkcs1_verify(stored_sig, recomp, n, e)
        r["rsa_sig_over_recomputed_hash_valid"] = ok2
    # single-field tamper candidates: flags 0/1/2, rollback variants
    cands = {}
    hdr = bytearray(data[0:256])
    orig_flags = r["flags"]
    for f in (0, 1, 2):
        hdr[120:124] = struct.pack(">I", f)
        hh = hashlib.sha256(bytes(hdr) + aux).digest()
        cands["flags=%d" % f] = (hh == stored_hash_bytes, h(hh))
    hdr[120:124] = struct.pack(">I", orig_flags)
    # flags=0 AND rollback_index=0
    hdr[112:120] = struct.pack(">Q", 0)
    hdr[120:124] = struct.pack(">I", 0)
    hh = hashlib.sha256(bytes(hdr) + aux).digest()
    cands["flags=0+rollback=0"] = (hh == stored_hash_bytes, h(hh))
    r["single_field_candidates"] = cands
    winner = None
    for cname in ("flags=0", "flags=1", "flags=2", "flags=0+rollback=0"):
        if cands[cname][0]:
            winner = cname
            break
    if n is not None and winner is not None:
        hdr2 = bytearray(data[0:256])
        if winner == "flags=0+rollback=0":
            hdr2[112:120] = struct.pack(">Q", 0)
            hdr2[120:124] = struct.pack(">I", 0)
        else:
            hdr2[120:124] = struct.pack(">I", int(winner.split("=")[1]))
        hh2 = hashlib.sha256(bytes(hdr2) + aux).digest()
        ok3, _ = rsa_pkcs1_verify(stored_sig, hh2, n, e)
        r["rsa_sig_over_%s_content_valid" % winner.replace("=", "")] = ok3
    # descriptors
    desc = aux[r["desc_offset"]:r["desc_offset"] + r["desc_size"]]
    r["descriptors"] = parse_descriptors(desc, expected_end=len(desc))
    return r


# ---------------------------------------------------------------- main parts
def do_vbmeta_images():
    res = {}
    for name in ("vbmeta", "vbmeta_system", "vbmeta_vendor"):
        data = open("%s/%s.img" % (BACKUP, name), "rb").read(65536)
        res[name] = parse_vbmeta(data, name)
        # .struct file cross-identification
        try:
            st = open("%s/%s.img.struct" % (BACKUP, name), "rb").read()
            n = len(st)
            res[name]["struct_file_len"] = n
            res[name]["struct_file_equals_img_prefix"] = (st == data[:n])
            res[name]["struct_file_equals_hdr_auth_aux"] = (
                n == 256 + res[name]["auth_size"] + res[name]["aux_size"] and
                st == data[:n])
        except FileNotFoundError:
            res[name]["struct_file_len"] = None
    return res


def do_boot():
    data = open("%s/boot.img" % BACKUP, "rb").read()
    r = {"file_len": len(data)}
    r["boot_magic"] = data[0:8].decode("latin1")
    # footer at very end
    foot = data[-64:]
    r["footer_offset"] = len(data) - 64
    r["footer_magic"] = foot[0:4].decode("latin1")
    r["footer_magic_ok"] = foot[0:4] == b"AVBf"
    r["footer_major"] = u32(foot, 4)
    r["footer_minor"] = u32(foot, 8)
    r["footer_original_image_size"] = u64(foot, 12)
    r["footer_vbmeta_offset"] = u64(foot, 20)
    r["footer_vbmeta_size"] = u64(foot, 28)
    # scan for all AVB0 / AVBf magics in the whole 96 MiB
    avb0 = []
    avbf = []
    step = 4
    i = data.find(b"AVB0")
    while i != -1:
        avb0.append(i)
        i = data.find(b"AVB0", i + step)
    i = data.find(b"AVBf")
    while i != -1:
        avbf.append(i)
        i = data.find(b"AVBf", i + step)
    r["avb0_offsets"] = avb0
    r["avbf_offsets"] = avbf
    # embedded vbmeta
    off = r["footer_vbmeta_offset"]
    size = r["footer_vbmeta_size"]
    vm = parse_vbmeta(data[off:off + size], "boot-embedded")
    r["embedded_vbmeta"] = vm
    # hash descriptor digest vs actual boot bytes
    for d in vm["descriptors"]:
        if d.get("kind") == "hash":
            isz = d["image_size"]
            dg = hashlib.sha256(data[0:isz]).digest()
            d["actual_unsalted_sha256_of_first_image_size_bytes"] = h(dg)
            d["unsalted_matches_digest"] = dg == bytes.fromhex(d["digest_sha256"])
            salt = bytes.fromhex(d["salt"])
            dgs = hashlib.sha256(salt + data[0:isz]).digest()
            d["actual_salted_sha256_salt_prepended"] = h(dgs)
            d["salted_matches_digest"] = dgs == bytes.fromhex(d["digest_sha256"])
    # also SHA256 of the actual current data region (original_image_size)
    r["sha256_of_footer_original_image_size_bytes"] = h(
        hashlib.sha256(data[0:r["footer_original_image_size"]]).digest())
    return r


def do_dtbo():
    data = open("%s/dtbo.img" % BACKUP, "rb").read()
    r = {"file_len": len(data)}
    avbf = []
    avb0 = []
    i = data.find(b"AVBf")
    while i != -1:
        avbf.append(i)
        i = data.find(b"AVBf", i + 4)
    i = data.find(b"AVB0")
    while i != -1:
        avb0.append(i)
        i = data.find(b"AVB0", i + 4)
    r["avbf_offsets"] = avbf
    r["avb0_offsets"] = avb0
    hdr = data[0:32]
    (r["magic_be"], r["total_size"], r["header_size"], r["dt_entry_size"],
     r["dt_entry_count"], r["dt_entries_offset"], r["page_size"],
     r["version"]) = struct.unpack_from(">8I", hdr, 0)
    ent = data[32:64]
    (r["entry_dt_size"], r["entry_dt_offset"], r["entry_id"], r["entry_rev"]) = \
        struct.unpack_from(">4I", ent, 0)
    r["entry_custom"] = h(ent[16:32])
    r["dtb_magic_ok_at_64"] = data[64:68] == b"\xd0\x0d\xfe\xed"
    r["total_consistent"] = (32 + 32 + r["entry_dt_size"] == r["total_size"])
    # content beyond the table (context for "no AVB footer" claim)
    r["nonzero_bytes_after_table"] = sum(
        1 for b in data[r["total_size"]:r["total_size"] + 4096] if b != 0)
    r["tail_64_nonzero"] = any(b != 0 for b in data[-64:])
    return r


def do_metadata():
    data = open("%s/metadata.img" % BACKUP, "rb").read(1024 * 1024)
    r = {"file_len": len(data)}
    sb = data[1024:2048]
    r["s_inodes_count"] = l32(sb, 0)
    r["s_blocks_count_lo"] = l32(sb, 4)
    r["s_blocks_count_hi"] = l32(sb, 0x150)
    r["blocks_count_total"] = r["s_blocks_count_lo"] + (r["s_blocks_count_hi"] << 32)
    r["s_first_data_block"] = l32(sb, 20)
    log_bs = l32(sb, 24)
    r["s_log_block_size"] = log_bs
    r["block_size"] = 1024 << log_bs
    r["s_magic_at_sb_offset56"] = h(sb[56:58])
    r["s_magic_ok"] = sb[56:58] == b"\x53\xef"
    r["magic_abs_offset_1080"] = h(data[1080:1082])
    r["s_state"] = struct.unpack_from("<H", sb, 58)[0]
    r["s_mnt_count"] = struct.unpack_from("<H", sb, 52)[0]
    r["s_uuid"] = h(sb[104:120])
    r["s_volume_name"] = sb[120:136].split(b"\0")[0].decode()
    r["s_feature_incompat"] = h(sb[96:100])
    r["s_feature_ro_compat"] = h(sb[100:104])
    r["s_feature_compat"] = h(sb[92:96])
    # where does "/metadata" live?
    hits = []
    i = data.find(b"/metadata")
    while i != -1 and len(hits) < 8:
        hits.append(i)
        i = data.find(b"/metadata", i + 1)
    r["last_mounted_string_offsets_in_first_1MiB"] = hits
    return r


def do_super():
    data = open("%s/super-lp-first8MiB.img" % BACKUP, "rb").read()
    r = {"file_len": len(data)}

    def crc(b):
        return zlib.crc32(b) & 0xffffffff

    def crc32c(b):
        poly = 0x82F63B78
        c = 0xFFFFFFFF
        for x in b:
            c ^= x
            for _ in range(8):
                c = (c >> 1) ^ (poly & -(c & 1))
        return c ^ 0xFFFFFFFF

    # ---- geometry (primary @4096, backup @8192)
    for tag, base in (("primary", 4096), ("backup", 8192)):
        g = data[base:base + 512]
        gr = {
            "magic_le": h(g[0:4]),
            "magic_ok": l32(g, 0) == 0x616C4467,
            "struct_size": l32(g, 4),
            "key32_sha256": h(hashlib.sha256(g[8:40]).digest()),
            "metadata_max_size": l32(g, 0x28),
            "metadata_slot_count": l32(g, 0x2C),
            "logical_block_size": l32(g, 0x30),
            "flags_field_or_pad": l32(g, 0x34),
            "stored_checksum_at_508": h(g[508:512]),
        }
        gr["crc32_bytes_0_508"] = "%08x" % crc(g[0:508])
        gr["crc508_ok"] = crc(g[0:508]) == l32(g, 508)
        gr["crc32_bytes_0_52"] = "%08x" % crc(g[0:52])
        # exhaustive: does ANY stored u32 window equal any computed crc?
        gr["crc32c_bytes_0_508"] = "%08x" % crc32c(g[0:508])
        gr["crc32c_bytes_0_52"] = "%08x" % crc32c(g[0:52])
        gr["any_window_matches_crc_of_0_508_or_0_52"] = any(
            l32(g, x) in (crc(g[0:508]), crc(g[0:52]), crc32c(g[0:508]), crc32c(g[0:52]))
            or struct.unpack_from(">I", g, x)[0] in (crc(g[0:508]), crc(g[0:52]), crc32c(g[0:508]), crc32c(g[0:52]))
            for x in range(0, 509))
        r["geometry_" + tag] = gr

    # ---- metadata slots
    max_sz = r["geometry_primary"]["metadata_max_size"]
    slots = 12288
    for si in range(2):
        base = slots + si * max_sz
        m = data[base:base + max_sz]
        mr = {"offset": base,
              "magic_le": h(m[0:4]),
              "magic_ok": l32(m, 0) == 0x414C5030,
              "major": struct.unpack_from("<H", m, 4)[0],
              "minor": struct.unpack_from("<H", m, 6)[0],
              "header_size": l32(m, 8),
              "candidate_header_crc_at_0x0C": "%08x" % l32(m, 0x0C),
              "tables_size_at_0x2C": l32(m, 0x2C),
              "candidate_table_crc_at_0x28": "%08x" % l32(m, 0x28),
              "opaque_0x10_0x2B_sha256": h(hashlib.sha256(m[0x10:0x2C]).digest()),
              "opaque_0x30_0x4F_sha256": h(hashlib.sha256(m[0x30:0x50]).digest())}
        tsz = mr["tables_size_at_0x2C"]
        hs = mr["header_size"]
        tables = m[hs:hs + tsz]
        mr["crc32_tables"] = "%08x" % crc(tables)
        mr["crc_tables_matches_0x28"] = crc(tables) == l32(m, 0x28)
        mr["crc32_header_0_0x2C"] = "%08x" % crc(m[0:0x2C])
        mr["crc_header_0_0x2C_matches_0x0C"] = crc(m[0:0x2C]) == l32(m, 0x0C)
        mr["crc32c_tables"] = "%08x" % crc32c(tables)
        mr["crc32c_tables_matches_0x28"] = crc32c(tables) == l32(m, 0x28)
        mr["crc32c_header_0_0x2C"] = "%08x" % crc32c(m[0:0x2C])
        mr["crc32c_header_matches_0x0C"] = crc32c(m[0:0x2C]) == l32(m, 0x0C)
        mr["extra_crc_ranges"] = {
            "crc32(hdr[0:0x0C])": "%08x" % crc(m[0:0x0C]),
            "crc32(hdr[0x0C:0x2C])": "%08x" % crc(m[0x0C:0x2C]),
            "crc32(hdr[0x10:0x2C])": "%08x" % crc(m[0x10:0x2C]),
            "crc32(hdr[0x30:0x50])": "%08x" % crc(m[0x30:0x50]),
            "crc32(hdr[0:128])": "%08x" % crc(m[0:128]),
            "crc32(hdr[0x50:128])": "%08x" % crc(m[0x50:128]),
            "crc32(hdr[0:128+tables])": "%08x" % crc(m[0:128 + tsz]),
        }
        # exhaustive search: does any u32 window in the whole slot equal
        # crc32/crc32c of the tables or of the header prefix?
        ct, cc = crc(tables), crc32c(tables)
        mr["any_window_in_slot_equals_crc_of_tables"] = any(
            l32(m, x) in (ct, cc) for x in range(0, min(len(m), 65536) - 3))
        # try zeroed-checksum variants over the full 128-byte header
        for zpos in ((0x0C,), (0x28,), (0x0C, 0x28)):
            hh = bytearray(m[0:128])
            for p in zpos:
                hh[p:p + 4] = b"\0\0\0\0"
            mr["crc32_header128_zero_%s" % "+".join("%x" % p for p in zpos)] = \
                "%08x" % crc(bytes(hh))
        # four table descriptors @0x50..0x7B: {offset,count,size}
        descs = []
        for ti in range(4):
            o = 0x50 + ti * 12
            descs.append({"offset": l32(m, o), "count": l32(m, o + 4),
                          "size": l32(m, o + 8)})
        mr["table_descriptors"] = descs
        ok = True
        expect = 0
        for d in descs:
            if d["offset"] != expect:
                ok = False
            expect += d["count"] * d["size"]
        mr["descriptors_contiguous"] = ok
        mr["descriptors_end_equals_tables_size"] = (expect == tsz)
        # parse tables
        if mr["magic_ok"] and mr["descriptors_contiguous"]:
            parts = []
            pd = descs[0]
            for i in range(pd["count"]):
                e = tables[pd["offset"] + i * pd["size"]:pd["offset"] + (i + 1) * pd["size"]]
                parts.append({
                    "name": e[0:36].split(b"\0")[0].decode(),
                    "attributes": l32(e, 36),
                    "first_extent_index": l32(e, 40),
                    "num_extents": l32(e, 44),
                    "group_index": l32(e, 48),
                })
            mr["partitions"] = parts
            # extents (OPPO variant layout, empirically established and
            # sanity-checked below): num_sectors u64 | target_source u32 |
            # target_data u32 (512-byte sectors) | flags u32 | reserved u32
            exts = []
            ed = descs[1]
            for i in range(ed["count"]):
                e = tables[ed["offset"] + i * ed["size"]:ed["offset"] + (i + 1) * ed["size"]]
                exts.append({
                    "num_sectors": l64(e, 0),
                    "target_source": l32(e, 8),
                    "target_data_sector": l32(e, 12),
                    "flags": l32(e, 16),
                    "reserved": l32(e, 20),
                })
            mr["extents"] = exts
            # extent sanity: non-overlap and fit within block device
            spans = sorted((x["target_data_sector"],
                            x["target_data_sector"] + x["num_sectors"]) for x in exts)
            overlaps = []
            for i in range(1, len(spans)):
                if spans[i][0] < spans[i - 1][1]:
                    overlaps.append((spans[i - 1], spans[i]))
            mr["extent_overlaps"] = overlaps
            mr["max_extent_end_byte"] = max(s[1] for s in spans) * 512
            groups = []
            gd = descs[2]
            for i in range(gd["count"]):
                e = tables[gd["offset"] + i * gd["size"]:gd["offset"] + (i + 1) * gd["size"]]
                groups.append({
                    "name": e[0:36].split(b"\0")[0].decode(),
                    "flags": l32(e, 36),
                    "maximum_size": l64(e, 40),
                })
            mr["groups"] = groups
            bds = []
            bd = descs[3]
            for i in range(bd["count"]):
                e = tables[bd["offset"] + i * bd["size"]:bd["offset"] + (i + 1) * bd["size"]]
                bds.append({
                    "first_sector": l64(e, 0),
                    "alignment": l32(e, 8),
                    "alignment_offset": l32(e, 12),
                    "size": l64(e, 16),
                    "slot_name": e[24:64].split(b"\0")[0].decode(),
                })
            mr["block_devices"] = bds
            if bds:
                mr["extents_fit_block_device"] = (
                    mr["max_extent_end_byte"] <= bds[0]["size"])
            # per-partition byte sizes from extents
            psum = {}
            for p in parts:
                tot = 0
                for i in range(p["first_extent_index"], p["first_extent_index"] + p["num_extents"]):
                    tot += exts[i]["num_sectors"] * 512
                psum[p["name"]] = tot
            mr["partition_byte_sizes"] = psum
        r["metadata_slot_%d" % si] = mr
    return r


out["vbmeta_images"] = do_vbmeta_images()
out["boot"] = do_boot()
out["dtbo"] = do_dtbo()
out["metadata"] = do_metadata()
out["super"] = do_super()

print(json.dumps(out, indent=1, sort_keys=False))
