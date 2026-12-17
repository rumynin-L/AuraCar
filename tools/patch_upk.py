#!/usr/bin/env python3
"""Patch build/AssemblyPET.upk into a Rocket League custom-car package.

- 36-bone Octane skeleton (octane_bones_raw.bin), SkeletalDepth 5
- GPU verts rebuilt to Octane format (nuv=3, stride 40), vertices transformed
  into Octane's frame; winding + tangent handedness flipped (det<0)
- Materials[0] -> new MaterialInstanceConstant (parent TexturePaint_2Tex_Color)
- new Texture2D 'AssemblyPETTex': lh layout, all mips/SourceArt = grey DXT1
- sorted name table, 6 new imports, 2 new exports, rebuilt file layout
"""
import struct, sys, os, math, json, shutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mesh_walk import names_of

AP = "build/AssemblyPET.upk"
LH = "build/lesbianhappy.upk"
OCT = "build/octane_bones_raw.bin"
OCT_JSON = "build/octane_bones.json"

def i32(b, o): return struct.unpack_from("<i", b, o)[0]
def u32(b, o): return struct.unpack_from("<I", b, o)[0]
def f32(b, o): return struct.unpack_from("<f", b, o)[0]
def w_i32(b, o, v): struct.pack_into("<i", b, o, v)
def w_u32(b, o, v): struct.pack_into("<I", b, o, v)
def w_f32(b, o, v): struct.pack_into("<f", b, o, v)
def pk(*vals): return struct.pack("<" + "i" * len(vals), *vals)

# ---------------------------------------------------------------- stage 0
print("stage 0: load")
# always work from the pristine backup so reruns are idempotent
ap = bytearray(open(AP + ".orig", "rb").read())
lh = open(LH, "rb").read()
if not os.path.exists(AP + ".orig"):
    shutil.copyfile(AP, AP + ".orig")
    print("  backup ->", AP + ".orig")

hn = i32(ap, 25); hon = i32(ap, 29); hin = i32(ap, 41); hio = i32(ap, 45)
he = i32(ap, 33); heo = i32(ap, 37)
assert (hn, hon, he, heo, hin, hio) == (58, 129, 4, 1762, 6, 1594), "unexpected header"
dep_off = i32(ap, 49)                       # 2034
thumb_off = i32(ap, 53)                     # 2062
tt_off = i32(ap, 65)                        # 15507
hs = i32(ap, 8)                             # 15588
lh_hs = i32(lh, 8)
print(f"  lh header: hs={lh_hs} @97={i32(lh,97)} @101={i32(lh,101)} @105={i32(lh,105)}")
print(f"  ap header: hs={hs} @97={i32(ap,97)} @101={i32(ap,101)} @105={i32(ap,105)}")

def names_from(buf, count, off):
    out, p = [], off
    for _ in range(count):
        ln = struct.unpack_from("<i", buf, p)[0]
        out.append(bytes(buf[p+4:p+4+ln]).decode("ascii", "replace").rstrip("\x00"))
        p += 4 + ln + 8
    return out

ap_names = names_from(ap, hn, hon)
ap_names_list = list(ap_names)
assert ap_names[43] == 'None' and ap_names[25] == 'FL_Disc_jnt'

mesh_soff = i32(ap, 1762 + 68 * 3 + 36)
mesh_size = i32(ap, 1762 + 68 * 3 + 32)
blob = ap[mesh_soff:mesh_soff + mesh_size]
print(f"  mesh blob @{mesh_soff} ({mesh_size}B)")

# lh reference pieces
lhN = names_of(LH, i32(lh, 25), i32(lh, 29))
mic_soff = i32(lh, 2960 + 68 * 3 + 36); mic_size = i32(lh, 2960 + 68 * 3 + 32)
mic_lh = lh[mic_soff:mic_soff + mic_size]
tex_soff_lh = i32(lh, 2960 + 68 * 11 + 36); tex_size = i32(lh, 2960 + 68 * 11 + 32)
tex_lh = lh[tex_soff_lh:tex_soff_lh + tex_size]
print(f"  lh mic @{mic_soff} ({mic_size}B)  tex @{tex_soff_lh} ({tex_size}B)")

# lh tex layout: props [0,376), SourceArt hdr @376, mips @22786, tail @197806
sa_hdr = 376
sa_flags, sa_elems, sa_size, sa_off = struct.unpack_from("<4i", tex_lh, sa_hdr)
assert (sa_flags, sa_elems, sa_size) == (0, 22394, 22394)
miplist = []
q = 22790
cnt = i32(tex_lh, 22786)
for m in range(cnt):
    fl, el, sz, off = struct.unpack_from("<4i", tex_lh, q)
    sx, sy = struct.unpack_from("<2i", tex_lh, q + 16 + sz)
    miplist.append((q, sz, off, sx, sy))
    q += 16 + sz + 8
assert q == 197806, q
print(f"  lh mips: {cnt}, sizes {[m[1] for m in miplist]}")

# octane bones
ob = open(OCT, "rb").read()
oct_json = json.load(open(OCT_JSON))
obones = oct_json["bones"]
assert len(obones) == 36 and len(ob) == 36 * 52

