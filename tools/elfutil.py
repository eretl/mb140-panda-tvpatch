"""Tiny helpers for the MIPS32 little-endian aurora.elf: VA <-> file offset, word access, disassembly."""
import struct
from elftools.elf.elffile import ELFFile


class Elf:
    def __init__(self, path):
        with open(path, 'rb') as f:
            self.data = bytearray(f.read())
            ef = ELFFile(f)
            assert ef['e_machine'] == 'EM_MIPS' and ef.little_endian, 'expected a MIPS little-endian ELF'
            self.segs = [(s['p_vaddr'], s['p_offset'], s['p_filesz'])
                         for s in ef.iter_segments() if s['p_type'] == 'PT_LOAD']

    def va2off(self, va):
        for v, o, sz in self.segs:
            if v <= va < v + sz:
                return o + va - v
        raise ValueError('VA 0x%x not in a loadable segment' % va)

    def rd(self, va):
        return struct.unpack_from('<I', self.data, self.va2off(va))[0]

    def wr(self, va, word):
        struct.pack_into('<I', self.data, self.va2off(va), word)

    def save(self, path):
        with open(path, 'wb') as f:
            f.write(self.data)

    def dis(self, va, count):
        """Print a disassembly listing (needs the optional 'capstone' package)."""
        try:
            from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN
        except ImportError:
            for k in range(count):
                print('  %08x: %08x' % (va + 4 * k, self.rd(va + 4 * k)))
            return
        md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 + CS_MODE_LITTLE_ENDIAN)
        o = self.va2off(va)
        for insn in md.disasm(bytes(self.data[o:o + 4 * count]), va):
            print('  %08x: %-8s %s' % (insn.address, insn.mnemonic, insn.op_str))
