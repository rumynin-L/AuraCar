#!/usr/bin/env python3
"""Deep inspection of AssemblyPET.upk: header, name table, imports, exports,
mesh props, RefSkeleton, LOD0 record layouts, MIC, and the post-LODModels tail."""
import os, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "build", "AssemblyPET.upk")
data = open(PATH, "rb").read()
N = len(data)


def i32(off): return struct.unpack_from("<i", data, off)[0]
def f32(off): return struct.unpack_from("<f", data, off)[0]
def i64(off): return struct.unpack_from("<q", data, off)[0]
def u16(off): return struct.unpack_from("<H", data, off)[0]


# ---------------- summary header ----------------
print("=== HEADER ===")
tag, version = struct.unpack_from("<Ii", data, 0)
fver, lver = version & 0xFFFF, version >> 16
print(f"tag={tag:#x} ver={fver}/{lver}")
p = 8
headersize = i32(p); p += 4
print(f"HeadersSize={headersize}")
pkg_group_len = i32(p)
s = data[p + 4:p + 4 + pkg_group_len].decode("ascii", "replace").rstrip("\x00")
print(f"PackageGroup={s!r} (len={pkg_group_len})")
p += 4 + pkg_group_len
pkg_flags = struct.unpack_from("<I", data, p)[0]; p += 4
print(f"PackageFlags={pkg_flags:#x}")
name_cnt_off = p
name_cnt, name_off = struct.unpack_from("<ii", data, p); p += 8
export_cnt_off = p
export_cnt, export_off = struct.unpack_from("<ii", data, p); p += 8
import_cnt_off = p
import_cnt, import_off = struct.unpack_from("<ii", data, p); p += 8
depends_off_off = p
depends_off = i32(p); p += 4
f38, f3C, f40 = struct.unpack_from("<3i", data, p); p += 12
unk38 = i32(p); p += 4
guid = data[p:p + 16]; p += 16
print(f"guid={guid.hex()} (region 85..{p})")
print(f"raw header bytes 85..133: {data[85:133].hex(' ')}")
gencount = i32(p); p += 4
gens = []
for i in range(gencount):
    gens.append(struct.unpack_from("<2i", data, p)); p += 8
print(f"generations={gencount} first={gens[0] if gens else None} -> gen end {p}")
engver = i32(p); p += 4
cookver = i32(p); p += 4
compflags = struct.unpack_from("<I", data, p)[0]; p += 4
cc_cnt = i32(p); p += 4 + cc_cnt * 16
u3unk60 = i32(p); p += 4
print(f"after u3unk60 p={p}, bytes to NameOffset: {data[p:name_off].hex(' ')}")
print(f"NameCount={name_cnt}@{name_cnt_off} NameOffset={name_off}")
print(f"ExportCount={export_cnt}@{export_cnt_off} ExportOffset={export_off}")
print(f"ImportCount={import_cnt}@{import_cnt_off} ImportOffset={import_off}")
print(f"DependsOffset={depends_off} f38={f38} f3C={f3C} f40={f40} unk38={unk38}")
print(f"EngineVersion={engver} CookerVersion={cookver} CompressionFlags={compflags:#x} CC={cc_cnt} U3unk60={u3unk60}")
print(f"header end = {p} (vs NameOffset {name_off})")

# ---------------- name table ----------------
print("\n=== NAME TABLE ===")
names = []
name_flags = []
p = name_off
for i in range(name_cnt):
    ln = i32(p)
    s = data[p + 4:p + 4 + ln].decode("ascii", "replace").rstrip("\x00")
    flags = struct.unpack_from("<Q", data, p + 4 + ln)[0]
    names.append(s)
    name_flags.append(flags)
    p += 4 + ln + 8
names_end = p
print(f"names_end={names_end}, entries: {name_cnt}")
print("flags of first name:", hex(name_flags[0]))
for i, nm in enumerate(names):
    print(f"  [{i}] {nm!r}")