# ---------------------------------------------------------------- mesh parse
print("stage 1: parse mesh blob")
def walk_nested(blob, p):
    """Walk a nested props element (LODInfo / TriangleSortSettings element)."""
    while True:
        nidx, nnum = struct.unpack_from("<2i", blob, p)
        if nidx == 43 and nnum == 0:
            return p + 8
        tidx, tnum, size, arridx = struct.unpack_from("<4i", blob, p + 8)
        t = ap_names[tidx] + (f"_{tnum-1}" if tnum else "")
        q = p + 24
        if t == 'ByteProperty': q += 8 + size
        elif t == 'BoolProperty': q += 1
        elif t in ('IntProperty', 'FloatProperty'): q += size
        elif t == 'StrProperty': q += 4 + i32(blob, q)
        elif t == 'NameProperty': q += 8
        elif t == 'StructProperty': q += 8 + size
        elif t == 'ArrayProperty':
            c = i32(blob, q); q += 4
            nm = ap_names[nidx] + (f"_{nnum-1}" if nnum else "")
            if nm in ('LODInfo', 'TriangleSortSettings'):
                for _ in range(c): q = walk_nested(blob, q)
            else:
                esz = {'ClothingAssets': 4, 'LODMaterialMap': 4, 'bEnableShadowCasting': 1}[nm]
                q += c * esz
        else: raise AssertionError(f"nested type {t}")
        p = q

def parse_mesh(blob):
    m = {}
    p = 4
    # props: walk to None terminator
    while True:
        nidx, nnum = struct.unpack_from("<2i", blob, p)
        if nidx == 43 and nnum == 0:
            p += 8; break
        tidx, tnum, size, arridx = struct.unpack_from("<4i", blob, p + 8)
        t = ap_names[tidx] + (f"_{tnum-1}" if tnum else "")
        q = p + 24
        if t == 'ByteProperty':
            q += 8
            q += size
        elif t == 'BoolProperty': q += 1
        elif t in ('IntProperty', 'FloatProperty'): q += size
        elif t == 'StrProperty':
            q += 4 + i32(blob, q)
        elif t == 'NameProperty': q += 8
        elif t == 'StructProperty': q += 8 + size
        elif t == 'ObjectProperty': q += 4
        elif t == 'ArrayProperty':
            c = i32(blob, q); q += 4
            nm = ap_names[nidx] + (f"_{nnum-1}" if nnum else "")
            if nm in ('LODInfo', 'TriangleSortSettings'):
                for _ in range(c):
                    q = walk_nested(blob, q)
            else:
                esz = {'ClothingAssets': 4, 'LODMaterialMap': 4, 'bEnableShadowCasting': 1}[nm]
                q += c * esz
        else: raise AssertionError(f"type {t}")
        p = q
    m['props_end'] = p
    m['bounds'] = p; p += 28
    m['materials'] = p; c = i32(blob, p); assert c == 1; p += 4 + 4 * c
    m['mesh_origin'] = p; p += 12
    m['rot_origin'] = p; p += 12
    m['refskel'] = p
    bc = i32(blob, p); p += 4 + bc * 52; m['bone_count'] = bc
    m['depth'] = p; p += 4
    lc = i32(blob, p); assert lc == 1; p += 4
    sc = i32(blob, p); p += 4
    m['sec0'] = p; p += 13 * sc
    m['ib'] = p; p += 5
    esz = i32(blob, p); cnt = i32(blob, p + 4); p += 8
    m['ib_data'] = p; m['ib_count'] = cnt; m['ib_esz'] = esz; p += cnt * esz
    ub = i32(blob, p); p += 4 + 2 * ub; m['ub_count'] = ub
    cc = i32(blob, p); p += 4; assert cc == 1
    m['chunk0'] = p
    p += 4                                     # FirstVertex
    rc = i32(blob, p); p += 4
    m['rigid'] = p; m['rigid_count'] = rc; p += rc * 61
    assert i32(blob, p) == 0; p += 4           # SoftCount
    m['cbones_cnt'] = p; bcn = i32(blob, p); p += 4 + 2 * bcn
    m['chunk_tail'] = p; p += 12               # NumRigid, NumSoft, MaxInf
    m['f80'] = p; p += 8
    m['num_verts'] = i32(blob, m['f80'] + 4)
    fc = i32(blob, p); p += 4 + fc; m['f24'] = fc
    m['bulk2'] = p
    fl, el, sz, off = struct.unpack_from("<4i", blob, p); p += 16
    m['bulk2_size'] = sz; m['bulk2_off'] = off; m['bulk2_data'] = p; p += sz
    m['gskin'] = p
    m['nuv'] = i32(blob, p)
    p += 40                                    # nuv,fuv,ppos[,extra] + ext + org
    esz = i32(blob, p); cnt = i32(blob, p + 4); p += 8
    m['gpu'] = p; m['gpu_esz'] = esz; m['gpu_count'] = cnt; p += cnt * esz
    assert i32(blob, p) == 0; p += 4           # EVI
    m['adj'] = p; p += 5
    aesz = i32(blob, p); acnt = i32(blob, p + 4); p += 8
    p += acnt * aesz
    m['tail'] = p
    tc = i32(blob, p); p += 4 + 12 * tc; m['tail_count'] = tc
    m['tail_ints'] = p
    m['tail_ints_size'] = len(blob) - p
    p = len(blob)
    return m

