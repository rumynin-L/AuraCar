#!/usr/bin/env python3
"""Open a Rocket League cooked .upk into a plain (decrypted+decompressed) UE3 view.

RL layout (ArVer 868, licensee >= 22, PKG_Cooked):
  - summary: tag@0, packed ver@4 (ver=low16, licensee=high16), HeadersSize@8,
    flags@12, "None"@16, licensee2@21, NameCount@25, NameOffset@29, ExpCount@33,
    ExpOffset@37, ImpCount@41, ImpOffset@45, DependsOffset@49, DependsEnd@53,
    3 ints @57..65, Guid@69, GenCount@85, gens(12B each), EngineVersion,
    CookerVersion, CompressionFlags, CompressedChunks TArray, U3unk60,
    then RL extras: AdditionalPackagesToCook TArray<FString>, NumUnknownStructs
    structs (5 ints + TArray<int32> each), GarbageSize, CompressedChunkInfoOffset,
    LastBlockSize (+ zero ints on licensee 34), ending exactly at NameOffset.
  - [NameOffset .. HeadersSize): AES-256-ECB encrypted. Contains name/import/
    export/depends tables, then at NameOffset+CompressedChunkInfoOffset
    (== DependsOffset) the top-level chunk table, then GarbageSize bytes of
    padding (a byte ramp).
  - top-level chunk table: int32 count, then entries of 36 bytes:
      int64 uncomp_offset, int32 uncomp_size, int64 file_offset, int32 region_size,
      3 zero int32.  file_offset region = super-chunk.
  - super-chunk region: [tag c1 83 2a 9e][int block][int total_comp]
    [int total_uncomp] then int32 pairs (cs_i, us_i) until sum(cs)==total_comp,
    then the zlib streams (one per pair) back to back.  region_size = dir + sum(cs).
  - logical view: virt = raw[:NameOffset] + tables[:chunk_info_off] + stream,
    so the stream starts at logical DependsOffset and export SerialOffsets
    index directly into virt.
"""
import struct, zlib
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

KEY = bytes([
    0xC7,0xDF,0x6B,0x13,0x25,0x2A,0xCC,0x71,0x47,0xBB,0x51,0xC9,0x8A,0xD7,0xE3,0x4B,
    0x7F,0xE5,0x00,0xB7,0x7F,0xA5,0xFA,0xB2,0x93,0xE2,0xF2,0x4E,0x6B,0x17,0xE7,0x79,
])
TAG = b"\xc1\x83\x2a\x9e"

def aes_ecb_decrypt(data):
    n = len(data) // 16 * 16
    d = Cipher(algorithms.AES(KEY), modes.ECB()).decryptor()
    return d.update(data[:n]) + d.finalize()

def read_fstring(d, p):
    n = struct.unpack_from("<i", d, p)[0]; p += 4
    if n == 0:
        return "", p
    if n > 0:
        s = d[p:p+n-1].decode("ascii", "replace"); p += n
    else:
        nb = (-n)*2
        s = d[p:p+nb-2].decode("utf-16-le", "replace"); p += nb
    return s, p

