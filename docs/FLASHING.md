# Flashing

Use the U-Boot console on the TV's service UART (usually 115200 8N1). Interrupt autoboot to get the
`marlon#` prompt. Use a FAT32 USB stick and keep file names in 8.3 form (e.g. `MTD3NEW.BIN`).

## 1. Backup (do not skip)

Dump the whole SPI flash, or at least the `VENDOR` partition, **before** you change anything,
and keep the copy off the TV. For example, if your U-Boot has `fatwrite`:

```
usb start 0
spi rdc.p 0x83000000 VENDOR 0 0xa90000
fatwrite usb 0 0x83000000 MTD3ORIG.BIN 0xa90000
```

Use the same dump as input for `build.sh`. To restore later, flash `MTD3ORIG.BIN` with the
steps below.

## 2. Write the patched partition

Copy `out/mtd3_patched.bin` to the stick as `MTD3NEW.BIN`, then:

```
usb start 0
fatload usb 0 0x82000000 MTD3NEW.BIN
spi wrc.p 0x82000000 VENDOR 0 0xa90000
spi rdc.p 0x83000000 VENDOR 0 0xa90000
cmp.b 0x82000000 0x83000000 0xa90000
```

`cmp.b` must report `Total of 11075584 bytes were the same`. If it doesn't, **do not
reset**: write the image again (or your backup). Once it matches:

```
reset
```

## 3. Check

- *Settings → Other* shows the item *Quick Standby*. Turn it on.
- The software version reads `V.2.45.1.107`, or whatever `--ver` you built with.
- Pull the mains plug and plug it back in. The screen stays dark, and one press of POWER
  turns the TV on within about a second.

## Notes

- Only the `VENDOR` (mtd3) partition is written. Settings, channels and calibration stay
  in the other partitions and are not touched.
- In the settings database, *Quick Standby* has to be enabled once, from the menu (patch 3
  makes the item visible).
