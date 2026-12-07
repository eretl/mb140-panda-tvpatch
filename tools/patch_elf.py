#!/usr/bin/env python3
"""Binary patches for aurora.elf from Vestel MB140 firmware V.2.45.1.2 (MIPS32 LE, non-PIC).

Every patch first asserts the original instruction words, so running it on any other
firmware build stops with an AssertionError instead of producing a broken binary.

usage: patch_elf.py IN.elf OUT.elf [--cec-ms 500] [--ver 107] [--no-qs-ac] [--no-qs-dark] [--no-no-menu]
See docs/PATCHES.md for what each patch does.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elfutil import Elf

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('src'); ap.add_argument('dst')
ap.add_argument('--cec-ms', type=int, default=500, help='timeout of the CEC / HDMI-control popups in ms (orig. 3000 / 15000)')
ap.add_argument('--ver', type=int, default=107, help='last number of the reported software version V.2.45.1.N (orig. 2)')
ap.add_argument('--cave', type=lambda s: int(s, 16), default=0xab7c24, help='3-word code cave for patch 1 (hex)')
ap.add_argument('--no-qs-ac', dest='qs_ac', action='store_false', help='disable patch 7/8 (quick standby after mains power-on)')
ap.add_argument('--no-qs-dark', dest='qs_dark', action='store_false', help='disable the dark boot (no backlight flash) part of patch 7/8')
ap.add_argument('--no-no-menu', dest='no_menu', action='store_false', help='disable patch 9 (no main menu right after power-on)')
ap.add_argument('--nomenu-ms', type=int, default=5000)
ap.add_argument('--fast-hdmi', action='store_true',
                help='patch 10 (experimental): skip the redundant HDMI hot-plug cut at the first source selection after boot')
ap.add_argument('--defer-db-backup', type=int, default=0, metavar='MS',
                help='patch 11 (experimental): no settings-DB flush to flash before MS ms after boot (e.g. 20000)')
ap.add_argument('--qs-delay', type=int, default=0, metavar='MS',
                help='patch 7/8 variant: post the POWER key MS ms after UI init instead of immediately (lets CEC start first)')
ap.add_argument('--qs-hours', type=float, default=0, metavar='H',
                help='patch 13 (experimental): after H hours in quick standby fall back to deep standby (needs patch 9)')
ap.add_argument('--no-lang-menu', action='store_true',
                help='patch 14: hide the menu-language item (use with build.sh --langs eng)')
ap.add_argument('--cec-early-route', action='store_true',
                help='patch 15 (experimental): send <Set Stream Path> right at CEC system init (wakes the HDMI source ~1.7 s sooner)')
ap.add_argument('--cec-debug', action='store_true',
                help='diagnostic: print all CEC traffic on the UART from boot (needs patch 7/8 and the K region)')
ap.add_argument('-q', '--quiet', action='store_true', help='no disassembly listing')
a = ap.parse_args()
assert 100 <= a.cec_ms <= 0x7fff and 0 <= a.ver <= 0xff
if not a.qs_ac:
    a.qs_dark = False

e = Elf(a.src)
rd, wr = e.rd, e.wr

# ---- MIPS encoders -------------------------------------------------------------------------
JAL = lambda t: 0x0c000000 | ((t >> 2) & 0x3ffffff)
J = lambda t: 0x08000000 | ((t >> 2) & 0x3ffffff)
def I(op, rs, rt, im): return (op << 26) | (rs << 21) | (rt << 16) | (im & 0xffff)
ZERO, V0, V1, A0, A1, A2, A3, T0, T1, T2, T3, T4, S0, S1, S2, SP, RA = 0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 16, 17, 18, 29, 31
ADDIU = lambda rt, rs, im: I(9, rs, rt, im)
SLTIU = lambda rt, rs, im: I(11, rs, rt, im)
ANDI = lambda rt, rs, im: I(12, rs, rt, im)
ORI = lambda rt, rs, im: I(13, rs, rt, im)
LUI = lambda rt, im: I(15, 0, rt, im)
LW = lambda rt, off, base: I(0x23, base, rt, off)
SW = lambda rt, off, base: I(0x2b, base, rt, off)
MOVE = lambda rd_, rs: (rs << 21) | (rd_ << 11) | 0x21               # addu rd, rs, zero
SUBU = lambda rd_, rs, rt: (rs << 21) | (rt << 16) | (rd_ << 11) | 0x23
SLTU = lambda rd_, rs, rt: (rs << 21) | (rt << 16) | (rd_ << 11) | 0x2b
JR = lambda rs: (rs << 21) | 8
DIVU = lambda rs, rt: (rs << 21) | (rt << 16) | 0x1b
MFLO = lambda rd_: (rd_ << 11) | 0x12
BGTZ = lambda rs, off: I(7, rs, 0, off)
BRA = lambda off: I(4, 0, 0, off)                      # b off
BNE = lambda rs, rt, off: I(5, rs, rt, off)
BEQZ = lambda rs, off: I(4, rs, 0, off)
BNEZ = lambda rs, off: I(5, rs, 0, off)
NOP = 0

GETMS = 0x12eb6d0          # PLT MsOS_GetSystemTime (ms since boot)
NEW = 0x12eaed0            # PLT operator new
# globals live in the page slack after .bss end (0x16033b4) below the heap start (0x1604000)
G_HI = 0x160
TS_LO, FLAG_LO, BLK_LO, DL_LO = 0x3fec, 0x3ff0, 0x3ff4, 0x3ff8
QST_LO = 0x3fe0                     # 0x1603fe0: time (ms) the current quick standby started (--qs-hours)
PEND_LO = 0x3fe4                    # 0x1603fe4: time (ms) to post the delayed POWER key (--qs-delay)

# ---- Patch 1: CEC "remote will control <device>" popup 3000 ms -> cec_ms --------------------
CALL, EXEC = 0xac5d04, 0xddd114
assert rd(0xac5c28) == 0x24a53b38          # "CONTROL_SWITCH_USER_MSG"
assert rd(0xac5cfc) == JAL(0xc221b8)        # AutoMessagePrompt ctor
assert rd(CALL) == JAL(EXEC) and rd(CALL + 4) == 0x27a40038
assert rd(0xc22404) == 0x24020bb8 and rd(0xc22408) == 0xae22221c   # default 3000 ms -> field 0x221c
CAVE = a.cave
assert rd(CAVE) == rd(CAVE + 4) == rd(CAVE + 8) == 0 and rd(CAVE - 8) == 0x03e00008
for k, w in enumerate([ADDIU(V0, ZERO, a.cec_ms), J(EXEC), SW(V0, 0x221c, A0)]):
    wr(CAVE + 4 * k, w)
wr(CALL, JAL(CAVE))

# ---- Patch 2: Config QuickStandby/MenuControl -> always true ---------------------------------
QS = 0xcea4a8
assert rd(QS) == 0x27bdffe0 and rd(QS + 4) == 0xafbf001c and rd(QS + 8) == JAL(0x9f45c0)
wr(QS, JR(RA)); wr(QS + 4, ADDIU(V0, ZERO, 1))

# ---- Patch 3: show QUICK_STANDBY item in Settings > Other -----------------------------------
BR = 0xb1a850
assert rd(BR - 8) == 0x0320f809 and rd(BR) == 0x10400096
wr(BR, NOP)

# ---- Patch 4: software version V.2.45.1.2 -> V.2.45.1.<ver> ---------------------------------
VER = 0x4da140
assert rd(VER - 4) == 0x3c02022d and rd(VER) == 0x24420102
wr(VER, 0x24420100 | a.ver)

# ---- Patch 5: HINT_HDMI_CONTROL popup 15 s -> cec_ms ----------------------------------------
H = 0xaf908c
assert rd(0xaf9048) == 0x24636d48 and rd(H - 4) == 0x27a40028
assert rd(H) == JAL(0xc22c44) and rd(H + 4) == 0x2405000f
assert rd(0xc22c4c) == 0xac82221c and rd(0xc22c50) == 0x24020001 and rd(0xc22c54) == 0xa0822220
wr(H, JAL(0xc22c4c)); wr(H + 4, ADDIU(V0, ZERO, a.cec_ms))

# ---- Patch 6: respect menu "Power Up Mode" after a mains power cut --------------------------
F = 0x4cd560
assert rd(F - 4) == 0x8e030008 and rd(F) == 0x1472001c and rd(F + 4) == 0x0040a021
wr(F, NOP)

# ---- Patch 7/8: after mains power-on go to *quick* standby instead of deep standby ----------
if a.qs_ac:
    H0, H1 = 0xabbe24, 0xabbf54   # ENTERACTIVESTANDBY console handler (only used on PHILIPS brand) = code space
    assert rd(H0) == 0x27bdffc8 and rd(H0 + 4) == 0xafb0002c and rd(0xabbea0) == 0x24040010 and rd(0xabbeb0) == 0x2405021f
    assert rd(0xac19fc) == 0x24c6be24
    code = {H0: [JR(RA), NOP]}
    C1 = H0 + 8                   # wrapper of ICE_LowPowerModeForceStandby (called from main)
    c1 = [ADDIU(SP, SP, -0x20), SW(RA, 0x1c, SP),
          JAL(0x4cd3fc), NOP,
          LW(RA, 0x1c, SP),
          ADDIU(T0, ZERO, 1),
          BNE(V0, T0, 7),                         # not "standby" -> out
          LUI(T1, 0x14b),
          LW(T1, -0x5fd8, T1),                    # exit_type (0 = mains power-on)
          BNEZ(T1, 4),
          LUI(T2, G_HI),
          SW(T0, FLAG_LO, T2),                    # flag = 1
          SW(T0, BLK_LO, T2) if a.qs_dark else NOP,   # backlight block = 1
          MOVE(V0, ZERO),                         # boot normally
          JR(RA), ADDIU(SP, SP, 0x20)]
    code[C1] = c1
    C2 = C1 + 4 * len(c1)          # tail of MainWindow init: post POWER key once
    c2 = [LUI(T0, G_HI), LW(T1, FLAG_LO, T0),
          BEQZ(T1, 20), ADDIU(S1, ZERO, 1),       # (delay slot = original instruction)
          SW(ZERO, FLAG_LO, T0),
          JAL(GETMS) if a.qs_dark else NOP, NOP,
          ADDIU(V0, V0, 10000),                   # deadline = now + 10 s
          LUI(T0, G_HI),
          SW(V0, DL_LO, T0) if a.qs_dark else NOP,
          ADDIU(T1, ZERO, 2),
          SW(T1, BLK_LO, T0) if a.qs_dark else NOP,
          JAL(NEW), ADDIU(A0, ZERO, 0x10),
          MOVE(S2, V0), MOVE(A0, V0),
          JAL(0xe26a64), ADDIU(A1, ZERO, 0x21f),  # KeyEvent(ev, POWER)
          LUI(V0, 0x158), LW(A0, 0x1ff0, V0),     # UI event queue
          MOVE(A1, S2),
          JAL(0xe1a5c4), ADDIU(A2, ZERO, 1),      # post(queue, ev, 1)
          LW(RA, 0x85c, SP), J(0xade428), NOP]
    if a.qs_delay:
        # --qs-delay: only arm a timer here; the POWER key is posted later by the periodic hook
        # (patch 11 site), when CEC and the other services have started.
        c2 = [LUI(T0, G_HI), LW(T1, FLAG_LO, T0),
              BEQZ(T1, 7), ADDIU(S1, ZERO, 1),    # (delay slot = original instruction)
              SW(ZERO, FLAG_LO, T0),
              JAL(GETMS), NOP,
              ADDIU(V0, V0, a.qs_delay),
              LUI(T0, G_HI), SW(V0, PEND_LO, T0), # pending POWER at now + qs_delay
              LW(RA, 0x85c, SP), J(0xade428), NOP]
    code[C2] = c2
    end = C2 + 4 * len(c2)
    if a.qs_dark:
        C3 = end                   # entry of panel/backlight enable (a0 = on/off)
        c3 = [LUI(T0, G_HI), LW(T1, BLK_LO, T0),
              BEQZ(T1, 20), ANDI(T2, A0, 0xff),
              ADDIU(T3, ZERO, 2),
              BNE(T1, T3, 21), NOP,               # block==1 -> b1
              BEQZ(T2, 14), NOP,                  # block==2 + OFF -> unblock
              ADDIU(SP, SP, -0x20), SW(RA, 0x1c, SP),
              JAL(GETMS), SW(A0, 0x18, SP),
              LW(RA, 0x1c, SP), LW(A0, 0x18, SP), ADDIU(SP, SP, 0x20),
              LUI(T0, G_HI), LW(T1, DL_LO, T0),
              SLTU(T1, V0, T1),                   # now < deadline -> ignore ON
              BNEZ(T1, 9), NOP, NOP,
              SW(ZERO, BLK_LO, T0),               # unblock
              ADDIU(SP, SP, -0x30), SW(S2, 0x24, SP), J(0x5056d0), NOP,   # original prologue, continue
              BEQZ(T2, -5), NOP,                  # b1: OFF passes, ON ignored
              JR(RA), NOP]
        code[C3] = c3
        end = C3 + 4 * len(c3)
    assert end <= H1
    for base, ws in code.items():
        for k, w in enumerate(ws):
            wr(base + 4 * k, w)
    for va in range(end, H1, 4):
        wr(va, NOP)
    assert rd(0x52048c) == JAL(0x4cd3fc) and rd(0x520490) == 0 and rd(0x520494) == 0x24030001
    wr(0x52048c, JAL(C1))
    assert rd(0xade41c) == 0xa2020d6a and rd(0xade420) == 0x24110001 and rd(0xade424) == 0x8fbf085c and rd(0xade428) == 0x02201021
    wr(0xade420, J(C2))

# ---- Patch 9: no main menu during the first seconds after leaving standby -------------------
G0, G1 = 0xabbf54, 0xabc084       # EXITACTIVESTANDBY console handler (PHILIPS only) = code space
g_end = G0 + 8
if a.no_menu or a.fast_hdmi:
    assert rd(G0) == 0x27bdffc8 and rd(G0 + 4) == 0xafb0002c and rd(0xabbfe0) == 0x2405021f
    assert rd(0xac19d4) == 0x24c6bf54
    wr(G0, JR(RA)); wr(G0 + 4, NOP)
if a.no_menu:
    C4 = G0 + 8                    # StandbyController::setDeviceStandbyStatus(this, in_standby)
    c4 = [ANDI(T0, A1, 0xff), BNEZ(T0, 12), NOP,
          ADDIU(SP, SP, -0x20), SW(RA, 0x1c, SP), SW(A0, 0x18, SP),
          JAL(GETMS), SW(A1, 0x14, SP),
          LW(RA, 0x1c, SP), LW(A0, 0x18, SP), LW(A1, 0x14, SP), ADDIU(SP, SP, 0x20),
          LUI(T0, G_HI), SW(V0, TS_LO, T0),       # timestamp = now
          ADDIU(SP, SP, -0x30), SW(S1, 0x28, SP), J(0xcf355c), NOP]
    if a.qs_ac and a.qs_delay:
        # entering standby while the delayed POWER is still pending (user/CEC pressed POWER on
        # the dark screen): cancel it and lift the backlight block, so the next wake-up is normal
        c4 = [ANDI(T0, A1, 0xff),
              BEQZ(T0, 6), LUI(T1, G_HI),
              LW(T2, PEND_LO, T1),
              BEQZ(T2, 3), NOP,
              SW(ZERO, PEND_LO, T1),
              SW(ZERO, BLK_LO, T1)] + c4
    if a.qs_hours:
        # leaving standby (in_standby == 0): end of the timed quick-standby session
        c4 = [ANDI(T0, A1, 0xff),
              BNEZ(T0, 2), LUI(T1, G_HI),
              SW(ZERO, QST_LO, T1)] + c4
    C5 = C4 + 4 * len(c4)         # MainWindow MENU key handler
    c5 = [ADDIU(SP, SP, -0x20), SW(RA, 0x1c, SP), SW(A0, 0x18, SP),
          JAL(GETMS), SW(A1, 0x14, SP),
          LW(RA, 0x1c, SP), LW(A0, 0x18, SP), LW(A1, 0x14, SP), ADDIU(SP, SP, 0x20),
          LUI(T0, G_HI), LW(T1, TS_LO, T0),
          SUBU(T1, V0, T1), SLTIU(T1, T1, a.nomenu_ms),
          BEQZ(T1, 3), NOP,
          JR(RA), ADDIU(V0, ZERO, 1),             # too soon: swallow MENU, report handled
          ADDIU(SP, SP, -0x2cd8), SW(S0, 0x2cc8, SP), J(0xadc2a4), NOP]
    for k, w in enumerate(c4): wr(C4 + 4 * k, w)
    for k, w in enumerate(c5): wr(C5 + 4 * k, w)
    g_end = C5 + 4 * len(c5)
    assert rd(0xcf3554) == 0x27bdffd0 and rd(0xcf3558) == 0xafb10028 and rd(0xcf355c) == 0xafb00024
    wr(0xcf3554, J(C4)); wr(0xcf3558, NOP)
    assert rd(0xadc29c) == 0x27bdd328 and rd(0xadc2a0) == 0xafb02cc8 and rd(0xadc2a4) == 0x00808021
    wr(0xadc29c, J(C5)); wr(0xadc2a0, NOP)

# ---- Patch 10 (--fast-hdmi): no second HDMI hot-plug cut right after boot -------------------
# ICE_VideoSelectSource drops HPD (+DDC) of the HDMI port before switching to it; the matching
# enable in ICE_VideoStart then waits until HPD was low for >= 520 ms and the source device has
# to redo EDID/HDCP. At boot mapi_HardwareInit has just done the same cut on all ports, so the
# first one coming from ICE_VideoSelectSource is skipped (later source switches are unchanged).
HPD_LO = 0x3fe8                   # 0x1603fe8: "first HDMI select done" flag
if a.fast_hdmi:
    HPD_FN, HPD_CALL = 0x52e2d8, 0x581644
    assert rd(HPD_CALL) == JAL(HPD_FN) and rd(HPD_CALL + 4) in (0x00002021, 0x00002025), hex(rd(HPD_CALL + 4))  # move a0,zero
    assert rd(HPD_FN) == 0x24a2ffe9 and rd(HPD_FN + 0x20) == 0x309200ff, hex(rd(HPD_FN))  # addiu v0,a1,-0x17 ; andi s2,a0,0xff
    C6 = g_end
    c6 = [ANDI(T0, A0, 0xff),
          BNEZ(T0, 6), LUI(T1, G_HI),     # enabling -> original
          LW(T2, HPD_LO, T1),
          BNEZ(T2, 3), ADDIU(T3, ZERO, 1),  # already done once -> original
          JR(RA), SW(T3, HPD_LO, T1),       # first cut after boot: skip it, remember
          J(HPD_FN), NOP]
    for k, w in enumerate(c6): wr(C6 + 4 * k, w)
    g_end = C6 + 4 * len(c6)
    wr(HPD_CALL, JAL(C6))

# ---- Patch 12 (--qs-delay MS): enter the automatic quick standby only after CEC is up -------
# Patch 7/8 posts the POWER key right at the end of MainWindow init. At that moment the CEC
# stack is not fully running, so it never learns that the TV went to standby and the first
# <Image View On> from a source after a mains cut is lost (POWER on the remote via CEC had to
# be pressed twice). With --qs-delay the key is posted MS ms later from the periodic hook
# below; the screen stays dark (backlight block) meanwhile.
# ---- Patch 11 (--defer-db-backup MS): keep the boot quiet on the SPI flash ------------------
# The live settings DB is /tmp/settingsDB.db (RAM). A background thread polls a dirty flag
# every 50 ms (0x93efb4) and copies the whole DB (~320 KB) into JFFS2 on the SPI flash
# (/conf/sqlite_db/settingsDBBackup.db). Boot writes a few settings, so this happens twice
# while aurora.elf is still paging itself in from the same flash chip. Until MS ms after
# boot the thread now treats the DB as clean; the flag stays set, so it is flushed later.
# ---- Periodic hook (patch 11 and --qs-delay) ------------------------------------------------
# Code space: the factory serial-console command CONTRASTDOWN (0xabc1a4..0xabc48c).
K0, K1 = 0xabc1a4, 0xabc48c
use_k = a.defer_db_backup or (a.qs_ac and a.qs_delay) or a.qs_hours
if use_k:
    assert rd(K0) == 0x27bdffa0 and rd(K0 + 4) == 0xafb0003c and rd(K1) == 0x27bdffa0      # CONTRASTDOWN / CONTRASTUP prologues
    wr(K0, JR(RA)); wr(K0 + 4, NOP)
k_end = K0 + 8

def asm(base, prog, labels):
    """write prog at base; a tuple (fn, *args, 'label') is a branch to a label"""
    for k, w in enumerate(prog):
        if isinstance(w, tuple):
            fn, args = w[0], w[1:]
            w = fn(*args[:-1], labels[args[-1]] - (k + 1))
        wr(base + 4 * k, w)
    return base + 4 * len(prog)

if a.defer_db_backup or (a.qs_ac and a.qs_delay):
    assert rd(0x93efd4) == 0x92020052 and rd(0x93efd8) == 0x10400019     # lbu v0,0x52(s0) ; beqz v0,0x93f040
    assert rd(0x93efdc) == 0x8fbf002c and rd(0x93f040) == 0x8fb20028     # lw ra,0x2c(sp)  ; lw s2,0x28(sp)
    if a.defer_db_backup:
        assert 1000 <= a.defer_db_backup <= 0x7fff
    C7 = k_end
    prog, labels = [], {}
    def L(name): labels[name] = len(prog)
    def B(fn, *args): prog.append((fn,) + args)          # branch with label as last arg
    E = prog.append
    E(ADDIU(SP, SP, -0x20)); E(SW(RA, 0x1c, SP))
    E(JAL(GETMS)); E(NOP)
    E(SW(V0, 0x18, SP))                                  # now
    if a.qs_ac and a.qs_delay:
        E(LUI(T0, G_HI)); E(LW(T1, PEND_LO, T0))
        B(BEQZ, T1, 'nopend'); E(SLTU(T2, V0, T1))       # nothing pending
        B(BNEZ, T2, 'nopend'); E(NOP)                    # not yet
        E(SW(ZERO, PEND_LO, T0))
        E(ADDIU(T1, V0, 10000)); E(SW(T1, DL_LO, T0) if a.qs_dark else NOP)
        E(ADDIU(T2, ZERO, 2)); E(SW(T2, BLK_LO, T0) if a.qs_dark else NOP)
        E(JAL(NEW)); E(ADDIU(A0, ZERO, 0x10))
        E(SW(V0, 0x14, SP)); E(MOVE(A0, V0))
        E(JAL(0xe26a64)); E(ADDIU(A1, ZERO, 0x21f))      # KeyEvent(ev, POWER)
        E(LUI(V0, 0x158)); E(LW(A0, 0x1ff0, V0))         # UI event queue
        E(LW(A1, 0x14, SP))
        E(JAL(0xe1a5c4)); E(ADDIU(A2, ZERO, 1))          # post(queue, ev, 1)
        L('nopend')
    E(LW(V0, 0x18, SP)); E(LW(RA, 0x1c, SP)); E(ADDIU(SP, SP, 0x20))
    if a.defer_db_backup:
        E(SLTIU(T0, V0, a.defer_db_backup))
        B(BNEZ, T0, 'clean')                             # still booting -> treat as clean
    E(I(0x24, S0, V0, 0x52))                             # lbu v0, 0x52(s0)   dirty flag
    B(BNEZ, V0, 'ret'); E(NOP)
    L('clean'); E(J(0x93f040)); E(LW(RA, 0x2c, SP))      # original "nothing to do" path
    L('ret'); E(JR(RA)); E(NOP)                          # ra = 0x93efdc -> backup
    k_end = asm(C7, prog, labels)
    wr(0x93efd4, JAL(C7)); wr(0x93efd8, NOP)

# ---- Patch 13 (--qs-hours H): quick standby only for H hours, then deep standby ------------
# StandbyController::enterStandbyMode (0xcf30d4) asks the settings whether Quick Standby is on
# (0xcf3124). In quick standby it arms its wake-up timer (setWakeupTimer 0xcf3038, seconds in
# this+0xe4); when that fires, the controller goes through the STANDBY state and calls
# enterStandbyMode again. The decision now answers "Quick Standby on" only until H hours
# after the quick standby started, and the timer is shortened so the re-check happens at H
# hours. Then the normal deep-standby path is taken. Waking up clears the start time (patch 9
# hook of setDeviceStandbyStatus).
if a.qs_hours:
    assert a.no_menu, '--qs-hours needs patch 9'
    QMS = int(a.qs_hours * 3600000)
    assert 60000 <= QMS <= 48 * 3600000
    assert rd(0xcf3124) == JAL(0xd06708) and rd(0xcf3128) in (0x02209021, 0x02209025)   # move s2,s1
    assert rd(0xd06708) == JR(RA) and rd(0xd0670c) == 0x908201d1                      # lbu v0,0x1d1(a0)
    assert rd(0xcf309c) == LW(V1, 0xe4, S0) and rd(0xcf30a0) == ADDIU(A3, ZERO, 0x3e8)
    assert rd(0xcf30a4) == LW(A0, 0, V0)
    D1 = k_end                     # replaces "jal QuickStandbyEnabled" in enterStandbyMode
    prog, labels = [], {}
    def L(name): labels[name] = len(prog)
    def B(fn, *args): prog.append((fn,) + args)
    E = prog.append
    E(ADDIU(SP, SP, -0x20)); E(SW(RA, 0x1c, SP))
    E(JAL(0xd06708)); E(NOP)                             # v0 = Quick Standby enabled
    B(BEQZ, V0, 'out'); E(NOP)
    E(SW(V0, 0x18, SP))
    E(JAL(GETMS)); E(NOP)
    E(LUI(T0, G_HI)); E(LW(T1, QST_LO, T0))
    B(BNEZ, T1, 'have'); E(NOP)
    E(SW(V0, QST_LO, T0))                                # first entry: session starts now
    B(BEQZ, ZERO, 'keep'); E(NOP)
    L('have'); E(SUBU(T2, V0, T1))                       # elapsed ms
    E(LUI(T3, QMS >> 16)); E(ORI(T3, T3, QMS & 0xffff))
    E(SLTU(T2, T2, T3))
    B(BNEZ, T2, 'keep'); E(NOP)
    B(BEQZ, ZERO, 'out'); E(MOVE(V0, ZERO))              # time is up -> deep standby
    L('keep'); E(LW(V0, 0x18, SP))
    L('out'); E(LW(RA, 0x1c, SP)); E(JR(RA)); E(ADDIU(SP, SP, 0x20))
    k_end = asm(D1, prog, labels)
    D2 = k_end                     # replaces "lw v1,0xe4(s0)" in setWakeupTimer: cap to time left
    prog, labels = [], {}
    E = prog.append
    E(LW(V1, 0xe4, S0))
    E(LUI(T0, G_HI)); E(LW(T1, QST_LO, T0))
    B(BEQZ, T1, 'done'); E(NOP)                          # no timed session running
    E(ADDIU(SP, SP, -0x20)); E(SW(RA, 0x1c, SP)); E(SW(V0, 0x18, SP)); E(SW(A3, 0x14, SP))
    E(JAL(GETMS)); E(SW(V1, 0x10, SP))
    E(LUI(T0, G_HI)); E(LW(T1, QST_LO, T0))
    E(SUBU(T2, V0, T1))                                  # elapsed ms
    E(LUI(T3, QMS >> 16)); E(ORI(T3, T3, QMS & 0xffff))
    E(SUBU(T3, T3, T2))                                  # ms left
    B(BGTZ, T3, 'pos'); E(NOP)
    E(ADDIU(T3, ZERO, 1000))
    L('pos'); E(ADDIU(T4, ZERO, 1000)); E(DIVU(T3, T4)); E(MFLO(T3)); E(ADDIU(T3, T3, 1))   # s left (+1)
    E(LW(V1, 0x10, SP))
    E(SLTU(T4, T3, V1))
    B(BEQZ, T4, 'rest'); E(NOP)
    E(MOVE(V1, T3))                                      # timer = min(original, time left)
    L('rest'); E(LW(RA, 0x1c, SP)); E(LW(V0, 0x18, SP)); E(LW(A3, 0x14, SP)); E(ADDIU(SP, SP, 0x20))
    L('done'); E(JR(RA)); E(NOP)
    k_end = asm(D2, prog, labels)
    wr(0xcf3124, JAL(D1))
    wr(0xcf309c, JAL(D2))          # delay slot keeps "addiu a3,zero,1000"

# ---- Patch 15 (--cec-early-route): wake the HDMI source sooner after power-on ---------------
# At system init NovoCECController handles event 0x2a: if CEC is enabled (byte 0x3b) it calls
# 0xd64230, which broadcasts <Request Active Source> and queries the known devices. The
# <Set Stream Path> that actually wakes a source in standby comes ~1.7 s later, after a poll of
# all logical addresses, from the virtual method at vtable offset 0x48 (0xd62b9c, routes CEC
# to the current input). The call at 0xd664b8 now goes through a cave that runs that method
# first and then the original 0xd64230.
if a.cec_early_route:
    assert use_k
    RAS, RAS_CALL, VT = 0xd64230, 0xd664b8, 0x10df500
    assert rd(RAS_CALL) == JAL(RAS) and rd(RAS_CALL + 4) == MOVE(A0, S0)
    assert rd(RAS + 0x48) == 0x24060085 and rd(VT + 0x48) == 0xd62b9c and rd(0xd62b9c) == 0x9082003b
    T9 = 25
    ER = k_end
    er = [ADDIU(SP, SP, -0x20), SW(RA, 0x1c, SP), SW(A0, 0x18, SP),
          LW(V0, 0, A0), LW(T9, 0x48, V0),
          (T9 << 21) | (RA << 11) | 9, NOP,          # jalr t9 (a0 = this)
          LW(A0, 0x18, SP),
          JAL(RAS), NOP,
          LW(RA, 0x1c, SP), JR(RA), ADDIU(SP, SP, 0x20)]
    for k, w in enumerate(er): wr(ER + 4 * k, w)
    k_end = ER + 4 * len(er)
    wr(RAS_CALL, JAL(ER))

# ---- Diagnostic (--cec-debug): print CEC traffic from boot (g_ice_debug |= 0x800) ------------
# g_ice_debug (0x154d430, .bss) gates the [ICE_CEC] prints; the console command
# "set_ice_debug_flag 1-0x00000800" sets it only at run time. Here the patch 7/8 wrapper in
# main() stores it before calling ICE_LowPowerModeForceStandby.
if a.cec_debug:
    assert a.qs_ac and use_k and rd(C1 + 8) == JAL(0x4cd3fc)
    DBG = k_end
    for k, w in enumerate([LUI(T0, 0x155), ADDIU(T1, ZERO, 0x800), J(0x4cd3fc), SW(T1, -0x2bd0, T0)]):
        wr(DBG + 4 * k, w)
    k_end = DBG + 16
    wr(C1 + 8, JAL(DBG))

if use_k:
    assert k_end <= K1
    for va in range(k_end, K1, 4):
        wr(va, NOP)
if a.no_menu or a.fast_hdmi:
    assert g_end <= G1
    for va in range(g_end, G1, 4):
        wr(va, NOP)

# ---- Patch 14: no menu-language item in Settings > System > Language ------------------------
# The language dialog builder (0xb0d264) loops s7 = 0..12; item 0 is the menu language
# (LANGUAGE_HEADING_SYSTEM). Both paths that build it now jump to the loop increment.
if a.no_lang_menu:
    assert rd(0xb0d318) == MOVE(19, ZERO) and rd(0xb0d31c) == MOVE(S2, ZERO)
    assert rd(0xb0d330) == BEQZ(V1, -6) and rd(0xb0df64) == ADDIU(23, 23, 1)
    wr(0xb0d318, J(0xb0df64))          # delay slot: move s2,zero (harmless)
    wr(0xb0d330, BEQZ(V1, -7))         # "s7-1 out of range" (s7 == 0) -> the jump above

if a.qs_dark:
    assert rd(0x5056c8) == 0x27bdffd0 and rd(0x5056cc) == 0xafb20024 and rd(0x5056d0) == 0x3c120155
    wr(0x5056c8, J(C3)); wr(0x5056cc, NOP)

e.save(a.dst)
print('patched %s -> %s  (cec %d ms, version V.2.45.1.%d, qs_ac=%s qs_dark=%s qs_delay=%s qs_hours=%s no_menu=%s fast_hdmi=%s defer_db=%s)'
      % (a.src, a.dst, a.cec_ms, a.ver, a.qs_ac, a.qs_dark, a.qs_delay, a.qs_hours, a.no_menu, a.fast_hdmi, a.defer_db_backup))
if not a.quiet:
    for va, n in ((CALL - 8, 5), (CAVE - 8, 6), (QS, 4), (BR - 8, 4), (VER - 4, 3), (H - 4, 4), (F - 4, 4)):
        e.dis(va, n)