M = parse_mesh(blob)
print(f"  props_end={M['props_end']} bounds@{M['bounds']} refskel@{M['refskel']} bones={M['bone_count']}")
print(f"  ib@{M['ib']} data@{M['ib_data']} n={M['ib_count']} rigid@{M['rigid']} n={M['rigid_count']}")
print(f"  bulk2@{M['bulk2']} off={M['bulk2_off']} gskin@{M['gskin']} nuv={M['nuv']}")
print(f"  gpu@{M['gpu']} esz={M['gpu_esz']} n={M['gpu_count']} tail@{M['tail']} trips={M['tail_count']}")
assert (M['props_end'], M['bone_count'], M['ib_count'], M['rigid_count'],
        M['ub_count'], M['num_verts'], M['f24'], M['bulk2_size'], M['nuv'],
        M['gpu_esz'], M['gpu_count'], M['tail_count']) == \
       (549, 6, 120000, 38427, 1, 38427, 6, 153708, 1, 32, 38427, 5)
assert M['bulk2_off'] == M['bulk2_data'] + mesh_soff
assert M['tail_ints'] + 28 == len(blob)

# ---------------------------------------------------------------- transform
print("stage 2: transform constants")
# derived from vertex-data scans (see tools/scan notes in chat):
#   K = (octane axle distance 85.6013) / (assembly axle distance 88.6)
#   CX aligns front axle uy=-45.1 -> x=51.2807 (Octane FL axle x)
#   TZ maps the wheels' bottoms (front -15.147 / rear -17.0) toward the
#   Octane ground plane z=-21 (compromise: both end up 0.93 off)
K = 85.6013 / 88.6
CX = 7.7073
TZ = -4.93
print(f"  K={K:.6f} CX={CX:.4f} TZ={TZ:.4f}")
print(f"  check front: {-K * -45.1 + CX:.4f} (want 51.2807)  rear: {-K * 43.5 + CX:.4f} (want -34.3206)")

def xf(x, y, z):
    # tz: uz + TZ  (TZ is negative -> subtracts |TZ|)
    return (-K * y + CX, -x, z + TZ)

def unpack_dir(d):
    b = struct.pack("<I", d)
    return tuple(v / 127.5 - 1.0 for v in b[:3]), b[3]

def pack_dir(x, y, z, w):
    def e(c): return max(0, min(255, int(round((c + 1) * 127.5))))
    return struct.pack("<4B", e(x), e(y), e(z), w)

def xf_n(nx, ny, nz):
    vx, vy, vz = -ny / K, -nx, nz
    l = math.sqrt(vx * vx + vy * vy + vz * vz)
    return vx / l, vy / l, vz / l

def xf_t(tx, ty, tz):
    vx, vy, vz = -K * ty, -tx, tz
    l = math.sqrt(vx * vx + vy * vy + vz * vz)
    return vx / l, vy / l, vz / l

# vertex-frame sanity: rear wheel bottom is the global min z
zs = (f32(blob, M['gpu'] + 32 * i + 24) for i in range(M['gpu_count']))
mn_z = min(zs)
print(f"  min vert uz = {mn_z:.3f} (want -17.0 = rear wheel)")
assert abs(mn_z + 17.0) < 0.01
print(f"  -> after tz: rear {mn_z + TZ:.2f}  front {-15.147 + TZ:.2f}  (target -21)")

# W byte distributions (GPU N0/N2, rigid N0/N1/N2)
w_gpu = set(); w_r0 = set(); w_r1 = set(); w_r2 = set()
for i in range(0, M['gpu_count'], 37):
    d0, d2 = struct.unpack_from("<2I", blob, M['gpu'] + 32 * i)
    w_gpu.add((d0 >> 24) & 0xFF); w_gpu.add((d2 >> 24) & 0xFF)
    r = blob[M['rigid'] + 61 * i:][:61]
    n0, n1, n2 = struct.unpack_from("<3I", r, 12)
    w_r0.add(n0 >> 24); w_r1.add(n1 >> 24); w_r2.add(n2 >> 24)
print(f"  W bytes: gpu={sorted(w_gpu)} rigid N0={sorted(w_r0)} N1={sorted(w_r1)} N2={sorted(w_r2)}")

# gskin region: AP (40B) vs Octane (36B)
print(f"  AP  gskin @ {M['gskin']}: {blob[M['gskin']:M['gskin']+40].hex(' ')}")
om = open("build/octane_mesh.bin", "rb").read()
og = 344625 - 36
print(f"  OCT gskin @ {og}: {om[og:og+36].hex(' ')}")
oj_names = obones
dup = [n for n in set(oj_names) if oj_names.count(n) > 1]
print(f"  octane bone names: {len(set(oj_names))} unique / 36, dups={dup}")

# W byte distributions
w_gpu = set(); w_r0 = set(); w_r1 = set(); w_r2 = set()
for i in (0, 1, 2, 1000, 20000, 38426):
    d0, d2 = struct.unpack_from("<2I", blob, M['gpu'] + 32 * i)
    w_gpu.add((d0 >> 24) & 0xFF); w_gpu.add((d2 >> 24) & 0xFF)
    r = blob[M['rigid'] + 61 * i:][:61]
    n0, n1, n2 = struct.unpack_from("<3I", r, 12)
    w_r0.add(n0 >> 24); w_r1.add(n1 >> 24); w_r2.add(n2 >> 24)
