#!/usr/bin/env python3
"""Walk a UE3 SkeletalMesh export blob (ArVer 868: UDK 2015 cooked or Rocket League cooked).

Serializer order (umodel UnMesh3.cpp, verified):
  UObject::Serialize prop list (tag = name FName(8) + type FName(8) + size(4) + arridx(4)),
  None terminator, then inline:
  Bounds(28) Materials(count+4n) MeshOrigin(12) RotOrigin(12)
  RefSkeleton(count + 52n) SkeletalDepth(4)
  LODModels(count + per LOD:
     Sections(13B each) IndexBuffer(f0 int + itemsize byte + bulk)
     UsedBones(2n) Chunks(FirstVertex + RigidVerts 61B + SoftVerts 68B + Bones 2B
                          + NumRigidVerts + NumSoftVerts + MaxInfluences)
     f80 NumVertices f24(1B) BulkData2(16B hdr + inline data) NumUVSets
     GPUSkin(3 ints + MeshExtension + MeshOrigin + bulk verts)
     [VertexColor if bHasVertexColors] EVI AdjacencyIndexBuffer)
  tail: count + count*12B (nameIdx,0,i) + 12 ints (48B)
"""
import struct

def i32(b, o): return struct.unpack_from("<i", b, o)[0]

def nm(N, idx, num):
    s = N[idx] if 0 <= idx < len(N) else f"?{idx}"
    return s + (f"_{num-1}" if num else "")

ARRAY_ELEM = {'ClothingAssets': 4, 'Sockets': 4, 'LODMaterialMap': 4,
              'bEnableShadowCasting': 1, 'VertexColor': 4}
GUID_ARRAYS = {'ReferencedTextureGuids'}
STRUCT_SIZE = {'Guid': 16, 'Box': 28, 'Bounds': 28, 'Vector': 12, 'FVector': 12,
               'Rotator': 12, 'FRotator': 12, 'LinearColor': 16, 'Color': 4,
               'Vector2D': 8}