# ---------------- import table ----------------
print("\n=== IMPORTS ===")
imp_entries = []
p = import_off
for i in range(import_cnt):
    cpl, cpn, cl, cln = struct.unpack_from("<4i", data, p)
    cls = names[cpl] + "." + names[cl] if cln == 0 else f"{names[cpl]}({cpn}).{names[cl]}"
    outer = i32(p + 16)
    on, onn = struct.unpack_from("<2i", data, p + 20)
    oname = names[on] + (f"_{onn-1}" if onn else "")
    imp_entries.append((cls, outer, oname))
    print(f"  imp[{i}]: class={cls} outer={outer} name={oname!r} @ {p}")
    p += 28
imports_end = p

# ---------------- export table ----------------
print("\n=== EXPORTS ===")
exp_entries = []
p = export_off
for i in range(export_cnt):
    start = p
    class_idx, super_idx, pkg_idx = struct.unpack_from("<3i", data, p); p += 12
    on, onn = struct.unpack_from("<2i", data, p); p += 8
    arch = i32(p); p += 4
    oflags = struct.unpack_from("<I", data, p)[0]; p += 4
    oflags2 = struct.unpack_from("<Q", data, p)[0]; p += 8
    ssize = i32(p); p += 4
    soff = i32(p); p += 4
    eflags = i32(p); p += 4
    noc = i32(p); p += 4 + noc * 4
    guid = data[p:p + 16]; p += 16
    u3unk = i32(p); p += 4
    oname = names[on] + (f"_{onn-1}" if onn else "")
    cname = ("import" if class_idx < 0 else "export") + f"[{abs(class_idx)}]"
    print(f"  exp[{i}]: class={cname} outer={pkg_idx} name={oname!r} size={ssize} off={soff} "
          f"flags={oflags:#x}/{oflags2:#x} eflags={eflags} entry_size={p - start}")
    exp_entries.append((class_idx, pkg_idx, oname, ssize, soff))
print(f"exports_end={p} (DependsOffset={depends_off})")

# ---------------- object: SkeletalMesh ----------------
sk_i = next(i for i, e in enumerate(exp_entries) if e[2] == "AssemblyPET")
class_idx, pkg_idx, oname, ssize, soff = exp_entries[sk_i]
sk_start = soff
sk_end = soff + ssize
print(f"\n=== SKELETALMESH '{oname}' @ {sk_start}..{sk_end} (size {ssize}) ===")
p = sk_start
# tagged props
while True:
    ni = i32(p)
    if ni == 0:
        p += 8  # None terminator: name idx 0 + num 0? (FName)
        break
    pn = names[ni]
    ti = i32(p + 4)
    ptype = names[ti]
    size = i32(p + 8)
    arr_idx = i32(p + 12)
    print(f"  prop {pn!r}: type={ptype} size={size} @ {p}")
    p += 16 + size
props_end = p
print(f"props end = {props_end} (len {props_end - sk_start})")

p = props_end
b_origin = struct.unpack_from("<3f", data, p)
p += 12
b_extent = struct.unpack_from("<3f", data, p)
p += 12
b_radius = f32(p); p += 4
print(f"Bounds @ {props_end}: Origin={b_origin} Extent={b_extent} R={b_radius}")
mat_cnt = i32(p); mats = struct.unpack_from(f"<{mat_cnt}i", data, p + 4)
print(f"Materials({mat_cnt}) = {mats} @ {p}")
p += 4 + 4 * mat_cnt
mo = struct.unpack_from("<3f", data, p); p += 12
ro = struct.unpack_from("<3i", data, p); p += 12
print(f"MeshOrigin={mo} RotOrigin={ro} @ {p - 24}")
ref_cnt = i32(p); p += 4
ref_start = p
bones = []
for b in range(ref_cnt):
    ni, nn, fl = struct.unpack_from("<iiI", data, p)
    q = struct.unpack_from("<4f", data, p + 12)
    pos = struct.unpack_from("<3f", data, p + 28)
    nc, par, col = struct.unpack_from("<3i", data, p + 40)
    bones.append((names[ni], fl, q, pos, nc, par, col))
    p += 52
