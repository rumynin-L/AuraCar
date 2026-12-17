#!/usr/bin/env python3
"""Minimal UE3 package dumper: header, name/import/export tables."""
import struct, sys

data = open(sys.argv[1], 'rb').read()
pos = 0

def u32():
    global pos
    v = struct.unpack_from('<I', data, pos)[0]; pos += 4; return v

def i32():
    global pos
    v = struct.unpack_from('<i', data, pos)[0]; pos += 4; return v

def fstring():
    global pos
    n = struct.unpack_from('<i', data, pos)[0]; pos += 4
    if n < 0:
        s = data[pos:pos - 2 * n].decode('utf-16-le', 'replace').rstrip('\x00'); pos += -2 * n
    else:
        s = data[pos:pos + n].decode('ascii', 'replace').rstrip('\x00'); pos += n
    return s

def fname():
    return (i32(), i32())

tag = u32()
assert tag == 0x9E2A83C1, hex(tag)
ver_raw = u32()
version, licensee = ver_raw & 0xFFFF, ver_raw >> 16
total_header = i32()
folder = fstring()
flags = u32()
name_count, name_off = i32(), i32()
exp_count, exp_off = i32(), i32()
imp_count, imp_off = i32(), i32()
depends = i32()
imp_exp_guids_off = i32(); imp_guids = i32(); exp_guids = i32()
thumb_off = i32()
pos += 16  # GUID
gen_count = i32()
for _ in range(gen_count):
    pos += 12
engine_ver = i32(); cooker_ver = i32()
comp_flags = u32(); comp_chunks = i32()
pos += 4 * 0 if comp_chunks == 0 else 0
pkg_source = u32()
print(f"version={version} licensee={licensee} folder={folder!r} flags=0x{flags:08X}")
print(f"engine_ver={engine_ver} cooker_ver={cooker_ver} compression=0x{comp_flags:X} pkg_source=0x{pkg_source:08X}")
print(f"names={name_count}@{name_off} imports={imp_count}@{imp_off} exports={exp_count}@{exp_off}")

# name table: FString + 8 bytes (flags + hash)
pos = name_off
names = []
for _ in range(name_count):
    s = fstring(); pos += 8
    names.append(s)

def nn(idx):
    if 0 <= idx < len(names):
        return names[idx]
    return f"#{idx}"

# import table: FName ClassPackage, FName ClassName, int32 OuterIndex, FName ObjectName
pos = imp_off
imports = []
for _ in range(imp_count):
    cp, cn = fname(), fname()
    outer = i32()
    obj = fname()
    imports.append((nn(cp[0]), nn(cn[0]), outer, nn(obj[0])))

print("\n-- IMPORTS (class package.Class -- object, outer) --")
for cp, cn, outer, obj in imports:
    print(f"  {cp}.{cn} -- {obj} (outer={outer})")

# export table (UE3 v868): fixed 68-byte entries. SerialSize@0x20, SerialOffset@0x24.
print("\n-- EXPORTS (name -- class, size@offset) --")
for i in range(exp_count):
    entry = exp_off + i * 68
    cls, sup, outer = struct.unpack_from('<iii', data, entry)
    nm, num = struct.unpack_from('<ii', data, entry + 12)
    oflags = struct.unpack_from('<I', data, entry + 24)[0]
    size, off = struct.unpack_from('<ii', data, entry + 32)
    if cls < 0:
        ci = imports[-cls - 1]
        cname = f"{ci[1]}.{ci[3]}" if ci[0] != 'Class' else ci[3]
    elif cls == 0:
        cname = '(class)'
    else:
        cname = nn(cls)
    oname = nn(nm) + (f"_{num}" if num else "")
    print(f"  {oname} -- {cname}, {size}@{off} (outer={outer}, flags=0x{oflags:08X})")

print("\n-- NAME TABLE --")
for i, s in enumerate(names):
    print(f"  [{i}] {s}")