def walk_props(blob, p, N, label="", depth=0, out=None):
    """Walk a property list until the None terminator. Returns end offset."""
    ind = "  " * depth
    if out is None: out = []
    while True:
        nidx, nnum = struct.unpack_from("<2i", blob, p)
        pname = nm(N, nidx, nnum)
        if pname == 'None':
            out.append((p, 'None', 8, None))
            print(f"{ind}[{p:6d}] None (props end)")
            return p + 8
        tidx, tnum, size, arridx = struct.unpack_from("<4i", blob, p + 8)
        tname = nm(N, tidx, tnum)
        q = p + 24
        if tname == 'IntProperty':
            print(f"{ind}[{p:6d}] {pname} = {i32(blob, q)}"); q += 4
        elif tname == 'FloatProperty':
            print(f"{ind}[{p:6d}] {pname} = {struct.unpack_from('<f', blob, q)[0]:g}"); q += 4
        elif tname == 'BoolProperty':
            print(f"{ind}[{p:6d}] {pname} = {blob[q]}"); q += 1
        elif tname == 'ObjectProperty':
            v = i32(blob, q)
            r = "NULL" if v == 0 else (f"imp[{-v-1}]" if v < 0 else f"exp[{v-1}]")
            print(f"{ind}[{p:6d}] {pname} = {r}"); q += 4
        elif tname == 'NameProperty':
            print(f"{ind}[{p:6d}] {pname} = {nm(N, i32(blob,q), i32(blob,q+4))!r}"); q += 8
        elif tname == 'StrProperty':
            ln = i32(blob, q); q += 4 + (ln if ln > 0 else -2*ln)
            print(f"{ind}[{p:6d}] {pname} Str len={ln}")
        elif tname == 'ByteProperty':
            eidx, enum = struct.unpack_from("<2i", blob, q); q += 8
            en = nm(N, eidx, enum)
            if size == 8:
                vidx, vnum = struct.unpack_from("<2i", blob, q); q += 8
                print(f"{ind}[{p:6d}] {pname} Enum<{en}> = {nm(N, vidx, vnum)!r}")
            else:
                print(f"{ind}[{p:6d}] {pname} Byte<{en}> = {blob[q]}"); q += size
        elif tname == 'StructProperty':
            sidx, snum = struct.unpack_from("<2i", blob, q); q += 8
            sname = nm(N, sidx, snum)
            if sname not in STRUCT_SIZE:
                print(f"{ind}[{p:6d}] {pname} Struct {sname!r} size={size} UNKNOWN STRUCT")
                print(f"{ind}   {blob[q:q+80].hex(' ')}")
                raise SystemExit(f"unknown struct {sname} for {pname}")
            print(f"{ind}[{p:6d}] {pname} Struct {sname} size={size}"); q += size
        elif tname == 'ArrayProperty':
            cnt = i32(blob, q); q += 4
            if pname in ('LODInfo', 'TriangleSortSettings', 'TextureParameterValues',
                         'ScalarParameterValues', 'VectorParameterValues'):
                print(f"{ind}[{p:6d}] {pname} Array count={cnt} (struct elements)")
                for i in range(cnt):
                    e0 = q
                    q = walk_props(blob, q, N, f"{pname}[{i}]", depth + 1, out)
                    print(f"{ind}  {pname}[{i}] element [{e0},{q}) = {q-e0}B")
            elif pname in GUID_ARRAYS:
                print(f"{ind}[{p:6d}] {pname} Guid Array count={cnt} ({cnt*16}B)")
                q += cnt * 16
            else:
                esz = ARRAY_ELEM.get(pname)
                if esz is None:
                    print(f"{ind}[{p:6d}] {pname} Array size={size} count={cnt} UNKNOWN ELEM")
                    print(f"{ind}   {blob[q:q+80].hex(' ')}")
                    raise SystemExit(f"unknown array {pname}")
                vals = [i32(blob, q + i*esz) for i in range(cnt)] if esz == 4 else list(blob[q:q+cnt])
                print(f"{ind}[{p:6d}] {pname} Array size={size} count={cnt} elem={esz}"
                      + (f" vals={vals}" if cnt <= 12 else f" vals[:8]={vals[:8]}"))
                q += cnt * esz
        else:
            print(f"{ind}[{p:6d}] {pname} type {tname} size={size} UNKNOWN TYPE")
            print(f"{ind}   {blob[p:p+80].hex(' ')}")
            raise SystemExit(f"unknown prop type {tname}")
        got = q - (p + 24)
        expect = size + (8 if tname in ('ByteProperty', 'StructProperty') else 0)
        if tname not in ('BoolProperty',) and got != expect:
            print(f"{ind}  !! {pname}: consumed {got} != expected {expect}")
        out.append((p, pname, q - p, size))
        p = q