print(f"RefSkeleton({ref_cnt}) @ {ref_start - 4}, entries {ref_start}..{p}")
for i, (nm, fl, q, pos, nc, par, col) in enumerate(bones):
    print(f"  bone[{i}] {nm!r} p={par} nc={nc} fl={fl} q=({q[0]:.4f},{q[1]:.4f},{q[2]:.4f},{q[3]:.4f}) pos=({pos[0]:.3f},{pos[1]:.3f},{pos[2]:.3f})")
depth = i32(p); p += 4
lod_cnt = i32(p); p += 4
print(f"SkeletalDepth={depth} LODModels={lod_cnt}")

lod_start = p
sec_cnt = i32(p); p += 4
for s_i in range(sec_cnt):
    mat, chunk, first, ntris, unk2 = struct.unpack_from("<hhiiB", data, p); p += 13
    print(f"  sec[{s_i}]: mat={mat} chunk={chunk} first={first} ntris={ntris} unk2={unk2}")
ib0 = p
ib_f0, ib_isz = struct.unpack_from("<iB", data, p); p += 5
ib_elem, ib_cnt = struct.unpack_from("<2i", data, p); p += 8
print(f"  IndexBuffer: f0={ib_f0} item_sz={ib_isz} elem={ib_elem} cnt={ib_cnt} data@{p}")
ib_data = p
p += ib_elem * ib_cnt
ub_cnt = i32(p); ub = struct.unpack_from(f"<{ub_cnt}h", data, p + 4); p += 4 + 2 * ub_cnt
print(f"  UsedBones({ub_cnt})={ub} @ {ib0}")
ch_cnt = i32(p); p += 4
print(f"  Chunks({ch_cnt})")
for c_i in range(ch_cnt):
    first_v, rv_cnt = struct.unpack_from("<2i", data, p); p += 8
    rv_start = p
    p += rv_cnt * 61
    rv_end = p
    sv_cnt = i32(p); p += 4
    assert sv_cnt == 0, f"softverts nonzero: {sv_cnt}"
    bm_cnt = i32(p); bm = struct.unpack_from(f"<{bm_cnt}h", data, p + 4); p += 4 + 2 * bm_cnt
    nrv, nsv, maxinf = struct.unpack_from("<3i", data, p); p += 12
    print(f"    chunk[{c_i}]: first_v={first_v} rv_cnt={rv_cnt} rv@{rv_start}..{rv_end} BoneMap({bm_cnt})={bm} nrv={nrv} nsv={nsv} maxinf={maxinf}")
    # decode first rigid vertex
    v = data[rv_start:rv_start + 61]
    pos = struct.unpack_from("<3f", v, 0)
    nor = struct.unpack_from("<4B", v, 12)
    nor1 = struct.unpack_from("<4B", v, 16)
    nor2 = struct.unpack_from("<4B", v, 20)
    uvs = [struct.unpack_from("<2f", v, 24 + 8 * u) for u in range(4)]
    color = struct.unpack_from("<I", v, 56)[0]
    bone = v[60]
    print(f"    rv[0]: pos={pos} n0={nor} n1={nor1} n2={nor2} uv={uvs} color={color:#x} bone={bone}")