print(f"  W bytes: gpu={sorted(w_gpu)} rigid N0={sorted(w_r0)} N1={sorted(w_r1)} N2={sorted(w_r2)}")

# ---------------------------------------------------------------- stage 3
print("stage 3: name table")
EXTRA = ['MaterialInstanceConstant', 'enginedebugmaterials', 'TexturePaint_2Tex_Color',
         'EngineMaterials', 'DefaultDiffuse', 'Texture2D', 'TextureParameterValues',
         'ParameterName', 'ParameterValue', 'Parent', 'ReferencedTextureGuids',
         'ParentLightingGuid', 'MobileBaseTexture', 'Diffuse', 'SizeX', 'SizeY',
         'OriginalSizeX', 'OriginalSizeY', 'Format', 'EPixelFormat', 'PF_DXT1',
         'MipTailBaseIdx', 'AssemblyPETMat', 'AssemblyPETTex']
names_set = set(ap_names_list) | set(oj_names) | set(EXTRA)
new_names = sorted(names_set, key=lambda s: (s.lower(), s))
NIDX = {s: i for i, s in enumerate(new_names)}
assert NIDX['None'] == new_names.index('None')
print(f"  names: {len(new_names)} (was {len(ap_names_list)}); 'None' at {NIDX['None']}")

def F(s, num=0):
    return struct.pack("<2i", NIDX[s], num)

TRAIL = bytes.fromhex("0000000010000700")     # standard name-entry trail (lh-style)
def pack_names(names):
    out = bytearray()
    for s in names:
        b = s.encode("ascii") + b"\x00"
        out += struct.pack("<i", len(b)) + b + TRAIL
    return bytes(out)

# generic FName-remap walker: two-phase (collect spans, then rewrite)
OLD = ap_names                      # old name table (index -> string)
def oldnm(i, n): return OLD[i] + (f"_{n-1}" if n else "")
NPROP_ARRAYS = {'LODInfo', 'TriangleSortSettings', 'TextureParameterValues',
                'ScalarParameterValues', 'VectorParameterValues', 'Sockets'}
GUID_ARRAYS = {'ReferencedTextureGuids'}
FIXED_ARRAYS = {'ClothingAssets': 4, 'LODMaterialMap': 4, 'bEnableShadowCasting': 1,
                'Expressions': 4}
PTYPES = {'IntProperty', 'FloatProperty', 'BoolProperty', 'ObjectProperty',
          'NameProperty', 'StrProperty', 'ByteProperty', 'StructProperty',
          'ArrayProperty'}

def collect_fnames(seg, p, end, out, depth=0, tbl=None):
    """Walk a nested prop list [p,end); append FName spans (pos, string, num)."""
    T = OLD if tbl is None else tbl
    NONE_I = T.index('None')
    while True:
        if p + 8 > end: raise ValueError("no terminator before end")
        nidx, nnum = struct.unpack_from("<2i", seg, p)
        if nidx == NONE_I and nnum == 0:
            out.append((p, 'None', 0))
            return p + 8
        if not (0 <= nidx < len(T)):
            raise ValueError(f"bad name idx {nidx} at p={p} depth={depth} end={end} "
                             f"bytes={bytes(seg[p:p+24]).hex(' ')}")
        tidx, tnum, size, arridx = struct.unpack_from("<4i", seg, p + 8)
        if not (0 <= tidx < len(T)): raise ValueError(f"bad type idx {tidx}")
        tname = T[tidx]
        if tname not in PTYPES: raise ValueError(f"unknown type {tname}")
        out.append((p, T[nidx], nnum))
        out.append((p + 8, tname, tnum))
        q = p + 24
        if tname == 'ByteProperty':
            eidx, enum = struct.unpack_from("<2i", seg, q)
            out.append((q, T[eidx], enum))
            q += 8
            if size == 8:
                vidx, vnum = struct.unpack_from("<2i", seg, q)
                out.append((q, T[vidx], vnum))
                q += 8
            else:
                q += size
        elif tname == 'BoolProperty': q += 1
        elif tname in ('IntProperty', 'FloatProperty', 'ObjectProperty'): q += 4
        elif tname == 'StrProperty':
            ln = i32(seg, q); q += 4 + (ln if ln > 0 else -2 * ln)
        elif tname == 'NameProperty':
            vidx, vnum = struct.unpack_from("<2i", seg, q)
            out.append((q, T[vidx], vnum)); q += 8
        elif tname == 'StructProperty':
            sidx, snum = struct.unpack_from("<2i", seg, q)
            out.append((q, T[sidx], snum)); q += 8
            qe = q + size
            try:
                sub = []                       # isolated: discard on failure
                q2 = collect_fnames(seg, q, qe, sub, depth + 1, tbl)
                assert q2 == qe
                out.extend(sub)
                q = q2
            except (ValueError, AssertionError, struct.error, IndexError):
                q = qe                       # opaque payload (Guid, LinearColor, ...)
        elif tname == 'ArrayProperty':
            pname = T[nidx] + (f"_{nnum-1}" if nnum else "")
            c = i32(seg, q); q += 4
            if pname in NPROP_ARRAYS:
                for _ in range(c): q = collect_fnames(seg, q, end, out, depth + 1, tbl)
            elif pname in GUID_ARRAYS: q += c * 16
            else: q += c * FIXED_ARRAYS[pname]
        p = q
    # unreachable