class RLFile:
    def __init__(self, path):
        self.raw = open(path, "rb").read()
        r = self.raw
        v = struct.unpack_from("<I", r, 4)[0]
        self.file_version, self.licensee = v & 0xFFFF, v >> 16
        self.headersize = struct.unpack_from("<i", r, 8)[0]
        self.namecount, self.nameoff = struct.unpack_from("<2i", r, 25)
        self.expcount, self.expoff = struct.unpack_from("<2i", r, 33)
        self.impcount, self.impoff = struct.unpack_from("<2i", r, 41)
        self.depends_off = struct.unpack_from("<i", r, 49)[0]
        # --- walk the plaintext summary tail ---
        p = 85                    # after Guid
        gencount = struct.unpack_from("<i", r, p)[0]; p += 4
        p += gencount * 12        # generations
        p += 12                   # EngineVersion, CookerVersion, CompressionFlags
        nch = struct.unpack_from("<i", r, p)[0]; p += 4 + nch*16
        p += 4                    # U3unk60
        cnt = struct.unpack_from("<i", r, p)[0]; p += 4
        for _ in range(cnt):
            _, p = read_fstring(r, p)
        nunk = struct.unpack_from("<i", r, p)[0]; p += 4
        for _ in range(nunk):
            p += 20               # 5 int32
            na = struct.unpack_from("<i", r, p)[0]; p += 4 + na*4
        self.garbage_size, self.chunk_info_off, self.last_block = struct.unpack_from("<3i", r, p)
        p += 12
        while p < self.nameoff:   # licensee 34 pads with zero ints up to NameOffset
            v0 = struct.unpack_from("<i", r, p)[0]
            if v0 != 0:
                raise ValueError(f"non-zero summary tail int @ {p}: {v0}")
            p += 4
        if p != self.nameoff:
            raise ValueError(f"summary walk ended at {p}, NameOffset={self.nameoff}")
        # --- decrypt tables ---
        self.tables = aes_ecb_decrypt(r[self.nameoff:self.headersize])
        if self.nameoff + self.chunk_info_off != self.depends_off:
            raise ValueError(f"chunk table pos {self.nameoff+self.chunk_info_off} "
                             f"!= DependsOffset {self.depends_off}")
        # --- top-level chunk table + super-chunk inflation ---
        n = struct.unpack_from("<i", self.tables, self.chunk_info_off)[0]
        q = self.chunk_info_off + 4
        self.chunks = []
        stream = bytearray()
        expect_uo = self.depends_off
        for i in range(n):
            uo, us, co, cs = struct.unpack_from("<qiqi", self.tables, q)
            q += 36
            dec = self._inflate_super(r[co:co+cs])
            if len(dec) != us:
                raise ValueError(f"super[{i}]: inflated {len(dec)}, table says {us}")
            if uo != expect_uo:
                raise ValueError(f"super[{i}]: uo={uo}, expected {expect_uo}")
            self.chunks.append((uo, us, co, cs))
            stream.extend(dec)
            expect_uo += us
        # --- build virtual plain file ---
        head = bytearray(r[:self.nameoff]) + bytearray(self.tables[:self.chunk_info_off])
        self.stream_start = len(head)          # == DependsOffset
        self.virt = bytes(head) + bytes(stream)
        self._names = None

    @staticmethod
    def _inflate_super(region):
        """Parse one super-chunk (directory + zlib streams) -> plain bytes."""
        if region[:4] != TAG:
            raise ValueError(f"bad super-chunk tag {region[:4].hex()}")
        _blk, total_comp, total_uncomp = struct.unpack_from("<3i", region, 4)
        p = 16
        cs_list, us_list = [], []
        csum = 0
        while csum < total_comp:
            c, u = struct.unpack_from("<2i", region, p); p += 8
            cs_list.append(c); us_list.append(u); csum += c
        if csum != total_comp:
            raise ValueError(f"cs sum {csum} != total_comp {total_comp}")
        out = bytearray()
        q = p
        for i, c in enumerate(cs_list):
            dec = zlib.decompress(region[q:q+c]); q += c
            if len(dec) != us_list[i]:
                raise ValueError(f"chunk {i}: inflated {len(dec)} want {us_list[i]}")
            out.extend(dec)
        if len(out) != total_uncomp:
            raise ValueError(f"super: inflated {len(out)} want {total_uncomp}")
        return bytes(out)

    def blob(self, soff, ssize):
        if ssize == 0:
            return b""
        if soff < self.stream_start:
            raise ValueError(f"blob offset {soff} below stream start {self.stream_start}")
        return self.virt[soff:soff+ssize]

    def names(self):
        if self._names is None:
            out = []
            p = self.nameoff
            d = self.virt
            for _ in range(self.namecount):
                ln = struct.unpack_from("<i", d, p)[0]
                out.append(d[p+4:p+4+ln].decode("ascii", "replace").rstrip("\x00"))
                p += 4 + ln + 8
            self._names = out
        return self._names

def ref(v):
    return "NULL" if v == 0 else (f"imp[{-v-1}]" if v < 0 else f"exp[{v-1}]")

def exports(f):
    """[(name, class_ref_str, outer, serial_size, serial_offset, flags2)]"""
    N = f.names()
    stride = 72 if f.licensee >= 22 else 68
    out = []
    d, p = f.virt, f.expoff
    for _ in range(f.expcount):
        ci, si, oi = struct.unpack_from("<3i", d, p)
        on, onn = struct.unpack_from("<2i", d, p+12)
        ssize, soff = struct.unpack_from("<2i", d, p+32)
        of2 = struct.unpack_from("<I", d, p+28)[0]
        nm = N[on] + (f"_{onn-1}" if onn else "")
        out.append((nm, ref(ci), oi, ssize, soff, of2))
        p += stride
    return out

if __name__ == "__main__":
    import sys, re
    path = sys.argv[1]
    pat = re.compile(sys.argv[2], re.I) if len(sys.argv) > 2 else None
    f = RLFile(path)
    print(f"{path}: ver={f.file_version} lic={f.licensee} names={f.namecount}@{f.nameoff} "
          f"exports={f.expcount}@{f.expoff} imports={f.impcount}@{f.impoff} "
          f"headersize={f.headersize} supers={len(f.chunks)} "
          f"stream_start={f.stream_start} virt_len={len(f.virt)}")
    N = f.names()
    if pat:
        for i, n in enumerate(N):
            if pat.search(n):
                print(f"  name[{i}] {n}")
        for nm, cls, outer, ssize, soff, of2 in exports(f):
            if pat.search(nm):
                print(f"  export {nm!r} cls={cls} outer={ref(outer)} size={ssize} off={soff} flags2={of2:#x}")