def parse_lod(blob, p, N, abs_start, li=0):
    ind = "  "
    def bulk(p, what):
        esz = i32(blob, p); cnt = i32(blob, p + 4)
        print(f"{ind}LOD[{li}] {what}: ElementSize={esz} count={cnt} [{p+8},{p+8+cnt*esz})")
        return p + 8 + cnt * esz, cnt, esz
    cnt = i32(blob, p); p += 4
    secs = []
    for i in range(cnt):
        mi, ci, first, ntris = struct.unpack_from("<2h2i", blob, p)
        secs.append((mi, ci, first, ntris, blob[p+12])); p += 13
    print(f"{ind}LOD[{li}] Sections[{cnt}]: {secs}")
    # IndexBuffer: f0 int, itemsize byte, then bulk (ElementSize + Num + data)
    f0 = i32(blob, p); iszb = blob[p+4]; p += 5
    p, icnt, isz = bulk(p, f"IndexBuffer f0={f0} itemsize={iszb}")
    cnt = i32(blob, p); p += 4
    ub = list(struct.unpack_from(f"<{cnt}h", blob, p)); p += 2*cnt
    print(f"{ind}LOD[{li}] UsedBones[{cnt}]: {ub if cnt <= 40 else ub[:40]}")
    cnt = i32(blob, p); p += 4
    for i in range(cnt):
        firstv = i32(blob, p); p += 4
        rc = i32(blob, p); p += 4; rstart = p; p += rc*61
        sc = i32(blob, p); p += 4; sstart = p; p += sc*68
        bc = i32(blob, p); p += 4
        bones = list(struct.unpack_from(f"<{bc}h", blob, p)); p += 2*bc
        nrv, nsv, mxi = struct.unpack_from("<3i", blob, p); p += 12
        print(f"{ind}LOD[{li}] Chunk[{i}]: FirstVertex={firstv} Rigid[{rc}]@{rstart} Soft[{sc}]@{sstart} "
              f"Bones={bones} NumRigid={nrv} NumSoft={nsv} MaxInf={mxi}")
    f80, nvv = struct.unpack_from("<2i", blob, p); p += 8
    print(f"{ind}LOD[{li}] f80={f80} NumVertices={nvv}")
    cnt = i32(blob, p); p += 4
    f24 = list(blob[p:p+cnt]); p += cnt
    print(f"{ind}LOD[{li}] f24/RequiredBones[{cnt}]: {f24}")
    bd = p
    flags, elems, size, off = struct.unpack_from("<4i", blob, p); p += 16
    print(f"{ind}LOD[{li}] BulkData2 @{bd}: flags={flags:#x} elems={elems} size={size} off={off}")
    if size:
        inline_at = abs_start + p
        if off == inline_at:
            print(f"{ind}LOD[{li}] BulkData2 data inline [{p},{p+size}) (off matches)")
        else:
            print(f"{ind}LOD[{li}] !! BulkData2 off={off} != inline pos {inline_at}")
        p += size
    nuv = i32(blob, p); p += 4
    fuv, ppos = struct.unpack_from("<2i", blob, p); p += 8
    # some packages (UDK2015-cooked) carry an extra int after bUsePackedPosition,
    # before MeshExtension; detect by bulk-header sanity at p+24 (ext+org follow)
    def bulk_ok(q):
        esz, c = i32(blob, q), i32(blob, q + 4)
        return 8 <= esz <= 96 and 0 < c < 10_000_000 and q + 8 + c * esz <= len(blob)
    if not bulk_ok(p + 24):
        extra = i32(blob, p)          # the int between ppos and MeshExtension
        p += 4
        print(f"{ind}LOD[{li}] GPUSkin: EXTRA int {extra} after flags (fuv={fuv} ppos={ppos})")
    ext = struct.unpack_from("<3f", blob, p); p += 12
    org = struct.unpack_from("<3f", blob, p); p += 12
    print(f"{ind}LOD[{li}] GPUSkin: NumUVSets={nuv} fullUV={fuv} packPos={ppos} "
          f"ext=({ext[0]:.2f},{ext[1]:.2f},{ext[2]:.2f}) org=({org[0]:.2f},{org[1]:.2f},{org[2]:.2f})")
    p, vc, esz = bulk(p, "GPUSkinVerts")
    evi = i32(blob, p); p += 4
    if evi:
        raise SystemExit(f"EVI count={evi}: implement FSkeletalMeshVertexInfluences parse")
    print(f"{ind}LOD[{li}] ExtraVertexInfluences[{evi}]")
    f0 = i32(blob, p); iszb = blob[p+4]; p += 5
    p, acnt, aesz = bulk(p, f"AdjacencyIndexBuffer f0={f0} itemsize={iszb}")
    return p

