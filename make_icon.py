"""Build a pixel-art desk icon for the Dock."""
import struct
import zlib
from pathlib import Path

art = [
    '                ',
    '  bbbbbbbbbbbb  ',
    ' bbbbbbbbbbbbbb ',
    ' bbbbbbbbbbyyyb ',
    ' bdddddddddyyyb ',
    ' bdaaaaaaadbybb ',
    ' bdaffaaaadbbbb ',
    ' bdaaafaafdgggb ',
    ' bdaaaaaaadgggb ',
    ' bdddddddddbybb ',
    ' bbbbbwbbbbrrbb ',
    ' bwwwwwwwwwwwwb ',
    ' brrrrrrrrrrrrb ',
    ' bbrbbbbbbbbrbb ',
    '  bbbbbbbbbbbb  ',
    '                ',
]
colors = dict(b='1c3444', d='101d2d', a='498d96', f='defdf0', y='ffda79',
              g='80ce86', r='bf7657', w='f8cf91')


def chunk(name, data):
    return struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data))


def png(n):
    raw = bytearray()
    for y in range(n):
        raw.append(0)
        for x in range(n):
            c = art[y*16//n][x*16//n]
            if c == ' ' and n > 16:
                dx, dy = [max(0, abs((p+.5)*16/n-8)-4.4) for p in (x,y)]
                if dx*dx+dy*dy < 2.85**2:
                    c = 'b'
            raw.extend(bytes.fromhex(colors[c]+'ff') if c in colors else bytes(4))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', n,n,8,6,0,0,0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


parts = bytearray()
for size, code in zip([16,32,64,128,256,512,1024], [b'icp4',b'icp5',b'icp6',b'ic07',b'ic08',b'ic09',b'ic10']):
    data = png(size)
    parts.extend(code + struct.pack('>I', 8+len(data)) + data)
Path('build/room.icns').write_bytes(b'icns'+struct.pack('>I',8+len(parts))+parts)