def remap_props(seg, p, end):
    """Rewrite every FName in the prop list [p,end) to the new (sorted) table."""
    spans = []
    collect_fnames(seg, p, end, spans)
    for pos, s, num in spans:
        seg[pos:pos+8] = F(s, num)
    return len(spans)

# ---------------------------------------------------------------- stage 4
print("stage 4: remap retained export blobs (CarPaint, VectorParam, Materials)")
apN2 = OLD.index('None')
exp0 = bytearray(ap[15588:15588 + 4526])
exp1 = bytearray(ap[20114:20114 + 136])
exp2 = bytearray(ap[20250:20250 + 12])
n0 = remap_props(exp0, 4, 4526)
n1 = remap_props(exp1, 4, 136)
n2 = remap_props(exp2, 4, 12)
print(f"  remapped FNames: exp0={n0} exp1={n1} exp2={n2}")

# verify by re-walking with the NEW table (structure must be valid under it)
for vtag, vblob in (("exp0", exp0), ("exp1", exp1), ("exp2", exp2)):
    spans = []
    collect_fnames(vblob, 4, len(vblob), spans, tbl=new_names)
    print(f"  {vtag}: walk with new table OK ({len(spans)} FNames)")

# ---------------------------------------------------------------- stage 5
print("stage 5: rebuild mesh blob")
# -- remapped props
newprops = bytearray(blob[0:M['props_end']])
sp = remap_props(newprops, 4, M['props_end'])
print(f"  props remapped ({sp} FNames), {len(newprops)}B")

# -- transform all vertices once
def dir_xyz(u): return struct.pack("<I", u)[:3]
def gpu_new_records():
    out = bytearray()
    for i in range(M['gpu_count']):
        o = M['gpu'] + 32 * i
        d0, d2 = struct.unpack_from("<2I", blob, o)
        bone, wt = struct.unpack_from("<2I", blob, o + 8)
        x, y, z = struct.unpack_from("<3f", blob, o + 16)
        u, v = struct.unpack_from("<2h", blob, o + 28)
        tx, ty, tz = dir_xyz(d0)
        nx, ny, nz = dir_xyz(d2)
        w0 = (d0 >> 24) & 0xFF                    # tangent W: Octane keeps 0x80
        wn = (d2 >> 24) & 0xFF                    # normal W sign: flip
        wnf = 0 if wn >= 128 else 255
        px, py, pz = xf(x, y, z)
        ax, ay, az = xf_t(tx / 127.5 - 1, ty / 127.5 - 1, tz / 127.5 - 1)
        bx, by, bz = xf_n(nx / 127.5 - 1, ny / 127.5 - 1, nz / 127.5 - 1)
        rec = pack_dir(ax, ay, az, w0) + pack_dir(bx, by, bz, wnf)
        rec += struct.pack("<2I", bone, wt)
        rec += struct.pack("<3f", px, py, pz)
        rec += struct.pack("<6h", u, v, u, v, u, v)
        assert len(rec) == 40
        out += rec
    return out

def rigid_new_records():
    out = bytearray()
    for i in range(M['rigid_count']):
        r = blob[M['rigid'] + 61 * i:][:61]
        x, y, z = struct.unpack_from("<3f", r, 0)
        d0, d1, d2 = struct.unpack_from("<3I", r, 12)
        uv_all = r[24:56]                         # UV0 real, UV1-3 zeros
        color = r[56:60]
        boneidx = r[60]
        tx, ty, tz = dir_xyz(d0)
        nx, ny, nz = dir_xyz(d2)
        w0 = (d0 >> 24) & 0xFF
        wn = (d2 >> 24) & 0xFF
        wnf = 0 if wn >= 64 else 128              # rigid convention
        rec = struct.pack("<3f", *xf(x, y, z))
        rec += pack_dir(*xf_t(tx / 127.5 - 1, ty / 127.5 - 1, tz / 127.5 - 1), w0)
        rec += struct.pack("<I", d1)              # N1 verbatim garbage
        rec += pack_dir(*xf_n(nx / 127.5 - 1, ny / 127.5 - 1, nz / 127.5 - 1), wnf)
        rec += uv_all + color + bytes([boneidx])
        assert len(rec) == 61
        out += rec
    return out