def parse_mesh(blob, N, abs_start, label):
    print(f"===== {label}: blob len {len(blob)} (abs {abs_start}) =====")
    p = 0
    net = i32(blob, p); p += 4
    print(f"NetIndex = {net}")
    props = []
    p = walk_props(blob, p, N, "", 0, props)
    print(f"props end @{p}")
    org = struct.unpack_from("<3f", blob, p)
    ext = struct.unpack_from("<3f", blob, p+12)
    rad = struct.unpack_from("<f", blob, p+24)[0]
    print(f"Bounds @{p}: origin=({org[0]:.4f},{org[1]:.4f},{org[2]:.4f}) "
          f"extent=({ext[0]:.4f},{ext[1]:.4f},{ext[2]:.4f}) R={rad:.4f}")
    p += 28
    mc = i32(blob, p); p += 4
    mats = [i32(blob, p + i*4) for i in range(mc)]; p += 4*mc
    print(f"Materials[{mc}]: {mats}")
    mo = struct.unpack_from("<3f", blob, p); p += 12
    ro = struct.unpack_from("<3i", blob, p); p += 12
    print(f"MeshOrigin @{p-24}: ({mo[0]:.4f},{mo[1]:.4f},{mo[2]:.4f})  RotOrigin: {ro}")
    bc = i32(blob, p); p += 4
    print(f"RefSkeleton @{p-4}: count={bc} records@{p} .. {p+bc*52}")
    bones = []
    for i in range(bc):
        b = blob[p + i*52: p + (i+1)*52]
        bni, bnn = struct.unpack_from("<2i", b, 0)
        flags = struct.unpack_from("<i", b, 8)[0]
        quat = struct.unpack_from("<4f", b, 12)
        pos = struct.unpack_from("<3f", b, 28)
        nch, par = struct.unpack_from("<2i", b, 40)
        unk = struct.unpack_from("<I", b, 48)[0]
        bones.append(dict(name=nm(N, bni, bnn), nidx=bni, flags=flags,
                          quat=quat, pos=pos, nch=nch, parent=par, unk=unk))
    p += bc * 52
    for i, b in enumerate(bones):
        q = b['quat']
        print(f"  bone[{i:2d}] {b['name']:22s} nidx={b['nidx']:3d} fl={b['flags']} par={b['parent']:2d} "
              f"nch={b['nch']:2d} unk={b['unk']:08x} pos=({b['pos'][0]:7.2f},{b['pos'][1]:7.2f},{b['pos'][2]:7.2f}) "
              f"q=({q[0]:.3f},{q[1]:.3f},{q[2]:.3f},{q[3]:.3f})")
    depth = i32(blob, p); p += 4
    print(f"SkeletalDepth = {depth} @{p-4}")
    lc = i32(blob, p); p += 4
    print(f"LODModels[{lc}] @{p-4}")
    for li in range(lc):
        p = parse_lod(blob, p, N, abs_start, li)
    tc = i32(blob, p); p += 4
    print(f"tail @{p-4}: count={tc}")
    trips = [struct.unpack_from("<3i", blob, p + i*12) for i in range(tc)]
    p += tc * 12
    for i, t in enumerate(trips):
        print(f"  tail[{i:2d}] ({t[0]} {N[t[0]] if 0<=t[0]<len(N) else '?'!r}, {t[1]}, {t[2]})")
    tail_ints = list(struct.unpack_from(f"<{(len(blob)-p)//4}i", blob, p)); p = len(blob)
    print(f"tail ints ({len(tail_ints)}): {tail_ints}")
    print(f"final p = {p} (blob len {len(blob)}) {'OK' if p == len(blob) else '!! MISMATCH'}")
    return dict(props=props, bones=bones, depth=depth, tail_count=tc, trips=trips,
                tail_ints=tail_ints, tail_start=p - 48 - tc*12 - 4)

def names_of(path, count, off):
    d = open(path, "rb").read()
    out, p = [], off
    for _ in range(count):
        ln = struct.unpack_from("<i", d, p)[0]
        out.append(d[p+4:p+4+ln].decode("ascii", "replace").rstrip("\x00"))
        p += 4 + ln + 8
    return out

if __name__ == "__main__":
    import sys
    sys.path.insert(0, "tools")
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    if which in ("assembly", "both"):
        blob = open("build/AssemblyPET.upk", "rb").read()[20262:20262+4208613]
        N = names_of("build/AssemblyPET.upk", 58, 129)
        parse_mesh(blob, N, 20262, "AssemblyPET")
    if which in ("octane", "both"):
        blob = open("build/octane_mesh.bin", "rb").read()
        from rl_open import RLFile
        import os
        rl_cooked = os.environ.get("RL_COOKED", os.path.expanduser(
            "~/.steam/steam/steamapps/common/rocketleague/TAGame/CookedPCConsole"))
        f = RLFile(os.path.join(rl_cooked, "Body_Octane_SF.upk"))
        N = f.names()
        parse_mesh(blob, N, 1434536, "Octane")