f80, nv = struct.unpack_from("<2i", data, p); p += 8
req_cnt = i32(p); req = struct.unpack_from(f"<{req_cnt}B", data, p + 4); p += 4 + req_cnt
print(f"  f80={f80} NumVertices={nv} RequiredBones({req_cnt})={list(req)}")
bd_flags, bd_cnt, bd_sz, bd_off = struct.unpack_from("<4i", data, p); p += 16
print(f"  BulkData2: flags={bd_flags:#x} cnt={bd_cnt} sz={bd_sz} off={bd_off} @ {p - 16}")
p += bd_sz
nuv = i32(p); p += 4
g_uv, g_full, g_pack = struct.unpack_from("<3i", data, p); p += 12
g_ext = struct.unpack_from("<3f", data, p); p += 12
g_org = struct.unpack_from("<3f", data, p); p += 12
v_elem, v_cnt = struct.unpack_from("<2i", data, p); p += 8
gpu_start = p
print(f"  NumUVSets={nuv} gpu: uv={g_uv} full={g_full} pack={g_pack} ext={g_ext} org={g_org} elem={v_elem} cnt={v_cnt} @ {gpu_start}")
p += v_elem * v_cnt
gpu_end = p
v0 = data[gpu_start:gpu_start + v_elem]
print(f"  gv[0]: n0={struct.unpack_from('<4B', v0, 0)} n2={struct.unpack_from('<4B', v0, 4)} "
      f"bi={tuple(v0[8:12])} bw={tuple(v0[12:16])} pos={struct.unpack_from('<3f', v0, 16)} "
      f"uvh={struct.unpack_from('<2H', v0, 28)}")
evi_cnt = i32(p); p += 4
adj_f0, adj_isz = struct.unpack_from("<iB", data, p); p += 5
adj_elem, adj_cnt = struct.unpack_from("<2i", data, p); p += 8
p += adj_elem * adj_cnt
lod_end = p
print(f"  EVI={evi_cnt} AdjIB: f0={adj_f0} isz={adj_isz} elem={adj_elem} cnt={adj_cnt} -> LOD end {lod_end}")

# ---------------- tail ----------------
tail_n = (sk_end - lod_end) // 4
tail = struct.unpack_from(f"<{tail_n}i", data, lod_end)
print(f"\n=== TAIL after LODModels ({sk_end - lod_end} bytes, {tail_n} ints) ===")
print(tail)
if len(tail) > 1:
    cnt = tail[0]
    ent = tail[1:1 + 3 * cnt]
    print(f"  TMap-ish: count={cnt} entries={[(ent[i], ent[i+1], ent[i+2]) for i in range(0, len(ent), 3)]}")
    print(f"  names of entries: {[names[e[0]] for e in [(ent[i], ent[i+1], ent[i+2]) for i in range(0, len(ent), 3)]]}")
    rest = tail[1 + 3 * cnt:]
    print(f"  remainder ints={rest}  as floats={struct.unpack_from(f'<{len(rest)}f', data, lod_end + 4 * (1 + 3 * cnt))}")
print(f"sk_end={sk_end}, next export starts at {min(e[4] for e in exp_entries if e[4] > sk_start)}")

# ---------------- other exports (MIC) ----------------
for idx, (class_idx, pkg_idx, oname, ssize, soff) in enumerate(exp_entries):
    if idx == sk_i or oname == "AssemblyPET":
        continue
    print(f"\n=== EXPORT [{idx}] '{oname}' class={class_idx} @ {soff} size={ssize} ===")
    blob = data[soff:soff + ssize]
    pp = 0
    while pp < len(blob) - 16:
        ni = i32(soff + pp)
        if ni == 0:
            break
        try:
            pn = names[ni]
            ti = i32(soff + pp + 4)
            ptype = names[ti]
            size = i32(soff + pp + 8)
        except Exception:
            break
        if size < 0 or size > ssize:
            break
        extra = ""
        if ptype == "ObjectProperty" and size == 8:
            oi, onn = struct.unpack_from("<2i", blob, pp + 16)
            extra = f" -> ref idx={oi} num={onn}"
        elif ptype == "LinearColorProperty" and size == 16:
            extra = f" -> {struct.unpack_from('<4f', blob, pp + 16)}"
        elif ptype == "FloatProperty" and size == 4:
            extra = f" -> {f32(soff + pp + 16)}"
        print(f"  prop {pn!r}: type={ptype} size={size}{extra}")
        pp += 16 + size
    print(f"  props end {soff + pp} (len {pp}), total {ssize}")