def swapped_indices():
    out = bytearray()
    for t in range(M['ib_count'] // 3):
        i0, i1, i2 = struct.unpack_from("<3I", blob, M['ib_data'] + 12 * t)
        out += struct.pack("<3I", i0, i2, i1)
    return out

gpu_data = gpu_new_records()
rig_data = rigid_new_records()
idx_data = swapped_indices()
print(f"  gpu={len(gpu_data)}B rigid={len(rig_data)}B idx={len(idx_data)}B")

# -- bounds from transformed verts
mn = [1e9] * 3; mx = [-1e9] * 3
for i in range(M['gpu_count']):
    x, y, z = struct.unpack_from("<3f", blob, M['gpu'] + 32 * i + 16)
    px, py, pz = xf(x, y, z)
    for k, v in enumerate((px, py, pz)):
        mn[k] = min(mn[k], v); mx[k] = max(mx[k], v)
origin = [(mn[k] + mx[k]) / 2 for k in range(3)]
extent = [(mx[k] - mn[k]) / 2 for k in range(3)]
R = max(math.dist(origin, (px, py, pz)) for px, py, pz in
        ((xf(*struct.unpack_from("<3f", blob, M['gpu'] + 32 * i + 16)))
         for i in range(M['gpu_count'])))
print(f"  bounds: origin=({origin[0]:.4f},{origin[1]:.4f},{origin[2]:.4f}) "
      f"extent=({extent[0]:.4f},{extent[1]:.4f},{extent[2]:.4f}) R={R:.4f}")

mb = bytearray()
mb += newprops
mb += struct.pack("<7f", *origin, *extent, R)
mb += struct.pack("<ii", 1, 5)                    # Materials[1] -> exp[4] MIC (ref 5)
mb += struct.pack("<3f", 0, 0, 0)                 # MeshOrigin
mb += struct.pack("<3i", 0, 0, 0)                 # RotOrigin = 0
mb += struct.pack("<i", 36)                       # RefSkeleton count
for i in range(36):
    rec = bytearray(ob[52 * i: 52 * (i + 1)])
    ni, nn = struct.unpack_from("<2i", rec, 0)
    rec[0:8] = F(oj_names[i], nn)
    mb += rec
mb += struct.pack("<i", 5)                        # SkeletalDepth
mb += struct.pack("<i", 1)                        # LODModels count
mb += struct.pack("<i", 1)                        # Sections count
mb += blob[M['sec0']:M['sec0'] + 13]              # section verbatim
mb += struct.pack("<i", 1) + bytes([4])           # IndexBuffer f0, itemsize
mb += struct.pack("<2i", 4, M['ib_count']) + idx_data
mb += struct.pack("<i", 36) + struct.pack("<36h", *range(36))   # UsedBones
mb += struct.pack("<i", 1)                        # Chunks count
mb += struct.pack("<ii", 0, M['rigid_count'])     # FirstVertex, NumRigid
mb += rig_data
mb += struct.pack("<i", 0)                        # NumSoft
mb += struct.pack("<i", 1) + struct.pack("<h", 1) # Bones = [1] -> chassis_jnt
mb += struct.pack("<3i", M['rigid_count'], 0, 1)  # NumRigid, NumSoft, MaxInf
mb += struct.pack("<2i", 0, M['num_verts'])       # f80, NumVertices
mb += struct.pack("<i", 36) + bytes(range(36))    # f24 / RequiredBones
b2_hdr = len(mb)                                  # BulkData2: AP's proven pattern (flags=0, inline)
mb += struct.pack("<4i", 0, 38427, 153708, 0)     # off patched in stage 7
mb += bytes(blob[M['bulk2_data']:M['bulk2_data'] + 153708])
mb += struct.pack("<i", 3)                        # LOD.NumUVSets (read before GPUSkin struct!)
mb += struct.pack("<3i", 3, 0, 1)                 # GPU buffer: NumUVSets=3, bFullUVs=0(half), bPacked=1
mb += struct.pack("<6f", 1, 1, 1, 0, 0, 0)        # MeshExtension, MeshOrigin
mb += struct.pack("<2i", 40, M['gpu_count']) + gpu_data
mb += struct.pack("<i", 0)                        # ExtraVertexInfluences
mb += struct.pack("<i", 1) + bytes([2]) + struct.pack("<2i", 2, 0)  # Adjacency
mb += struct.pack("<i", 36)                       # tail trips count
for i in range(36):
    mb += F(oj_names[i]) + struct.pack("<i", i)
mb += blob[M['tail_ints']:M['tail_ints'] + 28]    # 28B tail ints verbatim
print(f"  new mesh blob: {len(mb)}B (was {len(blob)})")

# ---------------------------------------------------------------- stage 6
print("stage 6: build MIC + Texture2D blobs")
def tag(name, typ, size, arridx=0):
    return F(name) + F(typ) + struct.pack("<2i", size, arridx)

# --- MaterialInstanceConstant (416B, lh exp[3] structure, refs remapped) ---
mic = bytearray()
mic += mic_lh[0:4]                                   # NetIndex verbatim
mic += tag('TextureParameterValues', 'ArrayProperty', 120) + struct.pack("<i", 1)  # size incl count int!
mic += tag('ParameterName', 'NameProperty', 8) + F('Diffuse')
mic += tag('ParameterValue', 'ObjectProperty', 4) + struct.pack("<i", 6)   # exp[5] tex
mic += tag('ExpressionGUID', 'StructProperty', 16) + F('Guid') + mic_lh[124:140]
mic += F('None')
mic += tag('Parent', 'ObjectProperty', 4) + struct.pack("<i", -9)          # imp[8]
mic += tag('ReferencedTextureGuids', 'ArrayProperty', 84)   # 4 count + 80 payload
mic += struct.pack("<i", 5) + mic_lh[204:284]
mic += tag('ParentLightingGuid', 'StructProperty', 16) + F('Guid') + mic_lh[316:332]
mic += tag('LightingGuid', 'StructProperty', 16) + F('Guid') + mic_lh[364:380]
mic += tag('MobileBaseTexture', 'ObjectProperty', 4) + struct.pack("<i", -11)  # imp[10]
mic += F('None')
assert len(mic) == 416, len(mic)
print(f"  MIC blob: {len(mic)}B")

# --- Texture2D: lh exp[11] layout, all pixel data = grey DXT1 ---
GREY = bytes.fromhex("8631863100000000")             # RGB565 0x3186 ~ #323232
def grey(sz): return (GREY * ((sz // 8) + 1))[:sz]

tex = bytearray()
tex_offs = {}                                        # blob-relative positions of off fields
tex += tex_lh[0:4]                                   # NetIndex verbatim
tex += tag('SizeX', 'IntProperty', 4) + struct.pack("<i", 512)
tex += tag('SizeY', 'IntProperty', 4) + struct.pack("<i", 512)
tex += tag('OriginalSizeX', 'IntProperty', 4) + struct.pack("<i", 512)
tex += tag('OriginalSizeY', 'IntProperty', 4) + struct.pack("<i", 512)
tex += tag('Format', 'ByteProperty', 8) + F('EPixelFormat') + F('PF_DXT1')
tex += tag('MipTailBaseIdx', 'IntProperty', 4) + struct.pack("<i", 9)
tex += tag('SourceFilePath', 'StrProperty', 64) + tex_lh[208:272]      # string verbatim
tex += tag('SourceFileTimestamp', 'StrProperty', 24) + tex_lh[296:320]  # string verbatim
tex += tag('LightingGuid', 'StructProperty', 16) + F('Guid') + tex_lh[344:360]
tex += F('None')
assert len(tex) == 376, len(tex)
# SourceArt bulk: hdr @376 (off @388), data 22394B
tex += struct.pack("<4i", 0, 22394, 22394, 0)
tex_offs['sa'] = 376 + 12
tex += grey(22394)
assert len(tex) == 22786, len(tex)
# Mips: count + per-mip [16B hdr (off@+12)][data][SizeX][SizeY]
tex += struct.pack("<i", len(miplist))
mip_off_pos = []
for (q, sz, off, sx, sy) in miplist:
    tex += struct.pack("<4i", 0, sz, sz, 0)
    mip_off_pos.append(len(tex) - 4)
    tex += grey(sz)
    tex += struct.pack("<2i", sx, sy)
# tail: TFC GUID + PVRTC/FlashMaxRes/ATITC/ETC zero ints + Flash bulk
tex += bytes(16)                                     # TFC GUID = 0 (evita buscar .tfc)
tex += struct.pack("<4i", 0, 0, 0, 0)                # PVRTC=0, FlashMaxRes=0, ATITC=0, ETC=0
flash_pos = len(tex)
tex += struct.pack("<4i", 0, 0, 0, 0)                # CachedFlashMips [0,0,X,0]
assert len(tex) == 197854, len(tex)
print(f"  TEX blob: {len(tex)}B, mips {len(miplist)}, off fields: sa@{tex_offs['sa']} mips{mip_off_pos} flash@{flash_pos+8}")

# ---------------------------------------------------------------- stage 7
print("stage 7: assemble package")

# -- imports: AP's 6 remapped + 6 new
imps = bytearray()
for i in range(6):
    rec = bytearray(ap[1594 + 28 * i: 1594 + 28 * (i + 1)])
    cp, cpn, cn, cnn, outer, ni, nn = struct.unpack_from("<7i", rec, 0)
    rec[0:8] = F(OLD[cp], cpn)
    rec[8:16] = F(OLD[cn], cnn)
    rec[20:28] = F(OLD[ni], nn)
    imps += rec
def mk_imp(cp, cn, outer, name):
    return F(cp) + F(cn) + struct.pack("<i", outer) + F(name)
imps += mk_imp('Core', 'Class', -6, 'MaterialInstanceConstant')       # imp[6]
imps += mk_imp('Core', 'Package', 0, 'enginedebugmaterials')         # imp[7]
imps += mk_imp('Engine', 'Material', -8, 'TexturePaint_2Tex_Color')  # imp[8]
imps += mk_imp('Core', 'Package', 0, 'EngineMaterials')              # imp[9]
imps += mk_imp('Engine', 'Texture2D', -10, 'DefaultDiffuse')         # imp[10]
imps += mk_imp('Core', 'Class', -6, 'Texture2D')                     # imp[11]
assert len(imps) == 12 * 28, len(imps)

# -- layout
names_blob = pack_names(new_names)
o_names = 129
o_imps = o_names + len(names_blob)
o_exptab = o_imps + len(imps)
o_dep = o_exptab + 6 * 68
o_thumb = o_dep + 48
o_tt = o_thumb + 13445

# thumb table: AP's bytes, offsets shifted by delta
tt = bytearray(ap[i32(ap, 65): hs])              # 15507..15588
delta = o_thumb - i32(ap, 53)                    # new blob start - old (2062)
q = 4
tt_off_pos = []
for i in range(struct.unpack_from("<i", tt, 0)[0]):
    ln = struct.unpack_from("<i", tt, q)[0]; q += 4 + ln
    ln2 = struct.unpack_from("<i", tt, q)[0]; q += 4 + ln2
    tt_off_pos.append(q); q += 4
assert q == len(tt), (q, len(tt))
for pos in tt_off_pos:
    struct.pack_into("<i", tt, pos, struct.unpack_from("<i", tt, pos)[0] + delta)

o_exp0 = o_tt + len(tt)
o_exp1 = o_exp0 + len(exp0)
o_exp2 = o_exp1 + len(exp1)
o_exp3 = o_exp2 + len(exp2)
o_exp4 = o_exp3 + len(mb)
o_exp5 = o_exp4 + len(mic)
end = o_exp5 + len(tex)
print(f"  layout: names@{o_names} imps@{o_imps} exptab@{o_exptab} dep@{o_dep} "
      f"thumb@{o_thumb} tt@{o_tt} exp0@{o_exp0} mesh@{o_exp3} mic@{o_exp4} tex@{o_exp5} end={end}")

# -- patch texture bulk offset fields (absolute file offsets)
tex_abs = o_exp5
struct.pack_into("<i", mb, b2_hdr + 12, o_exp3 + b2_hdr + 16)   # BulkData2 inline off
struct.pack_into("<i", tex, tex_offs['sa'], tex_abs + 392)
for pos in mip_off_pos:
    struct.pack_into("<i", tex, pos, tex_abs + pos + 4)
struct.pack_into("<i", tex, flash_pos + 8, tex_abs + len(tex) - 4)

# -- export table
def mk_exp(cls, outer, name, num, flags2, size, off):
    return struct.pack("<3i", cls, 0, outer) + F(name, num) + \
           struct.pack("<5i", 0, 0, flags2, size, off) + \
           struct.pack("<2i", 0, 0) + bytes(20)
exptab = mk_exp(-2, 3, 'CarPaint', 0, 0xf0005, len(exp0), o_exp0)
exptab += mk_exp(-3, 1, 'MaterialExpressionVectorParameter', 1, 0x70001, len(exp1), o_exp1)
exptab += mk_exp(-1, 0, 'Materials', 0, 0x70004, len(exp2), o_exp2)
exptab += mk_exp(-4, 0, 'AssemblyPET', 0, 0xf0004, len(mb), o_exp3)
exptab += mk_exp(-7, 0, 'AssemblyPETMat', 0, 0xf0005, len(mic), o_exp4)
exptab += mk_exp(-12, 0, 'AssemblyPETTex', 0, 0xf0004, len(tex), o_exp5)
assert len(exptab) == 6 * 68

# -- depends
deps = struct.pack("<2i", 1, 2) + struct.pack("<2i", 1, 1) + struct.pack("<i", 0)
deps += struct.pack("<2i", 1, 5) + struct.pack("<4i", 3, -9, -11, 6) + struct.pack("<i", 0)
assert len(deps) == 48

# -- header
hdr = bytearray(ap[:129])
struct.pack_into("<i", hdr, 8, o_exp0)          # HeadersSize = first export offset
struct.pack_into("<i", hdr, 25, len(new_names))
struct.pack_into("<i", hdr, 29, o_names)
struct.pack_into("<i", hdr, 33, 6)
struct.pack_into("<i", hdr, 37, o_exptab)
struct.pack_into("<i", hdr, 41, 12)
struct.pack_into("<i", hdr, 45, o_imps)
struct.pack_into("<i", hdr, 49, o_dep)
struct.pack_into("<i", hdr, 53, o_thumb)
struct.pack_into("<i", hdr, 65, o_tt)
struct.pack_into("<i", hdr, 89, 6)
struct.pack_into("<i", hdr, 93, len(new_names))
struct.pack_into("<i", hdr, 97, 6)
# @101 (12791) kept verbatim

out = bytearray(hdr)
out += names_blob
out += imps
out += exptab
out += deps
out += bytes(ap[i32(ap, 53): i32(ap, 65)])      # thumb blob verbatim
out += tt
out += exp0 + exp1 + exp2 + mb + mic + tex
assert len(out) == end, (len(out), end)
open(AP, "wb").write(out)
print(f"  wrote {AP}: {len(out)}B (was {len(ap)})")

# ---------------------------------------------------------------- stage 8
print("stage 8: verify")
new = bytes(out)
for f, want in ((8, o_exp0), (25, 114), (29, 129), (33, 6), (37, o_exptab),
                (41, 12), (45, o_imps), (49, o_dep), (53, o_thumb), (65, o_tt),
                (89, 6), (93, 114), (97, 6), (101, 12791)):
    got = i32(new, f)
    assert got == want, (f, got, want)
print("  header ints OK")

from mesh_walk import parse_mesh as mw_parse
M2 = mw_parse(new[o_exp3:o_exp3 + len(mb)], new_names, o_exp3, "NEW-mesh")
assert len(M2['bones']) == 36 and M2['tail_count'] == 36 and M2['trips'][0][2] == 0

# MIC + tex re-walk under the new table
spans = []
collect_fnames(new[o_exp4:o_exp4 + 416], 4, 416, spans, tbl=new_names)
print(f"  MIC: {len(spans)} FNames in new table")
spans = []
collect_fnames(new[o_exp5:o_exp5 + len(tex)], 4, len(tex), spans, tbl=new_names)
print(f"  TEX: {len(spans)} FNames in new table")
# exports/imports table sane: names resolve
for i in range(6):
    cls, sup, outer, ni, nn, arch, fl, fl2, sz, soff = struct.unpack_from("<10i", new, o_exptab + 68 * i)
    nm = new_names[ni] + (f"_{nn-1}" if nn else "")
    print(f"  exp[{i}] {nm:24s} class={cls:3d} outer={outer:3d} size={sz:9d} off={soff}")
print("ALL STAGES OK")
